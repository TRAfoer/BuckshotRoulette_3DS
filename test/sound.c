// Exercise the real stream producer with a deterministic consumer in place of NDSP.
#include "game.h"
#include <assert.h>
typedef int16_t s16;
typedef uint8_t u8;
typedef uint32_t u32;
typedef struct {s16 *data_vaddr;unsigned nsamples;int status;} ndspWaveBuf;
enum {NDSP_WBUF_PLAYING=2,NDSP_WBUF_QUEUED=1};
static bool paused[24];
static unsigned cleared[24],added[24],frames[24],peak[24],opens;
static float gain[24],rate[24];
static int dspResult;
#define SYSCLOCK_ARM11 (16756991u*16)
static uint64_t clockTick,openDelay;
static uint64_t svcGetSystemTick(void){return clockTick;}
static unsigned lowpass;
static bool ndspChnIirBiquadSetParamsLowPassFilter(int ch,float hz,float q){
 assert(!ch&&hz>=156&&hz<11025&&q==.5f);
 lowpass=(unsigned)hz;
 return true;
}
static void ndspChnIirBiquadSetEnable(int ch,bool enabled){
 assert(!ch&&!enabled);
 lowpass=0;
}
static void ndspChnSetMix(int ch,float *mix){assert(mix[0]==mix[1]);gain[ch]=mix[0];}
#define ndspInit() dspResult
#define R_FAILED(x) ((x)<0)
#define linearAlloc malloc
#define linearFree free
static unsigned resets[24];
#define ndspChnReset(x) (resets[x]++)
#define ndspChnSetInterp(x,y) ((void)0)
#define ndspChnSetFormat(x,y) ((void)0)
#define ndspChnSetPaused(x,y) (paused[x]=(y))
#define ndspChnSetRate(x,y) (rate[x]=(y))
#define ndspChnWaveBufClear(x) (cleared[x]++)
#define DSP_FlushDataCache(x,y) ((void)0)
#define ndspExit() ((void)0)
static FILE *openRom(const char *path,const char *mode){
 char buf[90];assert(!strncmp(path,"romfs:/",7));
 snprintf(buf,sizeof(buf),"romfs/%s",path+7);
 FILE *f=fopen(buf,mode);assert(f);opens++;clockTick+=openDelay;return f;
}
static s16 *gold;
static unsigned available;
static void ndspChnWaveBufAdd(int ch,ndspWaveBuf *wave){
 assert(ch>=0&&ch<24&&!paused[ch]&&wave->nsamples);
 added[ch]++;wave->status=NDSP_WBUF_QUEUED;
 unsigned n=wave->nsamples;
 if(gold){
  assert(n<=available);
  assert(!memcmp(wave->data_vaddr,gold,n*sizeof *gold));
  gold+=n;available-=n;
 }
 frames[ch]+=n;
 for(unsigned i=0;i<n;i++){
  unsigned level=abs(wave->data_vaddr[i]);
  if(level>peak[ch])peak[ch]=level;
 }
}
#define fopen openRom
#include "sound.h"
#undef fopen
static Game g;
static void tick(Screen screen,int sample){
 g.screen=screen;g.fx=sample;g.counterFx=-1;g.now+=2;
 audioTick(&g);
}
static uint64_t ticksForMs(unsigned ms){
 return ((uint64_t)ms*SYSCLOCK_ARM11+999)/1000;
}
static void testMusicClock(bool dsp){
 Game scene;setup(&scene,7);
 scene.fx=scene.counterFx=-1;scene.now=UINT32_MAX-100;
 clockTick=UINT64_MAX-SYSCLOCK_ARM11/2;
 assert(audio.ok==dsp&&!musicElapsedMs(&scene));
 audioTick(&scene);
 assert(!musicElapsedMs(&scene));
 clockTick+=ticksForMs(750); // The hardware counter crossed zero.
 scene.screen=FADE;audioTick(&scene);assert(musicElapsedMs(&scene)==750);
 // Opening a file can take time before the first PCM is submitted.
 scene.screen=ENTRY;openDelay=ticksForMs(75);
 audioTick(&scene);openDelay=0;
 assert(audio.track==PA_MUSIC_TECHNO&&!musicElapsedMs(&scene));
 // The simulation clock stalls during a room transfer while NDSP plays.
 clockTick+=ticksForMs(2410);
 scene.muted=true;scene.volume=0;audioTick(&scene);
 assert(musicElapsedMs(&scene)==2410);
 scene.now+=150;scene.pillStage=3;scene.view.epoch++;audioTick(&scene);
 assert(musicElapsedMs(&scene)==2410);
 scene.pillStage=0;scene.paused=true;audioTick(&scene);
 clockTick+=ticksForMs(3000001);audioTick(&scene);
 assert(musicElapsedMs(&scene)==2410);
 scene.paused=false;audioTick(&scene);
 clockTick+=ticksForMs(410);
 scene.screen=LOAD;scene.view.load_index++;scene.view.reload_count++;audioTick(&scene);
 assert(musicElapsedMs(&scene)==2820);
 // In-place song changes, same-song restarts and quitting from pause
 // must not inherit an old pause timestamp or an earlier track epoch.
 scene.view.major_round=1;audioTick(&scene);assert(!musicElapsedMs(&scene));
 clockTick+=ticksForMs(420);audioTick(&scene);assert(musicElapsedMs(&scene)==420);
 scene.view.major_round=2;audioTick(&scene);assert(!musicElapsedMs(&scene));
 clockTick+=ticksForMs(470);audioTick(&scene);assert(musicElapsedMs(&scene)==470);
 scene.view.epoch++;audioTick(&scene);assert(!musicElapsedMs(&scene));
 if(dsp)for(int j=1;j<MUSIC_BUFFERS;j++)audioTick(&scene);
 clockTick+=ticksForMs(5000);
 if(dsp)for(int j=0;j<MUSIC_BUFFERS;j++)audio.musicQ[j].status=0;
 unsigned actual=dsp?MUSIC_BUFFERS*CHUNK*1000/22050:5000;
 // An actual underrun consumes only the queued samples, then resumes.
 assert(musicElapsedMs(&scene)==actual);audioTick(&scene);
 clockTick+=ticksForMs(500);assert(musicElapsedMs(&scene)==actual+500);
 scene.paused=true;audioTick(&scene);clockTick+=ticksForMs(43000);
 scene.screen=MENU;scene.paused=false;audioTick(&scene);
 assert(audio.track==PA_MUSIC_MENU&&!musicElapsedMs(&scene));
 scene.screen=ENTRY;scene.view.major_round=0;audioTick(&scene);
 // Cross the physical loop boundary without dropping the accumulated time.
 uint64_t origin=clockTick;
 for(unsigned i=1;i<=245;i++){
  clockTick=origin+(uint64_t)i*CHUNK*SYSCLOCK_ARM11/22050;
  if(dsp)audio.musicQ[audio.musicNext].status=0;
  audioTick(&scene);
 }
 assert(245*CHUNK>play_audio_music_assets[PA_MUSIC_TECHNO].frames);
 assert(musicElapsedMs(&scene)==245*CHUNK*1000/22050);
 if(!dsp){
  clockTick=origin+UINT64_C(3600)*SYSCLOCK_ARM11;
  assert(musicElapsedMs(&scene)==3600000);
  clockTick=origin+UINT64_C(5000000)*SYSCLOCK_ARM11;
  assert(musicElapsedMs(&scene)==UINT32_MAX);
 }
 play_session_destroy(scene.session);
 printf("Music clock %s: load, pause, mute, epoch, rollover and loop OK\n",dsp?"NDSP":"silent");
}
static void checkMusic(int track,const char *path,Screen screen,unsigned major){
 const PlayAudioMusicAsset *song=&play_audio_music_assets[track];
 FILE *src=fopen(path,"rb");assert(src);
 unsigned n=song->frames;
 s16 *expected=malloc((n+2*CHUNK)*sizeof *expected);assert(expected);
 assert(fread(expected,2,n,src)==n&&fgetc(src)==EOF);fclose(src);
 unsigned end=song->loop?(n/CHUNK+2)*CHUNK:n;
 memcpy(expected+n,expected,(end-n)*sizeof *expected);
 gold=expected;available=end;peak[0]=frames[0]=0;
 g.view.major_round=major;
 tick(screen,-1);assert(audio.track==track);
 for(unsigned i=0;i<end/CHUNK&&available;i++){
  audio.musicQ[i%MUSIC_BUFFERS].status=0;tick(screen,-1);
 }
 assert(!available&&frames[0]==end&&peak[0]>128);
 if(!song->loop){
  assert(!audio.music);
  for(int j=0;j<MUSIC_BUFFERS*2;j++){audio.musicQ[j%MUSIC_BUFFERS].status=0;tick(screen,-1);}
  assert(frames[0]==n);
 }
 printf("music %d %u samples, %s verified\n",track,end,song->loop?"wrap":"EOF");
 gold=NULL;free(expected);
}
static void testMusic(void){
 checkMusic(PA_MUSIC_MENU,"romfs/menu.pcm",MENU,0);
 float menu=gain[0];assert(menu>0);
 assert(play_menu_start_begin(&g.fade,0,g.now,0));
 unsigned old=opens;
 g.now+=28;tick(FADE,PA_SFX_BUTTON_START_MAIN);
 assert(opens==old&&gain[0]==menu*.5f&&gain[GENERAL_A]>0);
 g.now+=28;tick(FADE,-1);assert(!gain[0]);
 for(int mode=0;mode<2;mode++){
  g.mode=mode;
  for(int round=0;round<3;round++){
   g.view.major_round=round;
   tick(CHOICE,-1);
   assert(audio.track==round&&gain[0]==0.f);
   for(int j=1;j<MUSIC_BUFFERS;j++)tick(CHOICE,-1);
   old=opens;long cursor=ftell(audio.music);
   g.now+=300;g.view.load_index++;g.view.reload_count++;
   tick(LOAD,-1);tick(CHOICE,-1);
   assert(opens==old&&ftell(audio.music)==cursor&&gain[0]==menu);
   tick(DEFEAT,-1);assert(audio.track==round&&opens==old&&!audio.music&&!gain[MUSIC_CH]);
  }
 }
 g.view.major_round=0;g.view.epoch++;tick(ENTRY,-1);
 old=opens;tick(SIGN,-1);assert(opens==old);
 tick(DEFEAT,-1);g.view.epoch++;tick(ENTRY,-1);
 assert(opens==old+1&&audio.track==PA_MUSIC_TECHNO);
 g.now+=300;tick(CHOICE,-1);
 g.volume=5;tick(CHOICE,-1);assert(gain[0]==menu*.5f);
 float effect=gain[GENERAL_A];g.muted=true;tick(CHOICE,-1);
 assert(gain[0]==0&&gain[GENERAL_A]==effect&&effect>0);
 g.volume=0;tick(CHOICE,-1);for(int i=0;i<AUDIO_CHANNELS;i++)assert(!gain[i]);
 g.volume=10;g.muted=false;tick(MENU,-1);
 checkMusic(PA_MUSIC_TECHNO,"romfs/techno.pcm",ENTRY,0);
 checkMusic(PA_MUSIC_ERROR,"romfs/error.pcm",CHOICE,1);
 checkMusic(PA_MUSIC_ROOM,"romfs/room.pcm",CHOICE,2);
 checkMusic(PA_MUSIC_ENDING,"romfs/ending.pcm",PRIZE_OPEN,2);
 old=opens;tick(ENDING,-1);assert(opens==old&&audio.track==PA_MUSIC_ENDING);
}
static void testOverlap(void){
 tick(MENU,-1);tick(ENTRY,-1);
 tick(SIGN,PA_SFX_SIGNATURE_MACHINE_BOOTUP_HIGH_PASS);
 unsigned power=cleared[POWER_CH];
 tick(SIGN,PA_SFX_SIGNATURE_MACHINE_KEY_PRESS);
 tick(SIGN,PA_SFX_SIGNATURE_MACHINE_LETTER_PUNCH);
 assert(cleared[POWER_CH]==power);
 tick(SIGN,PA_SFX_SIGNATURE_MACHINE_SHUTDOWN1);
 assert(cleared[POWER_CH]==power+1);
 g.view.major_round=2;
 tick(CONSOLE_SETUP,PA_SFX_DEFIB_MOTOR);tick(CONSOLE_SETUP,PA_SFX_DEFIB_BOOTUP);
 unsigned motor=cleared[MOTOR_CH];power=cleared[POWER_CH];
 float last=0;int changed=0;
 for(int i=0;i<5;i++){
  g.now+=3;tick(CONSOLE_SETUP,PA_SFX_DEFIB_CONSOLE_BEEP);
  float r=rate[INDICATOR_CH];
  assert(r>=22050*.8f&&r<=22050);
  if(last&&r!=last)changed++;
  last=r;
 }
 assert(changed&&cleared[MOTOR_CH]==motor&&cleared[POWER_CH]==power);
 tick(CONSOLE_SETUP,PA_SFX_DEFIB_BLADE_OPEN);tick(CONSOLE_SETUP,PA_SFX_DEFIB_BLADE_MOVE);
 assert(added[OPEN_CH]&&added[MOVE_CH]&&cleared[POWER_CH]==power);
 long p=ftell(audio.music);
 audio.musicQ[audio.musicNext].status=0;
 CueStream *v=&audio.voices[POWER_CH-1];
 v->queue[v->next].status=0;unsigned frame=v->frame;
 g.paused=true;tick(CONSOLE_SETUP,-1);
 for(int i=0;i<AUDIO_CHANNELS;i++)assert(paused[i]);
 assert(ftell(audio.music)==p&&v->frame==frame);
 g.paused=false;tick(CONSOLE_SETUP,-1);
 assert(ftell(audio.music)>p&&v->frame==frame+CHUNK&&cleared[POWER_CH]==power);
 g.paused=true;tick(CONSOLE_SETUP,-1);
 g.paused=false;tick(MENU,-1);
 assert(audio.track==PA_MUSIC_MENU);
 for(int i=1;i<AUDIO_CHANNELS;i++)assert(!paused[i]&&audio.voices[i-1].sample<0);
}
static int channelFor(int key){
 for(int i=1;i<AUDIO_CHANNELS;i++)if(audio.voices[i-1].sample==key)return i;
 return -1;
}
static void testEntrance(void){
 tick(MENU,-1);assert(!lowpass);
 g.mode=0;g.view.major_round=0;g.view.epoch++;
 play_entrance_flow_begin(&g.entrance,0,g.now);
 tick(ENTRY,-1);assert(lowpass==156);
 unsigned start=audio.start,loaded=opens;
 // A 120-tick SD read can start with the head buffer nearly exhausted.
 assert((MUSIC_BUFFERS-1)*CHUNK>2*22050);
 assert(audio.submitted==CHUNK);
 for(unsigned i=1;i<MUSIC_BUFFERS;i++){
  tick(ENTRY,-1);assert(audio.submitted==(i+1)*CHUNK);
 }
 for(unsigned i=0;i<MUSIC_BUFFERS;i++)
  assert(waveBusy(&audio.musicQ[i])&&audio.musicQ[i].data_vaddr==audio.pcm+CHUNK*i);
 // The player can decline, return to the same room and select the bottle
 // again before the preceding reply finishes.
 for(int yes=0;yes<=1;yes++){
  g.pillStage=1;tick(ENTRY,PA_SFX_PILL_GRAB2);
  int grab=channelFor(PA_SFX_PILL_GRAB2);
  assert(grab>0&&rate[grab]==22050);
  assert(audio.voices[grab-1].queue[0].data_vaddr>=audio.pcm+MUSIC_BUFFERS*CHUNK);
  unsigned prev=cleared[grab];
  g.now+=34;tick(ENTRY,PA_SFX_PILL_CHOICE_AUDIO);
  assert(cleared[grab]==prev&&channelFor(PA_SFX_PILL_CHOICE_AUDIO)==PILL_QUESTION_CH);
  assert(rate[PILL_QUESTION_CH]==22050.f*.85f&&!play_audio_sample_assets[PA_SFX_PILL_CHOICE_AUDIO].loop);
  unsigned q=cleared[PILL_QUESTION_CH];
  g.paused=true;tick(ENTRY,-1);assert(paused[PILL_QUESTION_CH]);
  g.paused=false;tick(ENTRY,-1);assert(cleared[PILL_QUESTION_CH]==q);
  g.now+=54;g.pillStage=2;tick(ENTRY,PA_SFX_PILL_SELECT1);
  assert(cleared[PILL_QUESTION_CH]==q+1&&channelFor(PA_SFX_PILL_CHOICE_AUDIO)<0);
  assert(channelFor(PA_SFX_PILL_SELECT1)==PILL_REPLY_CH&&rate[PILL_REPLY_CH]==22050);
  unsigned reply=cleared[PILL_REPLY_CH];
  g.now+=121;g.pillStage=3;if(yes){g.mode=1;g.view.epoch++;}
  tick(ENTRY,-1);g.now+=34;g.pillStage=0;tick(ENTRY,-1);
  assert(audio.epoch==g.view.epoch&&audio.start==start&&opens==loaded);
  assert(reply==cleared[PILL_REPLY_CH]&&channelFor(PA_SFX_PILL_SELECT1)==PILL_REPLY_CH);
 }
 // Both source clips contain the approach and kick. No retrigger at
 // the point of impact. The second also overlaps the dealer's arrival.
 PlayEntranceFlow *e=&g.entrance;
 e->phase=PLAY_ENTRANCE_EXIT;e->origin=g.now+2;
 tick(ENTRY,PA_SFX_KICK_DOOR_ENTER_LOBBY);
 int lobby=channelFor(PA_SFX_KICK_DOOR_ENTER_LOBBY);
 assert(lobby>0&&rate[lobby]==22050&&channelFor(PA_SFX_PILL_SELECT1)==PILL_REPLY_CH);
 unsigned count=cleared[lobby];
 for(unsigned t=2;t<300;t+=2){
  tick(ENTRY,-1);
  if(t<=104)assert(lowpass==156);
  if(t==134)assert(lowpass>4700&&lowpass<4800);
  if(t>=204)assert(!lowpass);
  assert(cleared[lobby]==count);
 }
 e->phase=PLAY_ENTRANCE_CORRIDOR;tick(ENTRY,-1);assert(!lowpass);
 e->phase=PLAY_ENTRANCE_ENTER;e->origin=g.now+2;
 tick(ENTRY,PA_SFX_KICK_DOOR_ENTER_BACKROOM);
 int back=channelFor(PA_SFX_KICK_DOOR_ENTER_BACKROOM);
 assert(back>0&&rate[back]==22050);
 count=cleared[back];
 for(unsigned t=2;t<=352;t+=2){
  if(t==330)e->phase=PLAY_ENTRANCE_DONE;
  tick(t<330?ENTRY:SIGN,t==248?PA_SFX_DEALER_HANDS_ON_TABLE:-1);
  if(t<=52)assert(!lowpass);
  if(t==202)assert(lowpass>3500&&lowpass<3700);
  assert(cleared[back]==count);
 }
 int hands=channelFor(PA_SFX_DEALER_HANDS_ON_TABLE);
 assert(lowpass==156&&hands>0&&rate[hands]>=22050*.9f&&rate[hands]<=22050);
 g.view.major_round=2;tick(CHOICE,-1);assert(lowpass==436);
 tick(MENU,-1);assert(!lowpass&&channelFor(PA_SFX_PILL_SELECT1)<0);
 g.pillStage=1;tick(ENTRY,PA_SFX_PILL_CHOICE_AUDIO);tick(MENU,-1);
 assert(channelFor(PA_SFX_PILL_CHOICE_AUDIO)<0);
 g.pillStage=0;
 puts("Pill cue overlap, stop, restart, door tracks, dealer and music filters verified");
}
// Send the same touches to the real game clock. Verify the sound event
// occurs once at a source key, including when a frame steps over the key.
static int advanceGame(Game *game,int x,int y,unsigned dt){
 update(game,(Input){0,x,y},dt,123);
 assert(game->screen!=ERROR_VIEW);
 audioTick(game);
 return game->fx;
}
static void testIntroEvents(unsigned dt){
 Game game;setup(&game,42);
 assert(advanceGame(&game,160,90,1)==PA_SFX_BUTTON_START_MAIN);
 for(int t=0;t<110;t++)advanceGame(&game,-1,-1,1);
 assert(game.screen==ENTRY&&lowerScene(&game));
 unsigned start=audio.start,loaded=opens;
 for(int yes=0;yes<=1;yes++){
  assert(advanceGame(&game,78,140,1)==PA_SFX_PILL_GRAB2);
  unsigned at=game.now;
  for(unsigned t=0;t<96;t+=dt){
   int expected=t<36&&t+dt>=36?PA_SFX_PILL_CHOICE_AUDIO:-1;
   assert(advanceGame(&game,-1,-1,dt)==expected);
  }
  assert(game.now-at>=96&&game.pillStage==1);
  assert(advanceGame(&game,yes?90:232,158,1)==PA_SFX_PILL_SELECT1);
  for(unsigned t=0;t<159;t++){
   assert(advanceGame(&game,-1,-1,1)==-1);
   assert(game.pillStage==(t<122?2:t<158?3:0));
   assert(channelFor(PA_SFX_PILL_CHOICE_AUDIO)<0&&channelFor(PA_SFX_PILL_SELECT1)==PILL_REPLY_CH);
   assert(audio.start==start&&opens==loaded);
  }
  assert(game.mode==yes);
 }
 unsigned beatOrigin=game.entrance.bpm_origin;
 for(int room=0;room<=1;room++){
  PlayEntranceFlow *e=&game.entrance;
  unsigned moving=room?PLAY_ENTRANCE_ENTER:PLAY_ENTRANCE_EXIT;
  // IntroManager starts the camera and the full sound clip on the tap,
  // including taps between two attacks of the club light.
  int first=advanceGame(&game,160,120,1);
  assert(!e->queued&&e->phase==moving&&e->origin==game.now);
  assert(e->bpm_origin==beatOrigin);
  assert(first==(room?PA_SFX_KICK_DOOR_ENTER_BACKROOM:PA_SFX_KICK_DOOR_ENTER_LOBBY));
  unsigned duration=room?330:300;
  for(unsigned t=0;t<duration;t+=dt){
   assert(e->phase==moving);
   int expected=room&&t<247&&t+dt>=247?PA_SFX_DEALER_HANDS_ON_TABLE:-1;
   assert(advanceGame(&game,-1,-1,dt)==expected);
  }
  assert(e->phase==(room?PLAY_ENTRANCE_DONE:PLAY_ENTRANCE_CORRIDOR));
 }
 assert(game.screen==SIGN);
 play_session_destroy(game.session);
}
// Both footsteps and impacts are baked into the untrimmed source tracks.
// Locate each clip's loudest 1/60 s window independently of its trigger.
static void checkImpact(const s16 *samples,unsigned count,unsigned start,unsigned end){
 uint64_t maximum=0;
 unsigned peakTick=0;
 for(unsigned tick=0;tick*22050/60<count;tick++){
  uint64_t energy=0;
  for(unsigned j=tick*22050/60;j<(tick+1)*22050/60&&j<count;j++)
   energy+=(uint64_t)((int)samples[j]*samples[j]);
  if(energy>maximum){maximum=energy;peakTick=tick;}
 }
 assert(peakTick>=start&&peakTick<=end);
}
static void testCues(void){
 FILE *src=fopen("romfs/sfx.bin","rb");assert(src);
 unsigned n=0,total=0,longCues=0;
 for(int k=0;k<PA_SAMPLE_COUNT;k++)if(audio.offsets[k]){
  const PlayAudioSampleAsset *s=play_audio_sample_assets+k;
  u8 *raw=malloc(s->data_bytes);s16 *expected=malloc(s->frames*sizeof *expected);
  assert(raw&&expected&&!fseek(src,audio.offsets[k],SEEK_SET));
  assert(fread(raw,1,s->data_bytes,src)==s->data_bytes);
  PlayImaState ima;assert(play_ima_begin(&ima,raw));
  unsigned pos=1;expected[0]=ima.predictor;
  for(unsigned j=4;pos<s->frames;j++){
   expected[pos++]=play_ima_decode(&ima,raw[j]&15);
   if(pos<s->frames)expected[pos++]=play_ima_decode(&ima,raw[j]>>4);
  }
  if(k==PA_SFX_PILL_GRAB2)checkImpact(expected,s->frames,18,48);
  if(k==PA_SFX_KICK_DOOR_ENTER_LOBBY)checkImpact(expected,s->frames,88,96);
  if(k==PA_SFX_KICK_DOOR_ENTER_BACKROOM)checkImpact(expected,s->frames,207,215);
  unsigned skip=k==PA_SFX_ROUND_BLINKER_WAVE?1422:0;
  gold=expected+skip;available=s->frames-skip;total+=available;
  longCues+=s->frames>65536;
  effectRate(k,1.f);
  int ch=1;while(ch<AUDIO_CHANNELS&&audio.voices[ch-1].sample!=k)ch++;
  assert(ch<AUDIO_CHANNELS);
  peak[ch]=frames[ch]=0;
  CueStream *v=&audio.voices[ch-1];
  for(unsigned i=0;i<2+s->frames/CHUNK;i++){
   refillCue(ch);
   v->queue[i%AUDIO_BUFFERS].status=0;
  }
  assert(!available&&peak[ch]>6&&frames[ch]==s->frames-skip);
  gold=NULL;free(raw);free(expected);n++;
 }
 fclose(src);
 assert(n==132&&longCues);
 printf("%u cues, %u exact samples, including %u longer than 65536\n",n,total,longCues);
}
static void testBadCue(void){
 const int key=PA_SFX_DEFIB_MOTOR;
 unsigned before=added[MOTOR_CH],original=audio.offsets[key];
 assert(!fseek(audio.bank,0,SEEK_END));
 long size=ftell(audio.bank);assert(size>4);
 // A short read or out-of-range address must not queue stale PCM.
 u32 bad[]={0,(u32)size-2,UINT32_MAX};
 for(unsigned i=0;i<sizeof bad/sizeof *bad;i++){
  audio.offsets[key]=bad[i];
  effectRate(key,1.f);refillCue(MOTOR_CH);
  assert(added[MOTOR_CH]==before);
 }
 audio.offsets[key]=original;
 effectRate(key,1.f);refillCue(MOTOR_CH);
 assert(added[MOTOR_CH]==before+1);
 for(int i=1;i<AUDIO_BUFFERS;i++)refillCue(MOTOR_CH);
 assert(added[MOTOR_CH]==before+AUDIO_BUFFERS);
 // Cached UI bytes are subject to the same IMA header checks as a file read.
 before=added[DIALOGUE_CH];
 u8 index=audio.quick[0][2];audio.quick[0][2]=89;
 effectRate(PA_SFX_DIALOGUE_CLICK4,1.f);refillCue(DIALOGUE_CH);
 assert(added[DIALOGUE_CH]==before);
 audio.quick[0][2]=index;
 effectRate(PA_SFX_DIALOGUE_CLICK4,1.f);refillCue(DIALOGUE_CH);
 assert(added[DIALOGUE_CH]>before);
}
#include "sound_tempo.h"
#include "sound_balance.h"
#include "sound_action.h"
#include "sound_cuffs.h"
#include "sound_defeat.h"
int main(void){
 setup(&g,1);update(&g,(Input){0,-1,-1},1,0);
 dspResult=-1;audioStart();testMusicClock(false);audioEnd();assert(!audio.ok&&!opens);
 dspResult=0;audioStart();testMusicClock(true);audioEnd();audioStart();assert(audio.ok);
 for(int i=0;i<QUICK_COUNT;i++)assert(audio.ready[i]);
 testMusic();testOverlap();testEntrance();
 testIntroEvents(1);testIntroEvents(7);
 testActionSounds();testCues();testBadCue();
 testTempo();testLoadingAudio();testRevival();
 testPageCache();testItemSpeakers();testRoomSpeakers();testCuffSounds();
 testDefeatAudio();
 audioEnd();play_session_destroy(g.session);
}
