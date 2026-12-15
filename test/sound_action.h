// ACT tracks in main.scn (60 Hz). The times below include the 3DS pose
// start. Verify actual PCM submissions even when a frame skips a key.
static void testActionSounds(void){
 static const struct {
  GpActor actor,target;
  GpShell shell;
  unsigned at[4];
  int clip[4];
 } takes[]={
  {GP_PLAYER,GP_PLAYER,GP_BLANK,{189,201,273,297},{68,72,123,124}},
  {GP_PLAYER,GP_DEALER,GP_BLANK,{183,225,243,267},{66,67,123,124}},
  {GP_DEALER,GP_PLAYER,GP_BLANK,{270,324,334,0},{70,123,124,-1}},
  {GP_DEALER,GP_DEALER,GP_BLANK,{270,288,330,348},{69,71,123,124}},
  {GP_PLAYER,GP_DEALER,GP_LIVE,{183,225,243,267},{66,67,123,124}},
  {GP_DEALER,GP_PLAYER,GP_LIVE,{270,324,334,0},{70,123,124,-1}},
  {GP_PLAYER,GP_PLAYER,GP_LIVE,{0},{-1,-1,-1,-1}},
  {GP_DEALER,GP_DEALER,GP_LIVE,{0},{-1,-1,-1,-1}},
 };
 for(unsigned step=1;step<=9;step++)for(unsigned i=0;i<sizeof takes/sizeof *takes;i++){
  Game s={.screen=MENU,.volume=10};
  unsigned origin=UINT32_MAX-236;
  heard(&s,origin-1,-1);
  s.screen=ACT;s.origin=origin;
  s.action=(PlayAction){.actor=takes[i].actor,.target=takes[i].target,.kind=PLAY_ACTION_SHOT};
  unsigned hit=impact(&s);
  unsigned events=0;
  int first=-1;
  for(unsigned t=0;t<360;t+=step){
   s.now=origin+t;s.resolved=t>=hit;
   int key=-1;
   if(s.resolved){
    s.event.shell=takes[i].shell;
    if(t-hit<step)key=takes[i].shell==GP_LIVE?146:145;
    if(dealerHit(&s)&&cueDue(t-hit,step,24))key=32;
   }
   updateLoose(&s);
   int before[2]={channelFor(123),channelFor(124)};
   unsigned hits[2]={before[0]>0?cleared[before[0]]:0,before[1]>0?cleared[before[1]]:0};
   heard(&s,s.now,key);
   for(int k=0;k<4;k++){
    int clip=takes[i].clip[k];
    if(clip<0||!cueDue(t,step,takes[i].at[k]))continue;
    int ch=channelFor(clip);
    assert(ch>0&&audio.voices[ch-1].frame==CHUNK);
    assert(audio.voices[ch-1].queue[0].status==NDSP_WBUF_QUEUED);
    if(clip==123)first=ch;
    if(clip==124)assert(first>0&&first!=ch&&channelFor(123)==first);
    if(clip>=123){
     assert(gain[ch]>0);
     if(i==4)assert(channelFor(32)>0&&channelFor(146)>0);
     if(i==5)assert(channelFor(48)>0&&channelFor(80)>0);
    }
    events++;
   }
   for(int j=0;j<2;j++)if(before[j]>0)assert(cleared[before[j]]==hits[j]);
   if(i>=6)assert(channelFor(123)<0&&channelFor(124)<0);
   if(first>0){
    unsigned count=cleared[first];
    s.paused=true;heard(&s,s.now,-1);
    s.paused=false;heard(&s,s.now,-1);
    assert(cleared[first]==count);
   }
  }
  assert(events==(i>=6?0u:i==2||i==5?3u:4u));
 }
 // A game-over branch must not produce a late cue in the next scene.
 Game terminal={.screen=MENU,.volume=10};
 heard(&terminal,1,-1);
 terminal.screen=ACT;
 terminal.action=(PlayAction){.kind=PLAY_ACTION_SHOT,.actor=GP_DEALER,.target=GP_PLAYER};
 terminal.resolved=true;
 terminal.event=(PlayEvent){.shell=GP_LIVE,.killed=true};
 for(unsigned t=234;t<365;t+=3){
  if(t>=339)terminal.screen=DEFEAT;
  heard(&terminal,t,-1);
  assert(channelFor(123)<0&&channelFor(124)<0);
 }
 // The slow branch advances in whole game ticks, sometimes zero. Existing
 // reaction tracks retain their channels when the animation accents arrive.
 terminal.screen=MENU;heard(&terminal,400,-1);
 terminal.screen=ACT;terminal.origin=500;
 terminal.action.actor=GP_PLAYER;terminal.action.target=GP_DEALER;
 terminal.now=terminal.origin+impact(&terminal);
 beginFinish(&terminal);heard(&terminal,terminal.now,146);
 unsigned n=0;
 while(age(&terminal)<300){
  unsigned dt=sceneTicks(&terminal,3);
  unsigned t=age(&terminal)+dt;
  heard(&terminal,terminal.now+dt,cueDue(t,dt,189)?32:-1);
  for(int j=0;j<2;j++){
   int ch=channelFor(123+j);
   unsigned when=243+24*j;
   if(t<when)assert(ch<0);
   else if(cueDue(t,dt,when)){
    assert(ch>0&&rate[ch]>2205&&rate[ch]<22050);
    assert(channelFor(32)>0&&channelFor(144)>0&&channelFor(146)>0);
    n++;
   }
  }
 }
 assert(n==2);
 puts("Four ACT tracks, both sides, terminal fade, slow motion, pauses, wrap and steps 1..9 OK");
}
