#pragma once
#include <stdint.h>
#include <math.h>
#include "play_audio_dsp.h"
// A room load can block the producer for almost two seconds. Keep about
// three seconds of music queued, with four independent chunks per effect.
enum {CHUNK=4096,AUDIO_BUFFERS=4,MUSIC_BUFFERS=16};
// A page spans four consecutive IMA blocks including the predictor.
// FIFO allocation uses normal heap. Failure falls back to one-block reads.
enum {CUE_PAGES=16,CUE_BYTES=4+CHUNK*AUDIO_BUFFERS/2};
typedef struct {unsigned offset,size;u8 data[CUE_BYTES];} CuePage;
enum {MUSIC_CH,GENERAL_A,GENERAL_B,DIALOGUE_CH,INDICATOR_CH,POWER_CH,MOTOR_CH,
      OPEN_CH,MOVE_CH,AUDIO_CHANNELS};
// The intro and the console scene never overlap. Reuse the existing two
// stream buffers so a door or another pickup cannot steal the reply's tail.
enum {PILL_QUESTION_CH=MOVE_CH,PILL_REPLY_CH=OPEN_CH};
// The secondary music bus in heaven.scn uses a separate looping track.
enum {MUSIC_HEAVEN=PA_MUSIC_TOTAL};
typedef struct {
 ndspWaveBuf queue[AUDIO_BUFFERS];
 PlayImaState ima;
 unsigned next,frame,limit;
 float pitch;
 int sample;
 bool loop;
} CueStream;
static const int quickSamples[]={PA_SFX_DIALOGUE_CLICK4,PA_SFX_SHELL_INDICATOR_LIVE,
 PA_SFX_SHELL_INDICATOR_BLANK,PA_SFX_DEFIB_CONSOLE_BEEP,PA_SFX_LOAD_SINGLE_SHELL};
