// Single-player clips selected by the original item scenes and managers.
static void testPageCache(void){
 assert(audio.pages&&sizeof *audio.pages*CUE_PAGES==131264);
 memset(audio.pages,0,sizeof *audio.pages*CUE_PAGES);audio.page=0;
 effectRate(PA_SFX_MAIN_COMPARTMENT_SHOW_ITEMS,1);
 int ch=channelFor(PA_SFX_MAIN_COMPARTMENT_SHOW_ITEMS);
 assert(ch>0);
 CueStream *v=&audio.voices[ch-1];
 for(int j=0;j<4;j++){
  refillCue(ch);
  assert(audio.page==1&&v->frame==(unsigned)(j+1)*CHUNK);
 }
 v->queue[0].status=0;refillCue(ch);
 assert(audio.page==2&&v->frame==5*CHUNK);
 effectRate(PA_SFX_MAIN_COMPARTMENT_SHOW_ITEMS,1);refillCue(ch);
 assert(audio.page==2&&v->frame==CHUNK);
 // Compare an entire decoded block through the low-memory path.
 CuePage *pages=audio.pages;audio.pages=NULL;
 s16 cached[CHUNK];memcpy(cached,v->queue[0].data_vaddr,sizeof cached);
 effectRate(PA_SFX_MAIN_COMPARTMENT_SHOW_ITEMS,1);refillCue(ch);
 assert(!memcmp(cached,v->queue[0].data_vaddr,sizeof cached));
 audio.pages=pages;
 puts("Compressed page cache, repeat and direct-read fallback OK");
}
static void testItemSpeakers(void){
 Game s={.screen=MENU,.volume=10};
 heard(&s,5,-1);
 s.screen=CASE_OPEN;heard(&s,7,PA_SFX_MAIN_COMPARTMENT_SHOW_ITEMS);
 int table=channelFor(87);assert(table>0);
 for(unsigned t=9;t<147;t+=2){
  // The table sample must survive a burst of other sounds.
  heard(&s,t,t%4==1?PA_SFX_BUTTON_PRESS3:PA_SFX_BUTTON_HOVER);
  assert(channelFor(87)==table);
 }
 s.screen=CLEAR_DECK;heard(&s,200,PA_SFX_MAIN_COMPARTMENT_CLEAR);
 assert(channelFor(85)==table);
 s.screen=CASE_OPEN;heard(&s,210,PA_SFX_BRIEFCASE_COMPARTMENT_SHOW);
 int lid=channelFor(3);assert(lid>0&&lid!=table);
 const int grab[]={90,92,95,97,93,96,94,91,89};
 const int put[]={102,104,108,106,105,109,107,103,101};
 for(int i=0;i<9;i++){
  s.screen=GRANT;s.delivery=TAKING;s.grant.item=(GpItem)(i+1);
  heard(&s,s.now+5,PA_SFX_CHECK_ITEM_PICKUP);
  int ch=channelFor(60+i%5);assert(ch>0&&ch!=lid&&ch!=table);
  s.delivery=PLACING;
  heard(&s,s.now+27,-1);
  int placed=channelFor(put[i]);
  assert(placed>0&&placed!=table&&placed!=lid&&placed!=ch);
  unsigned hits=cleared[placed];
  heard(&s,s.now+6,-1);assert(cleared[placed]==hits);
  if(i==8){
   s.screen=CASE_CLOSE;heard(&s,s.now+21,PA_SFX_BRIEFCASE_COMPARTMENT_HIDE);
   assert(cleared[placed]==hits&&channelFor(2)==lid);
  }
 }
 for(unsigned step=1;step<=9;step++)for(int i=0;i<9;i++){
  s.screen=MENU;heard(&s,s.now+3,-1);
  s.screen=ACT;s.previous=step&1?CHOICE:DONOR;s.origin=s.now+step;
  s.action=(PlayAction){.kind=i==8?PLAY_ACTION_ADRENALINE_PRELUDE:PLAY_ACTION_ITEM,
    .effect=(GpItem)(i+1),.actor=GP_PLAYER,.stolen_slot=-1};
  heard(&s,s.origin,PA_SFX_CHECK_ITEM_PICKUP);
  int pickup=channelFor(grab[i]);
  assert(pickup>0&&rate[pickup]>=.93f*22050&&rate[pickup]<=22050);
  int use=effectSound((GpItem)(i+1));
  unsigned start=takeDelay(&s),result=impact(&s);
  int speaker=-1;unsigned hits=0;
  for(unsigned t=step;t<start+330;t+=step){
   bool original=i!=8&&cueDue(t,step,result);
   heard(&s,s.origin+t,original?use:-1);
   if(t<start)assert(channelFor(use)<0);
   else if(t-start<step){
    speaker=channelFor(use);assert(speaker>0&&speaker!=pickup);
    hits=cleared[speaker];
   }else if(t<=start+192)assert(speaker>0&&cleared[speaker]==hits);
   if(original&&result>start)assert(channelFor(use)==speaker);
  }
 }
 puts("Table, lid, five intake clips, nine paired materials and animation audio at steps 1..9 OK");
}
static void testRoomSpeakers(void){
 Game s={.screen=MENU,.volume=10};
 heard(&s,1,-1);
 s.screen=ENTRY;play_entrance_flow_begin(&s.entrance,0,2);
 heard(&s,2,-1);
 int amb=channelFor(0);assert(amb>0);
 CueStream *v=&audio.voices[amb-1];
 assert(v->loop&&v->frame==CHUNK);
 v->frame=v->limit;heard(&s,4,-1);assert(v->frame==CHUNK);
 s.entrance.phase=PLAY_ENTRANCE_EXIT;s.entrance.origin=65;
 heard(&s,65,83);assert(channelFor(83)>0&&channelFor(0)==amb);
 heard(&s,168,-1);assert(channelFor(0)==amb);
 heard(&s,170,-1);assert(channelFor(0)<0&&channelFor(83)>0);
 for(int no=0;no<2;no++){
  s.screen=MENU;heard(&s,1,-1);
  s.screen=PAYOUT;s.payout=(PlayPayout){.endless=true,.start_tick=30};
  heard(&s,30,PA_SFX_DOUBLE_OR_NOTHING_BOOTUP);assert(channelFor(56)>0&&channelFor(147)<0);
  heard(&s,338,-1);assert(channelFor(57)<0);
  heard(&s,340,-1);assert(channelFor(57)>0);
  s.payout.confirmed=true;s.payout.no=no;s.payout.confirm_tick=430;
  heard(&s,430,-1);assert(rate[channelFor(141)]==22050*.88f);
  heard(&s,456,-1);assert(channelFor(55)>0&&channelFor(56)>0);
  heard(&s,481,-1);assert(channelFor(56)<0);
 }
 s.screen=PRIZE_OPEN;heard(&s,500,-1);
 s.screen=ENDING;s.origin=1140;
 unsigned marks=0;
 for(unsigned t=0;t<800;t+=7){
  heard(&s,s.origin+t,-1);
  if(cueDue(t,7,CAR_LABELS+120+9*marks)&&marks<6){
   assert(channelFor(84)==DIALOGUE_CH);marks++;
  }
 }
 assert(marks==6);
 int hits=0;
 for(int j=1;j<AUDIO_CHANNELS;j++)hits+=audio.voices[j-1].sample==146;
 assert(hits==6&&rate[MOVE_CH]==22050*.15f);
 heard(&s,3799,-1);assert(channelFor(14)<0);
 heard(&s,3800,-1);assert(channelFor(14)==amb&&!gain[amb]);
 heard(&s,4040,-1);assert(fabsf(gain[amb]-.32f)<.0001f);
 heard(&s,4280,-1);assert(fabsf(gain[amb]-.64f)<.0001f);
 s.exitingCar=true;s.endingExitAt=4300;heard(&s,4480,-1);
 assert(!gain[amb]&&!gain[0]);
 s.screen=MENU;heard(&s,4600,-1);assert(channelFor(14)<0);
 puts("Restroom loop and stop, payout responses, ending layers and fades OK");
}
