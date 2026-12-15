#include <assert.h>
#include <stdio.h>
#include "game.h"
static Game g;
static unsigned seed=0;
static unsigned rounds[2][3],showdown,setups,finished,intros,quiet,lit;
static int cuts[2],restored[2],retained[2];
static int clears,withStock,ordinary,cycles,med,bad,returns,hit,cuff;
static unsigned staged[2],deals,fromCuffs;
static void checkStock(Screen prev){
 bool before=g.screen==INDICATOR||g.screen==SHOWDOWN||g.screen==CONSOLE_SETUP||
             g.screen==CASE_OPEN||g.clearingCuffs;
 if(before||g.screen==GRANT){
  assert(g.view.pending==PLAY_ACTION_LOAD);
  for(int side=0;side<2;side++)for(int j=0;j<GP_ITEM_SLOTS;j++){
   int prior=g.oldStock[side][j],current=g.view.inventory[side][j];
   int expected=g.screen==GRANT&&(side==GP_PLAYER||(g.delivery==PLACING&&g.view.grants_pending==1))?current:prior;
   if(g.screen==INDICATOR&&prev!=INDICATOR&&side==GP_DEALER&&prior!=current)staged[g.mode]++;
   assert(visibleStock(&g,side,j)==expected);
  }
 }
 if(g.screen==CASE_CLOSE||g.screen==COUNTER||g.screen==PREVIEW){
  if(g.screen==CASE_CLOSE&&prev==GRANT)deals++;
  for(int side=0;side<2;side++)for(int j=0;j<GP_ITEM_SLOTS;j++)
   assert(visibleStock(&g,side,j)==g.view.inventory[side][j]);
 }
 if(g.clearingCuffs&&!g.view.load_index){assert(!lowerScene(&g));fromCuffs++;}
}
static void tick(int key,int frames){
 PlayView old=g.view;
 Screen prev=g.screen;bool resolved=g.resolved,forced=g.clearingCuffs;
 update(&g,(Input){.key=key,.x=-1,.y=-1},frames,++seed);
 assert(g.screen!=ERROR_VIEW);
 checkStock(prev);
 if(!g.mode&&!g.view.major_round&&g.screen>=CLEAR_DECK&&g.screen<DEFEAT){
  assert(!deckTime(&g)&&g.screen!=CLEAR_DECK&&g.screen!=CASE_OPEN);
  assert(g.fx!=PA_SFX_MAIN_COMPARTMENT_SHOW_ITEMS&&g.fx!=PA_SFX_MAIN_COMPARTMENT_CLEAR);
 }
 if(g.screen==CASE_OPEN&&!g.deckOpen){
  unsigned t=age(&g),at=caseOpenAt(&g)+48;
  assert(deckTime(&g)==(t<=at?0:t>=at+54?54:t-at));
  assert((g.fx==PA_SFX_MAIN_COMPARTMENT_SHOW_ITEMS)==(t>=at&&t-at<(unsigned)frames));
 }
 if(g.clearingCuffs){
  assert(g.screen==CHECK_CUFF&&g.view.pending==PLAY_ACTION_LOAD&&g.view.phase==GP_NEED_LOAD);
  if(!forced)assert((prev==INDICATOR||prev==LOAD)&&old.cuffed[g.cuffSide]);
 }
 if(forced&&!g.clearingCuffs){
  assert(prev==CHECK_CUFF&&!g.view.cuffed[GP_PLAYER]&&!g.view.cuffed[GP_DEALER]);
  assert(g.screen==CLEAR_DECK||g.screen==SHOWDOWN||g.screen==CASE_OPEN||g.screen==COUNTER||g.screen==PREVIEW);
 }
 if(prev==LOAD&&g.screen!=LOAD)assert((g.screen==INDICATOR)==!g.view.load_index);
 if(g.screen!=prev){
  if(g.screen==INDICATOR){
   assert((prev==SIGN||prev==ACT||prev==PAYOUT)&&!g.view.load_index&&g.view.major_round<3);
   rounds[g.mode][g.view.major_round]++;
  }
  if(g.screen==SHOWDOWN){
   assert((prev==INDICATOR||(prev==CHECK_CUFF&&forced))&&finalIntro(&g));
   assert(!g.view.cuffed[GP_PLAYER]&&!g.view.cuffed[GP_DEALER]);
   showdown++;
  }
  if(g.screen==CONSOLE_SETUP){
   assert(prev==SHOWDOWN&&consoleActive(&g)&&!g.consoleReady&&(g.lessons&READ_SHOWDOWN));
   assert(g.view.phase==GP_NEED_LOAD&&g.view.pending!=PLAY_ACTION_NONE);
   setups++;
  }
  if(prev==CONSOLE_SETUP){
   assert(g.consoleReady&&consoleActive(&g)&&(g.screen==CASE_OPEN||g.screen==CLEAR_DECK));
   finished++;
  }
  if(g.mode)assert(!g.lessons&&!consoleActive(&g));
  if(g.screen==CASE_OPEN){
   assert(g.hasCase);
   if(firstItems(&g)){intros++;assert(caseOpenAt(&g)==276&&caseEnd(&g)==720);}
   if(g.mode)assert(caseEnd(&g)==(prev==CLEAR_DECK?180:192));
  }
  if(g.screen==REVEAL){
   unsigned red=0;
   for(unsigned j=0;j<previewCount(&g);j++)red+=trayRed(&g,j);
   assert(red==g.view.upcoming_load.live);
   if(g.mode){quiet++;assert(trayLength(&g)==138);}
  }
  if(g.screen==GRANT&&prev==CASE_OPEN)assert(g.itemsRead);
 }
 if(gridLight(&g)){assert(!g.mode&&g.screen==GRANT);lit++;}
 if(prev==ACT&&g.screen==ACT&&!resolved&&g.resolved){
  if(g.action.actor==GP_DEALER&&g.action.effect==GP_MEDICINE&&g.action.kind==PLAY_ACTION_ITEM){
   med++;assert(g.badMedicine==(g.event.health_delta<0));bad+=g.badMedicine;
  }
  if(dealerHit(&g)){
   hit++;assert(g.changedFace);
   assert(g.slowActive==!!g.event.killed);
   if(g.event.killed)assert(g.slowAt==g.now&&!g.slowWall);
  }
 }
 if(g.screen==ACT&&itemAction(&g,GP_HANDSAW)){
  assert((age(&g)<cutAt(&g))==!g.resolved);
  if(g.resolved&&!resolved){assert(g.view.sawed&&!segmentAlpha(&g));cuts[g.action.actor]++;}
 }
 if(g.screen==ACT&&g.action.kind==PLAY_ACTION_SHOT){
  if(prev!=ACT)assert(g.sawnShot==old.sawed);
  if(g.sawnShot&&!recovering(&g))assert(!segmentAlpha(&g));
  if(recovering(&g)&&age(&g)-baseEnd(&g)>=156)assert(segmentAlpha(&g)==255);
 }
 if(prev==ACT&&g.screen!=ACT&&g.action.kind==PLAY_ACTION_SHOT&&g.screen<DEFEAT){
  int side=g.action.actor;
  if(g.sawnShot){assert(!g.view.sawed&&segmentAlpha(&g)==255);restored[side]++;}
  assert(g.loose[side].track);retained[side]++;
 }
 if(g.screen==CHECK_CUFF&&prev!=CHECK_CUFF&&g.cuffSide==GP_DEALER)cuff++;
 if(g.screen==INDICATOR&&prev!=INDICATOR&&g.returning){returns++;assert(!g.away);}
 if(prev==ACT||prev==PAYOUT){
  bool changed=g.view.major_round!=old.major_round || g.view.double_cycles!=old.double_cycles;
  if(g.screen==INDICATOR){
   assert(changed && g.view.phase==GP_NEED_LOAD);
   if(prev==PAYOUT){
    for(int side=0;side<2;side++)for(int j=0;j<GP_ITEM_SLOTS;j++)
     assert(!visibleStock(&g,side,j));
    cycles++;
   }else assert(!memcmp(old.inventory,g.oldStock,sizeof g.oldStock));
  }
  if(g.screen==LOAD){assert(!changed);ordinary++;}
  if(changed && g.view.phase==GP_NEED_LOAD)assert(g.screen==INDICATOR);
 }
}
static void openGame(int endless){
 setup(&g,seed+1);
 tick(ACCEPT,1);tick(0,61);
 if(endless){
  tick(LEFT,1);tick(ACCEPT,1);assert(g.pillStage==1);
  tick(0,129);tick(LEFT,1);tick(ACCEPT,1);tick(0,124);tick(0,35);
 }
 assert(g.screen==ENTRY && g.mode==endless);
 tick(ACCEPT,1);tick(0,35);tick(0,302);
 assert(g.entrance.phase==PLAY_ENTRANCE_CORRIDOR);
 tick(ACCEPT,1);tick(0,35);tick(0,560);
 assert(g.screen==SIGN);
 tick(0,542);tick(ACCEPT,1);tick(0,175);tick(ACCEPT,1);
 tick(START,10);tick(0,140);tick(0,145);
 assert(g.waiver.signed_once && g.waiver.name[0]=='a');
}
int main(void){
 int win=0,loss=0,more=0,cash=0,grant=0,items=0,shots=0,donors=0;
 for(int i=0;i<160;i++){
  openGame(i%2);
  int loops=0;
  for(;loops<6000;loops++){
   PlayView v=play_session_view(g.session);
   if(g.screen==CLEAR_DECK){
    assert(age(&g)==0);clears++;
    tick(PAUSE,4);tick(ACCEPT,35);assert(!age(&g));
    tick(ACCEPT,47);assert(g.fx<0);
    tick(ACCEPT,1);assert(g.fx==PA_SFX_MAIN_COMPARTMENT_CLEAR);
    tick(ACCEPT,47);assert(clearFrame(&g)==47&&g.fx<0);
    int held=0;
    for(int a=0;a<2;a++)for(int j=0;j<8;j++){
     assert(visibleStock(&g,a,j)==g.oldStock[a][j]);
     held+=visibleStock(&g,a,j)!=0;
    }
    assert(held&&g.pendingClear&&deckTime(&g)==SHOW_TICKS);withStock++;
    tick(ACCEPT,1);
    for(int a=0;a<2;a++)for(int j=0;j<8;j++)assert(!visibleStock(&g,a,j));
    tick(ACCEPT,47);assert(g.screen==CLEAR_DECK && clearFrame(&g)==71 && g.view.pending==PLAY_ACTION_LOAD);
    tick(ACCEPT,1);assert(g.screen==CASE_OPEN&&!g.pendingClear&&caseOpenAt(&g)==36);
    for(int a=0;a<2;a++)for(int j=0;j<8;j++)assert(!visibleStock(&g,a,j));
   }else if(g.screen==CHOICE){
    if(age(&g)<PAN_TICKS)tick(0,PAN_TICKS);
    int slot=-1;
    for(int s=0;s<8;s++)if(play_session_can_player_item(g.session,s)){slot=s;break;}
    g.focus=slot+1;tick(ACCEPT,8);if(slot>=0)items++;
   }else if(g.screen==AIM){tick(ACCEPT,5);shots++;}
   else if(g.screen==DONOR){assert(v.donor_mask);assert(!visibleStock(&g,0,g.action.slot));tick(0,42);tick(ACCEPT,5);donors++;}
   else if(g.screen==GRANT){tick(ACCEPT,5);tick(0,27);tick(ACCEPT,5);tick(0,27);grant++;}
   else if(g.screen==DEFEAT){
    assert(v.phase==GP_LOST&&!v.health[GP_PLAYER]&&!age(&g)&&!lossVisibility(&g));
    unsigned known=g.lessons;tick(0,LOSS_BLACK);
    if(!(i%2)){
     if(v.major_round==2){
      assert(g.screen==HEAVEN);
      tick(ACCEPT,HEAVEN_DOOR);tick(ACCEPT,HEAVEN_CHOICE);tick(0,HEAVEN_DONE);
     }else{
      assert(g.screen==RESCUE);tick(0,RESCUE_READY);
     }
     assert(g.view.major_round==v.major_round&&!g.view.load_index);
     assert(!memcmp(&g.view.stats,&v.stats,sizeof v.stats));
    }
    assert(g.lessons==known&&!g.consoleReady);
    assert(g.screen==ENTRY&&!g.waiver.length&&!g.mode);
    assert(pillsAvailable(&g)==(i%2)&&!!g.name[0]==!(i%2));loss++;break;
   }else if(g.screen==PAYOUT){
    if(!g.mode){
     unsigned start=g.origin;
     while(g.screen==PAYOUT){assert(g.now-start<42);tick(0,1);}
     assert(g.now-start==42);
    }else tick(0,420);
    if(g.mode && !v.double_cycles && more<2){tick(ACCEPT,1);tick(0,89);assert(g.screen==PAYOUT);tick(0,1);assert(g.screen==INDICATOR&&!g.pendingClear);more++;continue;}
    if(g.mode){tick(RIGHT,1);tick(ACCEPT,1);tick(0,90);cash++;}
    assert(g.screen==PRIZE&&g.fx==PA_SFX_BRIEFCASE_MACHINE_FULL_1_71S_MACHINE_MOVE_START);
    while(g.slowActive)tick(0,1);
    tick(ACCEPT,PRIZE_READY-1-age(&g));assert(!g.latchMask&&!lowerScene(&g));
    tick(RIGHT,1);assert(lowerScene(&g)&&g.focus==1);
    tick(ACCEPT,1);assert(g.latchMask==2&&g.focus==0&&g.fx==PA_SFX_BRIEFCASE_LATCH2);
    tick(ACCEPT,1);assert(g.latchMask==3&&g.fx==PA_SFX_BRIEFCASE_LATCH1);
    tick(ACCEPT,17);assert(g.screen==PRIZE&&!lidReady(&g));
    tick(ACCEPT,1);assert(g.screen==PRIZE_OPEN&&g.fx==PA_SFX_OPEN_BRIEFCASE);
    tick(ACCEPT,T_PRIZE-1);assert(g.screen==PRIZE_OPEN);
    tick(0,1);assert(g.screen==ENDING);
    assert(!endingVisibility(&g));tick(0,72);assert(!endingVisibility(&g));
    tick(0,180);assert(endingVisibility(&g)==128);
    tick(0,180);assert(endingVisibility(&g)==255);tick(0,640);
    tick(ACCEPT,1);assert(g.screen==ENDING);tick(ACCEPT,89);assert(endingVisibility(&g)==128);
    tick(0,90);assert(!endingVisibility(&g));tick(0,59);assert(g.screen==ENDING);
    tick(0,1);assert(g.screen==MENU);win++;break;
   }else tick(0,31);
  }
  assert(loops<6000);
  play_session_destroy(g.session);
 }
 for(int i=0;i<2;i++){
  printf("side %d cuts %d restored %d retained %d\n",i,cuts[i],restored[i],retained[i]);
  assert(cuts[i]&&restored[i]&&retained[i]);
 }
 printf("wins %d loss %d double %d cash %d grants %d items %d shots %d donors %d\n",win,loss,more,cash,grant,items,shots,donors);
 printf("clears %d with stock %d ordinary reloads %d continuations %d\n",clears,withStock,ordinary,cycles);
 printf("dealer medicine %d adverse %d hits %d returns during indicator %d cuff events %d\n",med,bad,hit,returns,cuff);
 for(int i=0;i<2;i++)for(int j=0;j<3;j++)assert(rounds[i][j]);
 printf("delayed dealer slots %u story %u endless, deals %u, intro cuff ticks %u\n",staged[0],staged[1],deals,fromCuffs);
 assert(staged[0]&&staged[1]&&deals&&fromCuffs);
 assert(setups==showdown&&finished==setups);
 assert(showdown==rounds[0][2]&&intros&&quiet&&lit);
 printf("rounds %u/%u/%u and %u/%u/%u. Showdowns %u, setups %u, completed %u, introductions %u, fast trays %u, lit ticks %u\n",
  rounds[0][0],rounds[0][1],rounds[0][2],rounds[1][0],rounds[1][1],rounds[1][2],showdown,setups,finished,intros,quiet,lit);
 assert(med&&bad&&hit&&returns&&cuff);
 assert(clears&&withStock&&ordinary&&cycles==more);
 assert(win&&loss&&more&&cash&&grant&&items&&shots&&donors);
 return 0;
}
