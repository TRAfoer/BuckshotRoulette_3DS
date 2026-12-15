// Tests run the production audioTick against the NDSP call recorder.
static void heard(Game *s,unsigned at,int key){
 s->now=at;s->fx=key;s->counterFx=-1;
 audioTick(s);
}
static void testTempo(void){
 Game s={.screen=MENU,.volume=10};
 heard(&s,10,-1);
 s.screen=ACT;s.origin=20;heard(&s,20,-1);
 s.slowActive=true;s.slowAt=500;
 heard(&s,500,PA_SFX_TEMP_GUNSHOT_LIVE);
 int hit=channelFor(PA_SFX_TEMP_GUNSHOT_LIVE);
 assert(hit>0&&rate[hit]==6615&&rate[MUSIC_CH]==6615);
 clockTick+=ticksForMs(1000);
 unsigned before=musicElapsedMs(&s);
 assert(before==299||before==300);
 heard(&s,509,-1);
 assert(channelFor(PA_SFX_SPLATTER1)<0);
 heard(&s,513,-1);
 int splat=channelFor(PA_SFX_SPLATTER1);
 assert(splat>0&&splat!=hit&&rate[splat]>=6615&&rate[splat]<=11025);
 float fixed=rate[splat];
 unsigned count=cleared[splat];
 heard(&s,524,PA_SFX_DEALER_FLY_AWAY_CRASH2);
 int crash=channelFor(PA_SFX_DEALER_FLY_AWAY_CRASH2);
 assert(crash>0&&crash!=hit&&crash!=splat&&rate[crash]==rate[hit]);
 heard(&s,710,PA_SFX_HEALTH_COUNTER_REDUCE_HEALTH);
 int noise=channelFor(PA_SFX_HEALTH_COUNTER_REDUCE_HEALTH);
 assert(noise>0&&rate[noise]==rate[MUSIC_CH]&&fabsf(rate[noise]/22050.f-.876256f)<.0001f);
 assert(rate[splat]==fixed&&cleared[splat]==count);
 s.paused=true;heard(&s,710,-1);clockTick+=ticksForMs(4000);
 assert(musicElapsedMs(&s)==before);
 s.paused=false;heard(&s,710,-1);
 clockTick+=ticksForMs(500);assert(musicElapsedMs(&s)==738);
 heard(&s,740,PA_SFX_ROUND_INDICATOR_SHUT_DOWN);
 unsigned oldFrames=frames[INDICATOR_CH];
 heard(&s,800,PA_SFX_WINNER);
 int winner=channelFor(PA_SFX_WINNER);assert(winner==INDICATOR_CH);
 CueStream *v=audio.voices+winner-1;
 for(unsigned i=0;i<16;i++){
  v->queue[i%AUDIO_BUFFERS].status=0;refillCue(winner);
 }
 assert(frames[winner]-oldFrames==51377);
 s.slowActive=false;heard(&s,920,-1);
 assert(rate[MUSIC_CH]==22050&&rate[crash]==22050&&rate[splat]==fixed);
 s.batchQuiet=true;heard(&s,940,PA_SFX_ROUND_INDICATOR_SHUT_DOWN);
 assert(!gain[0]&&channelFor(PA_SFX_WINNER)<0&&!musicElapsedMs(&s));
 unsigned prev=opens;s.view.major_round=1;s.screen=LOAD;
 heard(&s,1000,-1);assert(opens==prev&&!gain[0]);
 s.batchQuiet=false;s.nextTrackAt=1060;heard(&s,1060,-1);
 assert(opens==prev+1&&audio.track==1&&!gain[0]&&rate[MUSIC_CH]==22050);
 heard(&s,1210,-1);assert(fabsf(gain[0]-.1175f)<.00001f);
 s.slowActive=true;s.slowAt=1208;heard(&s,1216,PA_SFX_TEMP_GUNSHOT_LIVE);
 s.screen=MENU;heard(&s,1217,-1);
 assert(rate[MUSIC_CH]==22050&&channelFor(PA_SFX_TEMP_GUNSHOT_LIVE)<0);
 s.screen=PAYOUT;s.slowActive=false;heard(&s,1218,PA_SFX_WINNER);
 assert(channelFor(PA_SFX_WINNER)==winner&&v->limit==play_audio_sample_assets[PA_SFX_WINNER].frames);
 assert(v->limit>51377);
 puts("Selective pitch, one-shot overlap, muted intermission, restart and music clock OK");
}
static void testLoadingAudio(void){
 for(unsigned step=1;step<=9;step++)for(int fast=0;fast<=1;fast++){
  Game s={.screen=MENU,.volume=10,.mode=fast,.readLines=3};
  heard(&s,1,-1);s.screen=LOADING;s.origin=UINT32_MAX-103;
  s.view.upcoming_load.live=3;s.view.upcoming_load.blank=5;
  unsigned home=returnHomeAt(&s),stamp[]={loadLead(&s)+39,home-48,home-42,home-18,home,home+18};
  int samples[]={72,68,123,124,72,58};
  int loads=0,cracks=0;
  for(unsigned t=0;t<home+36;t+=step){
   s.now=s.origin+t;s.fx=-1;loadingCues(&s,step);
   unsigned before=added[GENERAL_A]+added[GENERAL_B];
   heard(&s,s.now,s.fx);
   if(s.fx==84){
    int ch=channelFor(84);
    assert(ch>0&&added[GENERAL_A]+added[GENERAL_B]>before);
    CueStream *fresh=&audio.voices[GENERAL_A+audio.slot-1];
    assert(fresh->sample==84&&fresh->frame==CHUNK);
    loads++;
   }
   if(s.fx==16){
    int k=audio.voices[GENERAL_A+audio.slot-1].sample;
    assert(k>=16&&k<=21);cracks++;
   }
   for(int j=0;j<6;j++)if(t>=stamp[j]&&t-stamp[j]<step)assert(channelFor(samples[j])>0);
  }
  assert(loads==8&&cracks==2&&channelFor(122)<0);
 }
 puts("Original loading animation cues at normal/fast timing, steps 1..9 OK");
}
static void testRevival(void){
 Game s={.screen=MENU,.volume=10};
 heard(&s,1,-1);s.screen=ACT;heard(&s,2,-1);
 s.action.kind=PLAY_ACTION_SHOT;s.action.actor=GP_DEALER;s.action.target=GP_PLAYER;
 s.event.shell=GP_LIVE;s.resolved=true;s.origin=500;
 unsigned hit=s.origin+impact(&s);
 heard(&s,hit,146);assert(gain[0]>.23f);
 heard(&s,hit+5,-1);assert(!gain[0]);
 heard(&s,hit+29,-1);assert(channelFor(48)>0&&!gain[0]);
 heard(&s,hit+80,-1);assert(channelFor(80)>0&&!gain[0]&&!lowpass);
 heard(&s,hit+170,-1);assert(fabsf(gain[0]-.1175f)<.00001f&&lowpass>156);
 s.screen=CHOICE;heard(&s,hit+380,-1);
 assert(gain[0]>.23f&&lowpass==156);
 // Medicine skips the initial 0.08 s. Fatal events never queue recovery.
 s.screen=MENU;heard(&s,hit+381,-1);s.screen=ACT;
 s.action.kind=PLAY_ACTION_ITEM;s.action.effect=GP_MEDICINE;s.action.actor=GP_PLAYER;
 s.event.health_delta=-1;s.origin=hit+400;heard(&s,s.origin,-1);
 hit=s.origin+impact(&s);
 heard(&s,hit,120);assert(!gain[0]&&channelFor(48)<0);
 heard(&s,hit+25,-1);assert(channelFor(48)>0&&channelFor(80)<0);
 heard(&s,hit+76,-1);assert(channelFor(80)>0&&gain[0]>0);
 s.screen=MENU;heard(&s,hit+80,-1);s.screen=ACT;s.event.killed=true;
 s.origin=hit+100;heard(&s,s.origin,-1);
 hit=s.origin+impact(&s);
 heard(&s,hit,-1);heard(&s,hit+25,-1);heard(&s,hit+76,-1);
 assert(!audio.reviving&&channelFor(48)<0&&channelFor(80)<0);
 puts("Revival mute, discharge, heartbeat, filter return and volume envelope OK");
}