enum {QUICK_COUNT=sizeof quickSamples/sizeof *quickSamples};
static struct {
 bool ok,paused,quiet,reviving,slowed,splashed,defeated,replay;
 int track,slot,volume;
 unsigned start,epoch,musicNext,cutoff;
 uint64_t musicOrigin,musicBase,pauseTick,submitted;
 unsigned musicRate,slowAt,recoveryAt,lastNow,nextTrackAt;
 float musicLevel,slowWeight,recoveryGain;
 FILE *music,*bank;
 ndspWaveBuf musicQ[MUSIC_BUFFERS];
 CueStream voices[AUDIO_CHANNELS-1];
 s16 *pcm;
 u8 scratch[4+CHUNK/2];
 CuePage *pages;
 unsigned page,grab;
 bool placing,confirmed;
 u32 offsets[PA_SAMPLE_COUNT];
 unsigned lastLine,lastLetter;
 // Frequent cues stay compressed. No seeks on every new letter or console light.
 u8 quick[QUICK_COUNT][3072];
 bool ready[QUICK_COUNT];
} audio;
static int soundtrack(const Game *g){
 if(g->screen==MENU||g->screen==FADE)return PA_MUSIC_MENU;
 if(g->screen==HEAVEN)return MUSIC_HEAVEN;
 if(g->screen==PRIZE_OPEN||g->screen==ENDING)return PA_MUSIC_ENDING;
 return g->view.major_round<PA_MUSIC_COUNT?g->view.major_round:PA_MUSIC_TECHNO;
}
static void initPcmChannel(int channel){
 ndspChnReset(channel);
 ndspChnSetInterp(channel,NDSP_INTERP_LINEAR);
 ndspChnSetFormat(channel,NDSP_FORMAT_MONO_PCM16);
 ndspChnSetRate(channel,channel==MUSIC_CH?audio.musicRate:22050);
}
static void audioStart(void){
 memset(&audio,0,sizeof audio);
 audio.track=audio.volume=-1;audio.musicLevel=-1.f;
 audio.musicRate=22050;audio.recoveryGain=1.f;
 if(R_FAILED(ndspInit()))return;
 audio.pcm=linearAlloc(CHUNK*(MUSIC_BUFFERS+AUDIO_BUFFERS*(AUDIO_CHANNELS-1))*sizeof(s16));
 if(!audio.pcm){ndspExit();return;}
 audio.ok=true;
 audio.bank=fopen("romfs:/sfx.bin","rb");
 if(audio.bank&&fread(audio.offsets,sizeof audio.offsets,1,audio.bank)!=1){
  fclose(audio.bank);audio.bank=NULL;
 }
 if(audio.bank)audio.pages=calloc(CUE_PAGES,sizeof *audio.pages);
 for(int i=0;audio.bank&&i<QUICK_COUNT;i++){
  int k=quickSamples[i];
  unsigned size=play_audio_sample_assets[k].data_bytes;
  audio.ready[i]=audio.offsets[k]&&audio.offsets[k]<=INT32_MAX&&size<=sizeof audio.quick[i]&&
    !fseek(audio.bank,audio.offsets[k],SEEK_SET)&&fread(audio.quick[i],1,size,audio.bank)==size;
 }
 for(int i=0;i<AUDIO_CHANNELS;i++){
  initPcmChannel(i);
  if(i)audio.voices[i-1].sample=-1;
 }
}
static void setChannelMix(int channel,float level){
 float mix[12]={0};mix[0]=mix[1]=level;
 ndspChnSetMix(channel,mix);
}
// Only interrupt sustained loops. Azahar can retain the unplayed end of
// a 4096-frame block after a queue clear and resume it with the next clip.
static void stopStream(int channel){
 ndspChnWaveBufClear(channel);
 initPcmChannel(channel);
 setChannelMix(channel,0);
 if(channel==MUSIC_CH){
  ndspChnIirBiquadSetEnable(channel,false);
  audio.cutoff=0;audio.musicLevel=0;
 }
}
// These are the six SpeakerController parents explicitly named in main.scn.
// The other sounds, including the splatter itself, keep their own pitch.
static bool recoverySpeaker(int key){
 return key==PA_SFX_TEMP_GUNSHOT_LIVE||(key>=PA_SFX_SHELLDROP1&&key<=PA_SFX_SHELLDROP7)||
        (key>=PA_SFX_GUN_FOLEY1&&key<=PA_SFX_GUN_FOLEY8)||key==PA_SFX_DROP_SHOTGUN_TESTR||
        (key>=PA_SFX_RACK_SHOTGUN&&key<=PA_SFX_RACK_SHOTGUN_FORWARD);
}
static unsigned pitchRate(int key){
 float drop=.7f;
 if(key!=PA_SFX_TEMP_GUNSHOT_LIVE&&!(key>=PA_SFX_SHELLDROP1&&key<=PA_SFX_SHELLDROP7)&&
    key!=PA_SFX_DEALER_FLY_AWAY_CRASH2&&key!=PA_SFX_HEALTH_COUNTER_REDUCE_HEALTH&&key!=-1){
  if(!recoverySpeaker(key))return 22050;
  drop=.9f;
 }
 return (unsigned)(22050.f*(1.f-drop*audio.slowWeight)+.5f);
}
static void cueMix(int channel,int key){
 float reset=recoverySpeaker(key)?audio.recoveryGain:1.f;
 setChannelMix(channel,.64f*(audio.volume*.1f)*reset);
}
// main.scn FilterController, MusicManager and IntroManager. The music
// bus alone uses the original five-second ease(t, .4) door transitions.
static unsigned musicCutoff(const Game *g,int track){
 if(track<0||track>=PA_MUSIC_COUNT)return 0;
 unsigned low=track==PA_MUSIC_ROOM?436:156;
 const PlayEntranceFlow *e=&g->entrance;
 bool out=g->screen==ENTRY&&e->phase==PLAY_ENTRANCE_EXIT;
 bool back=(g->screen==ENTRY&&e->phase==PLAY_ENTRANCE_ENTER)||
           (g->screen==SIGN&&e->phase==PLAY_ENTRANCE_DONE);
 if(g->screen==ENTRY&&e->phase==PLAY_ENTRANCE_CORRIDOR)return 0;
 bool revive=audio.reviving&&g->now-audio.recoveryAt>=REV_OPEN;
 if(!out&&!back&&!revive)return low;
 unsigned t=revive?g->now-audio.recoveryAt-REV_OPEN:g->now-e->origin;
 unsigned begin=revive?0:out?104:51;
 if(t<=begin)return out?low:0;
 if(t>=begin+300)return out?0:low;
 float r=1.f-(t-begin)/300.f;
 float remain=r*r*sqrtf(r);
 unsigned hz=(unsigned)(low+(20000-low)*(out?1.f-remain:remain)+.5f);
 // Above the source Nyquist frequency, play the original PCM directly.
 return hz>=11025?0:hz;
}
static void updateMix(const Game *g){
 float recovery=1.f;
 if(audio.reviving){
  unsigned dt=g->now-audio.recoveryAt;
  if(dt<REV_OPEN+180)recovery=dt<REV_OPEN?0:(dt-REV_OPEN)/180.f;
  if(dt>=REV_OPEN+300)audio.reviving=false;
 }
 if(itemAction(g,GP_MEDICINE)&&g->action.actor==GP_PLAYER){
  unsigned local=age(g)-takeDelay(g);
  if(age(g)>=takeDelay(g)+REV_PILL_HUSH&&local<REV_PILL_RESULT)recovery=0;
  if(g->resolved&&!medicineLoss(g)&&local>=REV_PILL_RESULT&&local<REV_PILL_RESULT+180)
   recovery=(local-REV_PILL_RESULT)/180.f;
 }
 unsigned cutoff=audio.quiet?0:musicCutoff(g,audio.track);
 if(cutoff!=audio.cutoff){
  // The SDK's low-pass setter also enables the channel biquad.
  if(!cutoff||!ndspChnIirBiquadSetParamsLowPassFilter(MUSIC_CH,(float)cutoff,.5f))
   ndspChnIirBiquadSetEnable(MUSIC_CH,false);
  audio.cutoff=cutoff;
 }
 if(audio.volume!=g->volume||audio.recoveryGain!=recovery){
  audio.volume=g->volume;
  audio.recoveryGain=recovery;
  for(int i=1;i<AUDIO_CHANNELS;i++)cueMix(i,audio.voices[i-1].sample);
 }
 unsigned fade=4096;
 if(g->screen==FADE)fade=play_menu_start_view(&g->fade,g->now).music_q12;
 else if(g->screen==ENDING&&g->exitingCar){
  unsigned t=g->now-g->endingExitAt;
  fade=t>=CAR_CLOSE?0:4096*(CAR_CLOSE-t)/CAR_CLOSE;
 }
 else if(audio.track<PA_MUSIC_COUNT&&!audio.replay&&g->now-audio.start<300)
  fade=(g->now-audio.start)*4096/300;
 float level=g->muted||audio.quiet?0:.235f*(g->volume*.1f)*(fade/4096.f)*recovery;
 if(level!=audio.musicLevel){
  audio.musicLevel=level;setChannelMix(MUSIC_CH,level);
 }
}
static bool waveBusy(const ndspWaveBuf *w){
 return w->status==NDSP_WBUF_PLAYING||w->status==NDSP_WBUF_QUEUED;
}
// The game freezes its simulation clock during SD loads. NDSP keeps
// consuming the queue. Use the ARM11 counter on Old and New 3DS alike.
static uint64_t musicTicks(uint64_t now){
 uint64_t ticks=now-audio.musicOrigin;
 if(audio.musicRate!=22050)
  ticks=ticks/22050*audio.musicRate+(ticks%22050)*audio.musicRate/22050;
 ticks+=audio.musicBase;
 if(audio.submitted&&!waveBusy(&audio.musicQ[(audio.musicNext+MUSIC_BUFFERS-1)%MUSIC_BUFFERS])){
  // A full underrun or non-looping EOF cannot advance past the last
  // submitted sample. Divide first to keep long-running loops in range.
  uint64_t rate=22050; // All streamed PCM, including heaven.pcm.
  uint64_t limit=audio.submitted/rate*SYSCLOCK_ARM11+
                 audio.submitted%rate*SYSCLOCK_ARM11/rate;
  if(ticks>limit)ticks=limit;
 }
 return ticks;
}
// Call after audioTick. Muting changes only the mix, and a missing DSP
// still follows the same track, restart and pause decisions.
static inline unsigned musicElapsedMs(const Game *g){
 if(audio.quiet||audio.track<0||(!g->paused&&soundtrack(g)!=audio.track))return 0;
 uint64_t ticks=musicTicks(audio.paused?audio.pauseTick:svcGetSystemTick());
 uint64_t ms=ticks/SYSCLOCK_ARM11*1000+ticks%SYSCLOCK_ARM11*1000/SYSCLOCK_ARM11;
 return ms>UINT32_MAX?UINT32_MAX:(unsigned)ms;
}
static void queuePcm(int channel,ndspWaveBuf *w,s16 *pcm,unsigned n){
 DSP_FlushDataCache(pcm,n*sizeof *pcm);
 *w=(ndspWaveBuf){.data_vaddr=pcm,.nsamples=n};
 ndspChnWaveBufAdd(channel,w);
}
static void refillMusic(void){
 // Grow the queue over consecutive frames instead of reading 128 KiB
 // synchronously on a cut. One block lasts 186 ms at full rate.
 if(audio.music){
  unsigned at=audio.musicNext;
  ndspWaveBuf *w=audio.musicQ+at;
  if(waveBusy(w))return;
  s16 *ptr=audio.pcm+CHUNK*at;
  unsigned n=fread(ptr,2,CHUNK,audio.music);
  if(n<CHUNK&&feof(audio.music)&&(audio.track==MUSIC_HEAVEN||play_audio_music_assets[audio.track].loop)){
   rewind(audio.music);
   n+=fread(ptr+n,2,CHUNK-n,audio.music);
  }
  if(n<CHUNK){fclose(audio.music);audio.music=NULL;}
  if(!n)return;
  // Anchor the first buffer after file open and initial read. Subsequent
  // refills preserve the clock, except for actual silence after starvation.
  if(!audio.submitted||!waveBusy(&audio.musicQ[(at+MUSIC_BUFFERS-1)%MUSIC_BUFFERS])){
   uint64_t now=svcGetSystemTick();
   audio.musicBase=audio.submitted?musicTicks(now):0;
   audio.musicOrigin=now;
  }
  queuePcm(MUSIC_CH,w,ptr,n);
  audio.submitted+=n;
  audio.musicNext=(at+1)%MUSIC_BUFFERS;
 }
}
static int cueChannel(int key){
 switch(key){
 case PA_SFX_MAIN_COMPARTMENT_CLEAR:case PA_SFX_MAIN_COMPARTMENT_SHOW_ITEMS:return MOVE_CH;
 case PA_SFX_BRIEFCASE_COMPARTMENT_SHOW:case PA_SFX_BRIEFCASE_COMPARTMENT_HIDE:
 case PA_SFX_KICK_DOOR_ENTER_LOBBY:case PA_SFX_KICK_DOOR_ENTER_BACKROOM:
 case PA_SFX_DOUBLE_OR_NOTHING_BOOTUP:return MOTOR_CH;
 case PA_SFX_AMBIENCE_FLUORESCENT_LIGHT:case PA_SFX_CAR_DRIVE_AMBIENCE:
 case PA_SFX_DOUBLE_OR_SHOW:return INDICATOR_CH;
 case PA_SFX_DOUBLE_OR_HIDE:return OPEN_CH;
 // Both release animations can overlap across a round change. Do not let
 // button sounds cut the metal tails while the next turn is starting.
 case PA_SFX_PLAYER_USE_HANDCUFFS:case PA_SFX_DEALER_USE_HANDCUFFS:return MOVE_CH;
 case PA_SFX_DEALER_CHECK_HANDCUFFS:case PA_SFX_DEALER_BREAK_HANDCUFFS:return OPEN_CH;
 case PA_SFX_PLAYER_CHECK_HANDCUFFS:case PA_SFX_PLAYER_BREAK_HANDCUFFS:return POWER_CH;
 // The table scene and intro machines are disjoint. Reuse the same PCM
 // buffers for the overlapping reactions and animation tracks.
 case PA_SFX_TEMP_GUNSHOT_LIVE:case PA_SFX_GUN_FOLEY3:return POWER_CH;
 case PA_SFX_DEALER_FLY_AWAY_CRASH2:case PA_SFX_HEARTBEAT_EFFECT2:
 case PA_SFX_RACK_SHOTGUN_BACK:return MOTOR_CH;
 case PA_SFX_SPLATTER1:case PA_SFX_DEFIB_DISCHARGE:case PA_SFX_RACK_SHOTGUN_FORWARD:return OPEN_CH;
 case PA_SFX_DROP_SHOTGUN_TESTR:return MOVE_CH;
 case PA_SFX_HEALTH_COUNTER_REDUCE_HEALTH:case PA_SFX_WINNER:case PA_SFX_GUN_FOLEY8:return INDICATOR_CH;
 case PA_SFX_PILL_CHOICE_AUDIO:return PILL_QUESTION_CH;
 case PA_SFX_PILL_SELECT1:return PILL_REPLY_CH;
 case PA_SFX_DIALOGUE_CLICK1:case PA_SFX_DIALOGUE_CLICK4:return DIALOGUE_CH;
 case PA_SFX_DEFIB_CONSOLE_BEEP:case PA_SFX_ROUND_BLINKER_WAVE:
 case PA_SFX_SHELL_INDICATOR_LIVE:case PA_SFX_SHELL_INDICATOR_BLANK:return INDICATOR_CH;
 // Each shutdown replaces its own sustained startup, leaving the other cues intact.
 case PA_SFX_DEFIB_BOOTUP:case PA_SFX_ROUND_INDICATOR_HUM:case PA_SFX_ROUND_INDICATOR_SHUT_DOWN:
 case PA_SFX_SIGNATURE_MACHINE_BOOTUP_HIGH_PASS:case PA_SFX_SIGNATURE_MACHINE_SHUTDOWN1:return POWER_CH;
 case PA_SFX_BRIEFCASE_MACHINE_FULL_1_71S_MACHINE_MOVE_START:
 case PA_SFX_DEFIB_MOTOR:return MOTOR_CH;
 case PA_SFX_DEFIB_BLADE_OPEN:return OPEN_CH;
 case PA_SFX_DEFIB_BLADE_MOVE:return MOVE_CH;
 default:
  if(key>=PA_SFX_PLACE_DOWN_ADRENALINE&&key<=PA_SFX_PLACE_DOWN_MEDICINE)return OPEN_CH;
  if((key>=PA_SFX_PICK_UP_ADRENALINE&&key<=PA_SFX_PICK_UP_METAL)||
     (key>=PA_SFX_GRAB1&&key<=PA_SFX_GRAB5))return INDICATOR_CH;
  return key>=PA_SFX_SHELLDROP1&&key<=PA_SFX_SHELLDROP7?MOVE_CH:GENERAL_A+(audio.slot^=1);
 }
}
static void effectOn(int channel,int key,float pitch){
 if(key<0||key>=PA_SAMPLE_COUNT||!audio.bank||!audio.offsets[key])return;
 const PlayAudioSampleAsset *s=play_audio_sample_assets+key;
 if(s->format!=2||s->frames<2||4+s->frames/2>s->data_bytes)return;
 ndspChnWaveBufClear(channel);
 audio.voices[channel-1]=(CueStream){.sample=key,.pitch=pitch,.limit=s->frames};
 cueMix(channel,key);
 ndspChnSetRate(channel,pitchRate(key)*pitch);
}
static void effectRate(int key,float pitch){
 if(key>=0&&key<PA_SAMPLE_COUNT)effectOn(cueChannel(key),key,pitch);
}
static void stopCue(int channel,int key){
 CueStream *v=audio.voices+channel-1;
 if(v->sample!=key)return;
 if(v->loop)stopStream(channel);
 else ndspChnWaveBufClear(channel);
 v->sample=-1;
}
static const u8 *cueData(int key,unsigned begin,unsigned bytes){
 unsigned size=play_audio_sample_assets[key].data_bytes;
 if(begin>size||bytes>size-begin||audio.offsets[key]>INT32_MAX-begin)return NULL;
 unsigned offset=audio.offsets[key]+begin;
 for(int i=0;i<QUICK_COUNT;i++)if(key==quickSamples[i]&&audio.ready[i])return audio.quick[i]+begin;
 if(audio.pages)for(int i=0;i<CUE_PAGES;i++){
  const CuePage *p=audio.pages+i;
  unsigned delta=offset-p->offset;
  if(p->size>=bytes&&delta<=p->size-bytes)return p->data+delta;
 }
 if(fseek(audio.bank,offset,SEEK_SET))return NULL;
 if(!audio.pages)return fread(audio.scratch,1,bytes,audio.bank)==bytes?audio.scratch:NULL;
 CuePage *p=audio.pages+(audio.page++%CUE_PAGES);
 p->offset=offset;
 unsigned want=size-begin;if(want>CUE_BYTES)want=CUE_BYTES;
 p->size=fread(p->data,1,want,audio.bank);
 return p->size>=bytes?p->data:NULL;
}
// IMA frame 0 is the header predictor. Consecutive chunks can share one
// compressed byte at their boundary: odd frames use the low nibble first.
static bool decodeCue(CueStream *v,s16 *dst,unsigned n){
 unsigned begin=v->frame?4+(v->frame-1)/2:0;
 unsigned bytes=4+(v->frame+n)/2-begin;
 int key=v->sample;
 if(bytes>sizeof audio.scratch)return false;
 const u8 *src=cueData(key,begin,bytes);
 if(!src)return false;
 unsigned j=0;
 if(!v->frame){
  if(!play_ima_begin(&v->ima,src))return false;
  dst[j++]=v->ima.predictor;
 }
 for(;j<n;j++){
  unsigned f=v->frame+j;
  u8 b=src[4+(f-1)/2-begin];
  dst[j]=play_ima_decode(&v->ima,(f&1)?b&15:b>>4);
 }
 return true;
}
static void refillCue(int channel){
 CueStream *v=&audio.voices[channel-1];
 if(v->sample<0)return;
 unsigned frames=v->limit;
 if(v->loop&&v->frame==frames)v->frame=0;
 if(v->frame<frames){
  ndspWaveBuf *w=&v->queue[v->next];
  if(waveBusy(w))return;
  unsigned n=frames-v->frame;if(n>CHUNK)n=CHUNK;
  s16 *dst=audio.pcm+CHUNK*(MUSIC_BUFFERS+(channel-1)*AUDIO_BUFFERS+v->next);
  if(!decodeCue(v,dst,n)){v->sample=-1;return;}
  unsigned skip=!v->frame&&v->sample==PA_SFX_ROUND_BLINKER_WAVE?1422:0;
  if(skip>=n){v->sample=-1;return;}
  queuePcm(channel,w,dst+skip,n-skip);
  v->frame+=n;v->next=(v->next+1)%AUDIO_BUFFERS;
 }
}
static void clearEffects(void){
 for(int i=1;i<AUDIO_CHANNELS;i++){
  CueStream *v=audio.voices+i-1;
  if(v->sample>=0&&v->loop)stopStream(i);
  else ndspChnWaveBufClear(i);
  v->sample=-1;
 }
 audio.lastLine=audio.lastLetter=0;
}
static void openMusic(const Game *g,int track){
 static const char *names[]={"romfs:/techno.pcm","romfs:/error.pcm","romfs:/room.pcm",
   "romfs:/menu.pcm","romfs:/ending.pcm","romfs:/heaven.pcm"};
 static const char *again[]={"romfs:/again0.pcm","romfs:/again1.pcm","romfs:/again2.pcm"};
 // Keep the confirmation one-shot audible over the fade into the first room.
 if(track==PA_MUSIC_MENU||track==PA_MUSIC_ENDING||(g->screen==ENTRY&&audio.track!=PA_MUSIC_MENU))
  clearEffects();
 ndspChnWaveBufClear(MUSIC_CH);memset(audio.musicQ,0,sizeof audio.musicQ);
 if(audio.music)fclose(audio.music);
 audio.music=fopen(audio.replay?again[track]:names[track],"rb");
}
static void updateTempo(const Game *g){
 unsigned t=g->now-g->slowAt;
 bool slow=g->slowActive&&t<420&&audio.track<PA_MUSIC_COUNT&&!audio.quiet;
 if(slow&&(!audio.slowed||audio.slowAt!=g->slowAt)){
  audio.slowAt=g->slowAt;audio.splashed=false;
 }
 audio.slowed=slow;
 // Godot ease(c, .4) is 1-(1-c)^2.5. The simulation already supplied
 // scaled time, so only the playback pitch is interpolated here.
 float r=slow?(420-t)/420.f:0;
 float weight=r*r*sqrtf(r);
 if(weight==audio.slowWeight)return;
 audio.slowWeight=weight;
 // Integrate elapsed source samples using the old rate before switching.
 uint64_t now=svcGetSystemTick();
 audio.musicBase=musicTicks(now);audio.musicOrigin=now;
 audio.musicRate=pitchRate(-1);
 if(!audio.ok)return;
 ndspChnSetRate(MUSIC_CH,audio.musicRate);
 for(int i=1;i<AUDIO_CHANNELS;i++){
  CueStream *v=&audio.voices[i-1];
  if(v->sample>=0)ndspChnSetRate(i,pitchRate(v->sample)*v->pitch);
 }
}
static bool cueDue(unsigned t,unsigned dt,unsigned at){
 return t>=at&&t-at<dt;
}
static void reactionAudio(const Game *g,unsigned dt,unsigned noise){
 if(audio.slowed&&!audio.splashed&&g->now-audio.slowAt>=10){
  effectRate(PA_SFX_SPLATTER1,.3f+(noise%201)*.001f);audio.splashed=true;
 }
 // The shot and medicine branches share the same blackout clock.
 if(playerRevival(g)&&cueDue(age(g),dt,revivalStart(g))){
  audio.recoveryAt=g->origin+revivalStart(g);audio.reviving=true;
 }
 if(medicineLoss(g)&&cueDue(age(g),dt,impact(g)))effectRate(PA_SFX_PLAYER_DEATH_MEDICINE,1.f);
 if(audio.reviving){
  unsigned t=g->now-audio.recoveryAt;
  if(cueDue(t,dt,REV_SOUND))effectRate(PA_SFX_DEFIB_DISCHARGE,1.f);
  if(cueDue(t,dt,REV_OPEN))effectRate(PA_SFX_HEARTBEAT_EFFECT2,1.f);
 }
 for(int i=0;i<2;i++){
  const Loose *p=g->loose+i;
  unsigned when=p->track==TOSS?27:p->track==ASIDE?35:37;
  if(p->track&&cueDue(g->now-p->at,dt,when))effectRate(PA_SFX_SHELLDROP1+noise%7,1.f);
 }
}
// AnimationPlayer clips 411, 412, 401 and 402. Follow present()'s local
// 60 Hz pose clock. The event that spawns a loose prop is a separate key.
static void actionAudio(const Game *g,unsigned dt){
 if(g->screen!=ACT||g->action.kind!=PLAY_ACTION_SHOT||!g->resolved)return;
 bool player=g->action.actor==GP_PLAYER,self=g->action.actor==g->action.target;
 // The two live self reactions take RESET / 405 instead. There is no
 // action pair there, or after a terminal fade to the bathroom.
 if(g->event.shell!=GP_BLANK&&(g->event.shell!=GP_LIVE||self||
    (g->event.killed&&g->action.target==GP_PLAYER)))return;
 unsigned t=age(g),start=player?183:impact(g)+24;
 // Keep both short accents independent of each other, prop drops, the
 // impact, and the longer slow-motion and recovery sounds on MOTOR/OPEN.
 static const struct {u8 first,key,second,key2,back,forward;} clips[]={
  {6,PA_SFX_GUN_FOLEY3,18,PA_SFX_GUN_FOLEY8,90,114},
  {0,PA_SFX_GUN_FOLEY1,42,PA_SFX_GUN_FOLEY2,60,84},
  {12,PA_SFX_GUN_FOLEY6,0,0,66,76},
  {0,PA_SFX_GUN_FOLEY5,18,PA_SFX_GUN_FOLEY7,60,78}
 };
 unsigned i=player?(self?0:1):(self?3:2);
 if(cueDue(t,dt,start+clips[i].first))effectOn(GENERAL_A,clips[i].key,1.f);
 if(clips[i].key2&&cueDue(t,dt,start+clips[i].second))effectOn(INDICATOR_CH,clips[i].key2,1.f);
 if(cueDue(t,dt,start+clips[i].back))effectOn(GENERAL_B,PA_SFX_RACK_SHOTGUN_BACK,1.f);
 if(cueDue(t,dt,start+clips[i].forward))effectOn(GENERAL_A,PA_SFX_RACK_SHOTGUN_FORWARD,1.f);
}
static void loadingAudio(const Game *g,unsigned dt){
 // The combined sample is commented out in ShellLoader. The animations
 // carry six independently timed sounds across three clips (409,404,403).
 unsigned t=age(g),home=returnHomeAt(g);
 if(cueDue(t,dt,loadLead(g)+39))effectRate(PA_SFX_GUN_FOLEY8,1.f);
 if(cueDue(t,dt,home-48))effectRate(PA_SFX_GUN_FOLEY3,1.f);
 if(cueDue(t,dt,home-42))effectRate(PA_SFX_RACK_SHOTGUN_BACK,1.f);
 if(cueDue(t,dt,home-18))effectRate(PA_SFX_RACK_SHOTGUN_FORWARD,1.f);
 if(cueDue(t,dt,home))effectRate(PA_SFX_GUN_FOLEY8,1.f);
 if(cueDue(t,dt,home+18))effectRate(PA_SFX_DROP_SHOTGUN_TESTR,1.f);
}
// PickupIndicator properties on each of the nine single-player instances.
static const int pickupSound[]={-1,90,92,95,97,93,96,94,91,89};
static const int placeSound[]={-1,102,104,108,106,105,109,107,103,101};
static int itemAudio(const Game *g,unsigned dt,unsigned noise,int key,float *pitch){
 // ItemManager requests a rotating grab, then a different material sound
 // at the start of placement. Finishing the last placement closes the case.
 bool placing=g->screen==GRANT&&g->delivery==PLACING;
 if(placing&&!audio.placing&&(unsigned)g->grant.item<=GP_ADRENALINE)
  effectRate(placeSound[g->grant.item],1.f);
 audio.placing=placing;
 if(g->screen==GRANT){
  if(key==PA_SFX_CHECK_ITEM_PICKUP){
   key=PA_SFX_GRAB1+audio.grab;audio.grab=(audio.grab+1)%5;
  }
  if(key==PA_SFX_ITEM_GRID_INDICATOR_BLIP&&g->delivery==WAIT_INTAKE)return -1;
 }
 if(g->screen==CHECK_CUFF){
  // DealerIntelligence waits .3 s for the close-up. HandcuffManager waits
  // .6 s, then the first frame of the player's clip plays check or release.
  bool player=g->cuffSide==GP_PLAYER;
  if(cueDue(age(g),dt,player?36:18)){
   bool held=g->view.cuffed[player?GP_PLAYER:GP_DEALER];
   int clip=player?(held?PA_SFX_PLAYER_CHECK_HANDCUFFS:PA_SFX_PLAYER_BREAK_HANDCUFFS):
                   (held?PA_SFX_DEALER_CHECK_HANDCUFFS:PA_SFX_DEALER_BREAK_HANDCUFFS);
   effectRate(clip,1.f);
  }
  return key;
 }
 if(itemAction(g,GP_HANDCUFFS)&&g->action.actor==GP_DEALER){
  // main.scn 503 calls CheckPlayerHandCuffs_Animation at +.6 s.
  // Its additional camera lead brings the first bar sound to +1.2 s.
  unsigned t=age(g),start=dealerPickup(g);
  if(cueDue(t,dt,start))effectRate(PA_SFX_DEALER_USE_HANDCUFFS,1.f);
  if(cueDue(t,dt,start+72))effectRate(PA_SFX_PLAYER_CHECK_HANDCUFFS,1.f);
  return key==PA_SFX_DEALER_USE_HANDCUFFS?-1:key;
 }
 if(g->screen!=ACT||g->action.actor!=GP_PLAYER||
    (g->action.kind!=PLAY_ACTION_ITEM&&g->action.kind!=PLAY_ACTION_ADRENALINE_PRELUDE))return key;
 int item=actingItem(g);
 if(item<1||item>GP_ADRENALINE)return key;
 if(key==PA_SFX_CHECK_ITEM_PICKUP){
  *pitch=.93f+(noise%71)*.001f;
  return pickupSound[item];
 }
 // ItemInteraction starts the audio on the animation, often several
 // seconds before the gameplay result. A prelude has no result cue.
 unsigned t=age(g),start=takeDelay(g);
 int use=effectSound((GpItem)item);
 if(cueDue(t,dt,start))effectRate(use,1.f);
 if(key==use)key=-1;
 // Only main.scn 493 (dealer receiving cuffs) has Speaker_HandCrack.
 if(item==GP_HANDCUFFS&&cueDue(t,dt,start+54))
  effectRate(PA_SFX_CRACK1+(noise>>16)%6,1.f);
 if(item==GP_BEER||item==GP_MAGNIFIER){
  static const unsigned times[2][5]={{192,245,270,282,293},{108,142,230,248,0}};
  static const int clips[]={68,123,124,70,67};
  const unsigned *at=times[item==GP_MAGNIFIER];
  for(int j=0;j<5&&at[j];j++)if(cueDue(t,dt,start+at[j]))effectRate(clips[j],1.f);
 }
 return key;
}
static void roomAudio(const Game *g,unsigned dt,unsigned noise){
 const PlayEntranceFlow *e=&g->entrance;
 bool bath=g->screen==ENTRY&&(e->phase==PLAY_ENTRANCE_BATHROOM||
   (e->phase==PLAY_ENTRANCE_EXIT&&g->now-e->origin<104));
 // IntroManager.RevivalBathroomStart uses the discharge, then starts
 // the current batch's second mix and the restroom buzz .85 s later.
 if(g->screen==RESCUE){
  if(cueDue(age(g),dt,RESCUE_SOUND))effectRate(PA_SFX_DEFIB_DISCHARGE,1.f);
  bath=age(g)>=RESCUE_OPEN;
 }
 unsigned elapsed=g->now-audio.start;
 bool car=g->screen==ENDING&&elapsed>=55*60&&(!g->exitingCar||g->endingExitAt-audio.start>=55*60);
 CueStream *v=&audio.voices[INDICATOR_CH-1];
 if(!bath)stopCue(INDICATOR_CH,PA_SFX_AMBIENCE_FLUORESCENT_LIGHT);
 if(!car)stopCue(INDICATOR_CH,PA_SFX_CAR_DRIVE_AMBIENCE);
 if(bath||car){
  int key=bath?PA_SFX_AMBIENCE_FLUORESCENT_LIGHT:PA_SFX_CAR_DRIVE_AMBIENCE;
  if(v->sample!=key){effectRate(key,1.f);v->loop=true;}
  // EndingManager.AmbienceFade and the 8 s SpeakerController fade.
  if(car){
   unsigned begin=g->exitingCar?g->endingExitAt-audio.start:elapsed;
   float a=begin<63*60?(begin-55*60)/480.f:1.f;
   if(g->exitingCar){
    unsigned t=g->now-g->endingExitAt;
    a*=t>=CAR_CLOSE?0:(CAR_CLOSE-t)/(float)CAR_CLOSE;
   }
   setChannelMix(INDICATOR_CH,.64f*(g->volume*.1f)*a);
  }
 }
 if(g->screen==PAYOUT&&g->payout.endless&&cueDue(g->now-g->payout.start_tick,dt,309))
  effectRate(PA_SFX_DOUBLE_OR_SHOW,1.f);
 bool answered=g->payout.endless&&g->payout.confirmed&&g->screen==PAYOUT;
 if(answered){
  unsigned t=g->now-g->payout.confirm_tick;
  if(!audio.confirmed&&g->screen==PAYOUT)effectRate(PA_SFX_SIGNATURE_MACHINE_KEY_PRESS,.88f);
  if(cueDue(t,dt,24))effectRate(PA_SFX_DOUBLE_OR_HIDE,1.f);
  if(cueDue(t,dt,48))stopCue(MOTOR_CH,PA_SFX_DOUBLE_OR_NOTHING_BOOTUP);
 }
 audio.confirmed=answered;
 if(g->screen!=ENDING||g->exitingCar)return;
 // EndingManager and TextFire. Each statistic has its own speaker.
 static const int channels[]={GENERAL_A,GENERAL_B,POWER_CH,MOTOR_CH,OPEN_CH,MOVE_CH};
 float pitch=.95f+(noise%51)*.001f;
 for(unsigned i=0;i<6;i++){
  if(cueDue(age(g),dt,CAR_LABELS+120+i*9))effectOn(DIALOGUE_CH,PA_SFX_LOAD_SINGLE_SHELL,pitch);
  unsigned at=CAR_LABELS+204+(i*99+2)/5+(i==5?24:0);
  if(cueDue(age(g),dt,at))effectOn(channels[i],PA_SFX_TEMP_GUNSHOT_LIVE,i==5?.15f:pitch);
 }
}
static void audioTick(const Game *g){
 int track=soundtrack(g);
 // SetupEndless changes the rules in the same bathroom. Its fresh session
 // epoch must not restart the current song or truncate pill select1.ogg.
 if(g->screen==ENTRY&&track==audio.track&&
    (g->pillStage==3||(g->greeting==WELCOME_BACK&&audio.replay)))audio.epoch=g->view.epoch;
 bool defeat=g->screen==DEFEAT;
 bool terminal=defeat&&!audio.defeated;
 if(!g->paused&&defeat!=audio.defeated){
  if(audio.ok)clearEffects();
  audio.defeated=defeat;
 }
 bool quiet=defeat||(g->screen==RESCUE&&age(g)<RESCUE_OPEN)||
   (g->screen==HEAVEN&&((g->heavenPhase==0&&age(g)<60)||g->heavenPhase==2))||
   (g->batchQuiet&&track<PA_MUSIC_COUNT&&g->screen!=ENTRY&&g->screen!=RESCUE);
 bool next=track<PA_MUSIC_COUNT&&g->nextTrackAt&&g->nextTrackAt!=audio.nextTrackAt;
 bool restart=(track<PA_MUSIC_COUNT&&audio.epoch!=g->view.epoch)||(g->screen==MENU&&audio.paused);
 bool change=!g->paused&&!quiet&&(track!=audio.track||restart||next||audio.quiet);
 if(!g->paused&&quiet&&!audio.quiet){
  if(audio.ok){
   stopStream(MUSIC_CH);
   if(audio.music){fclose(audio.music);audio.music=NULL;}
   if(audio.voices[INDICATOR_CH-1].sample==PA_SFX_WINNER){
    ndspChnWaveBufClear(INDICATOR_CH);audio.voices[INDICATOR_CH-1].sample=-1;
   }
  }
  audio.quiet=true;audio.reviving=false;
 }
 if(change){
  // MusicManager.LoadTrack uses the alternate version only for the first
  // song after a campaign loss. Advancing a batch restores normal tracks.
  audio.replay=track<PA_MUSIC_COUNT&&(g->screen==RESCUE||
     (g->screen==ENTRY&&g->greeting!=FIRST_VISIT));
  if(audio.ok)openMusic(g,track);
  audio.quiet=audio.reviving=false;audio.nextTrackAt=g->nextTrackAt;
  audio.track=track;audio.start=next?g->nextTrackAt:g->now;audio.epoch=g->view.epoch;audio.musicNext=0;
  audio.submitted=audio.musicBase=0;audio.musicOrigin=svcGetSystemTick();
 }
 if(g->paused!=audio.paused){
  if(g->paused)audio.pauseTick=svcGetSystemTick();
  else if(!change)audio.musicOrigin+=svcGetSystemTick()-audio.pauseTick;
  audio.paused=g->paused;
  if(audio.ok)for(int i=0;i<AUDIO_CHANNELS;i++)ndspChnSetPaused(i,audio.paused);
 }
 if(audio.paused)return;
 unsigned dt=g->now-audio.lastNow;audio.lastNow=g->now;
 updateTempo(g);
 if(!audio.ok)return;
 unsigned pitchNoise=g->now*2654435761u;
 if(track<PA_MUSIC_COUNT&&!defeat&&g->screen!=RESCUE)reactionAudio(g,dt,pitchNoise);
 updateMix(g);refillMusic();
 if(defeat){
  // Kill disables the impact speaker at .08 s. MedicineDeath leaves the
  // medicine channel audible until the scene cut. Neither starts a revival.
  if(terminal&&(g->fx==PA_SFX_TEMP_GUNSHOT_LIVE||g->fx==PA_SFX_PLAYER_DEATH_MEDICINE)){
   int ch=cueChannel(g->fx);
   effectOn(ch,g->fx,1.f);
   CueStream *v=&audio.voices[ch-1];
   unsigned length=g->fx==PA_SFX_PLAYER_DEATH_MEDICINE?11025:1764;
   if(v->sample==g->fx&&v->limit>length)v->limit=length;
  }
  for(int i=1;i<AUDIO_CHANNELS;i++)refillCue(i);
  return;
 }
 actionAudio(g,dt);
 roomAudio(g,dt,pitchNoise);
 // SelectedPill stops the question immediately for either answer. The
 // original 116.57 s source is a single play, not an infinite loop.
 CueStream *question=&audio.voices[PILL_QUESTION_CH-1];
 if(question->sample==PA_SFX_PILL_CHOICE_AUDIO&&
    (g->fx==PA_SFX_PILL_SELECT1||g->screen!=ENTRY||g->pillStage!=1)){
  ndspChnWaveBufClear(PILL_QUESTION_CH);
  question->sample=-1;
 }
 // Vary pitch independently of the session RNG.
 float pitch=1.f;
 if(g->fx==PA_SFX_PILL_CHOICE_AUDIO)pitch=.85f;
 if(g->fx==PA_SFX_DEFIB_CONSOLE_BEEP)pitch=.8f+(pitchNoise%201)*.001f;
 if(g->fx==PA_SFX_SIGNATURE_MACHINE_KEY_PRESS||g->fx==PA_SFX_SIGNATURE_MACHINE_LETTER_PUNCH)
  pitch=.95f+(pitchNoise%51)*.001f;
 int key=itemAudio(g,dt,pitchNoise,g->fx,&pitch);
 if(key==PA_SFX_DEALER_HANDS_ON_TABLE||key==PA_SFX_DEALER_HANDS_ON_TABLE_CUFFED){
  // Match stage.h's returnPose for both the mid-round and INDICATOR arrivals.
  if(g->screen==INDICATOR||g->screen==ACT)
   key=g->view.cuffed[GP_DEALER]?PA_SFX_DEALER_HANDS_ON_TABLE_CUFFED:PA_SFX_DEALER_HANDS_ON_TABLE;
  pitch=.9f+(pitchNoise%101)*.001f;
 }
 if(g->screen==MENU)audio.grab=0;
 if(g->screen==LOADING){
  loadingAudio(g,dt);
  if(key==PA_SFX_RACK_SHOTGUN)key=-1;
  if(key==PA_SFX_CRACK1)key+=pitchNoise%6;
 }
 effectRate(key,pitch);
 // RoundManager.EndMainBatch stops this clip at 2.33 s. End the last
 // PCM block there: an interrupted 4096-sample block can otherwise
 // resume when NDSP reuses the channel for the next counter update.
 if(g->screen==ACT&&key==PA_SFX_WINNER){
  CueStream *win=&audio.voices[INDICATOR_CH-1];
  unsigned cap=(233u*play_audio_sample_assets[key].rate+50)/100;
  if(win->sample==key&&win->limit>cap)win->limit=cap;
 }
 Speech d=speechAt(g);
 if(d.shown&&(d.began!=audio.lastLine||d.shown!=audio.lastLetter)){
  audio.lastLine=d.began;audio.lastLetter=d.shown;
  float click=(d.low?.2f:.5f)+((d.began^d.shown*2654435761u)%101)*.001f;
  effectRate(g->screen==RESCUE?PA_SFX_DIALOGUE_CLICK1:PA_SFX_DIALOGUE_CLICK4,click);
 }
 if(g->counterFx>=0)effectRate(g->counterFx,
  g->counterFx==PA_SFX_HEALTH_COUNTER_BEEP2?(thirdPanel(g)?.09f:.13f):1.f);
 for(int i=1;i<AUDIO_CHANNELS;i++)refillCue(i);
}
static void audioEnd(void){
 if(!audio.ok)return;
 for(int i=0;i<AUDIO_CHANNELS;i++)ndspChnWaveBufClear(i);
 ndspExit();
 if(audio.music)fclose(audio.music);
 if(audio.bank)fclose(audio.bank);
 free(audio.pages);
 linearFree(audio.pcm);
 audio.ok=false;
}
