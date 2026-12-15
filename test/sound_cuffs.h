// Compare each hand animation to the single-player main.scn cue edges.
// A dropped display frame may cross an edge. A repeated display frame cannot.
static int crackChannel(void){
 int found=-1;
 for(int key=16;key<=21;key++){
  int at=channelFor(key);
  if(at>0){assert(found<0);found=at;}
 }
 return found;
}
static void testCuffSounds(void){
 Game s={.volume=10};
 const unsigned origin=UINT32_MAX-130;
 unsigned mask=0;
 for(unsigned step=1;step<=9;step++){
  for(int side=0;side<2;side++)for(int held=0;held<2;held++){
   s.screen=MENU;heard(&s,origin-1,-1);
   s.screen=CHECK_CUFF;s.origin=origin;s.cuffSide=side;
   s.view.cuffed[side]=held;
   unsigned stamp=side==GP_PLAYER?36:18;
   int key=side==GP_PLAYER?(held?111:110):(held?30:29);
   int ch=-1;unsigned hits=0;
   for(unsigned t=0;t<stamp+28;t+=step){
    heard(&s,origin+t,-1);
    for(int k=29;k<=30;k++)if(k!=key||t<stamp)assert(channelFor(k)<0);
    for(int k=110;k<=111;k++)if(k!=key||t<stamp)assert(channelFor(k)<0);
    if(t<stamp)continue;
    if(t-stamp<step){
     ch=channelFor(key);assert(ch>0&&rate[ch]==22050&&gain[ch]>.1f);
     assert(audio.voices[ch-1].frame==CHUNK);hits=cleared[ch];
     s.paused=true;heard(&s,s.now,-1);
     s.paused=false;heard(&s,s.now,-1);
    }
    assert(ch>0&&cleared[ch]==hits);
   }
  }
  for(int dealer=0;dealer<2;dealer++){
   s.screen=MENU;heard(&s,origin-1,-1);
   s.screen=ACT;s.origin=origin;s.previous=step&1?CHOICE:DONOR;
   s.action=(PlayAction){.kind=PLAY_ACTION_ITEM,.actor=dealer?GP_DEALER:GP_PLAYER,
    .effect=GP_HANDCUFFS,.stolen_slot=-1};
   unsigned start=dealer?dealerPickup(&s):takeDelay(&s);
   unsigned second=start+(dealer?72:54);
   int key=dealer?38:116,use=-1,follow=-1;unsigned hits=0,followHits=0;
   for(unsigned t=0;t<start+156;t+=step){
    // Live play supplies the legacy cue. Reels can omit it.
    int fx=(step&1)&&cueDue(t,step,dealer?start:impact(&s))?key:-1;
    heard(&s,origin+t,t?fx:PA_SFX_CHECK_ITEM_PICKUP);
    if(!dealer)assert(channelFor(93)>0);
    if(t<start)assert(channelFor(key)<0);
    else if(t-start<step){
     use=channelFor(key);assert(use>0&&audio.voices[use-1].frame==CHUNK);
     hits=cleared[use];
    }else assert(use>0&&cleared[use]==hits);
    if(dealer)assert(crackChannel()<0);
    else assert(channelFor(111)<0);
    int next=dealer?channelFor(111):crackChannel();
    if(t<second)assert(next<0);
    else if(t-second<step){
     follow=next;assert(follow>0&&follow!=use);
     assert(audio.voices[follow-1].frame==CHUNK);
     if(!dealer)mask|=1u<<(audio.voices[follow-1].sample-16);
     followHits=cleared[follow];
     heard(&s,s.now,-1);assert(cleared[follow]==followHits);
    }else assert(follow>0&&cleared[follow]==followHits);
   }
  }
 }
 assert(mask&&(mask&(mask-1)));
 // A new round can remove both pairs, followed by UI clicks at the table.
 s.screen=MENU;heard(&s,1,-1);s.screen=CHECK_CUFF;
 s.view.cuffed[0]=s.view.cuffed[1]=false;
 s.cuffSide=GP_DEALER;s.origin=2;heard(&s,20,-1);
 int first=channelFor(29);assert(first>0);
 s.cuffSide=GP_PLAYER;s.origin+=46;heard(&s,84,-1);
 int last=channelFor(110);assert(last>0&&first!=last);
 s.screen=CHOICE;
 for(unsigned i=85;i<=90;i++)heard(&s,i,PA_SFX_BUTTON_HOVER);
 assert(channelFor(29)==first&&channelFor(110)==last);
 s.screen=MENU;heard(&s,91,-1);
 // DealerIntelligence selects one of two table arrivals at .9..1.0.
 for(int held=0;held<2;held++){
  s.screen=INDICATOR;s.returning=true;s.view.cuffed[GP_DEALER]=held;
  heard(&s,s.now+7,33);
  int ch=channelFor(held?34:33);assert(ch>0&&rate[ch]>=19845&&rate[ch]<22050);
  assert(channelFor(held?33:34)<0);
  s.screen=MENU;heard(&s,s.now+2,-1);
 }
 puts("Both cuff animations, checks and releases at steps 1..9, pause, wraparound and overlap OK");
}
