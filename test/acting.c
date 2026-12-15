#include "game.h"
#include "showcase.h"
#include <assert.h>
#define EXPECT(x) assert(actingAt(&g).actor.take.first==(x).first)
static void testCounter(void){
 Game g={.screen=COUNTER,.counterFx=-1};
 g.view.health[0]=g.view.health[1]=4;
 g.now=29;assert(!counterState(&g).on);
 g.now+=2;counterTick(&g,2);assert(counterState(&g).on&&g.counterFx==PA_SFX_HEALTH_COUNTER_BOOTUP);
 g.now=80;assert(counterState(&g).charge[0]==0);
 g.now=81;counterTick(&g,1);assert(g.counterFx==PA_SFX_HEALTH_COUNTER_BEEP2);
 assert(counterState(&g).charge[1]==4);
 g.view.major_round=2;assert(counterState(&g).skulls);
 g.mode=1;assert(!counterState(&g).skulls);
 g.screen=ACT;g.resolved=true;
 g.action=(PlayAction){.kind=PLAY_ACTION_SHOT,.actor=GP_PLAYER,.target=GP_DEALER};
 g.event.shell=GP_LIVE;g.priorHealth[1]=2;g.view.health[1]=1;
 g.now=impact(&g)+179;assert(counterState(&g).charge[1]==2);
 ++g.now;counterTick(&g,1);assert(counterState(&g).charge[1]==1&&g.counterFx==PA_SFX_HEALTH_COUNTER_REDUCE_HEALTH);
 g.now+=18;assert(!counterState(&g).charge[1]);
 g.now+=18;assert(counterState(&g).charge[1]==1);
 g.mode=0;g.view.wire_cut[1]=g.event.wire_cut_now[1]=true;
 g.now=counterAt(&g);assert(counterState(&g).error[1]&&!counterState(&g).broken[0]);
 g.now+=3;assert(!counterState(&g).error[1]&&counterState(&g).broken[1]);
 g.now+=3;assert(counterState(&g).error[1]);
 g.now+=13;assert(!counterState(&g).error[1]);
}
static void testRounds(void){
 Game g={.screen=INDICATOR,.readLines=1};
 g.view.major_round=2;g.now=47;assert(!counterState(&g).roundNumber);
 g.now=48;assert(counterState(&g).roundNumber==3&&!counterState(&g).lamp);
 g.now=95;assert(!counterState(&g).lamp);
 g.now=114;assert(counterState(&g).lamp==18&&!counterState(&g).on);
 g.now=132;assert(!counterState(&g).lamp);
 g.now=216;assert(!counterState(&g).roundNumber);
 g.screen=REVEAL;g.now=120;
 assert(speechAt(&g).low&&speechAt(&g).shown&&trayLength(&g)==210);
 g.drillRead=true;assert(!speechAt(&g).shown&&trayLength(&g)==138);
 g.view.major_round=0;g.view.upcoming_load=(GpLoadConfig){.live=3,.blank=5,.shuffle_display=true};
 unsigned mixed=0;
 for(g.seed=0;g.seed<100;g.seed++){
  arrangeTray(&g);unsigned red=0;uint8_t order[8];
  memcpy(order,g.tray,8);
  for(unsigned i=0;i<8;i++){red+=trayRed(&g,i);if(i>=3)mixed+=trayRed(&g,i);}
  assert(red==3);arrangeTray(&g);assert(!memcmp(order,g.tray,8));
 }
 assert(mixed>0);
 g.screen=LOADING;
 assert(countAt(&g,0)==294&&countAt(&g,1)==313&&returnHomeAt(&g)==521);
 g.now=114;assert(speechAt(&g).shown==1);
 g.now=294;assert(!speechAt(&g).shown);
 g.screen=CASE_OPEN;assert(caseEnd(&g)==720);
 g.now=48;assert(speechAt(&g).shown==1);
 g.now=419;assert(!speechAt(&g).shown);
 g.now=420;assert(speechAt(&g).shown==1);
 g.now=570;assert(speechAt(&g).shown==1);
 g.itemsRead=true;assert(caseEnd(&g)==192);
 g.mode=1;assert(countAt(&g,0)==66&&countAt(&g,1)==76&&returnHomeAt(&g)==206);
 g.screen=REVEAL;assert(!speechAt(&g).shown&&trayLength(&g)==138);
 g.screen=LOADING;g.now=5;assert(trayOnScreen(&g));g.now++;assert(!trayOnScreen(&g));
 g.mode=0;g.screen=GRANT;g.gridShown=g.gridFlashing=true;g.gridStart=20;
 for(g.now=20;g.now<=44;g.now+=6)assert(gridLight(&g)==((g.now-20)%12?255u:0u));
}
static void testPresentation(void){
 testRounds();
 testCounter();
 Game g={0};
 float pos[2][9][8][12];
 FILE *f=fopen("romfs/items.bin","rb");assert(f&&fread(pos,sizeof pos,1,f)==1);fclose(f);
 for(int side=0;side<2;side++)for(int i=0;i<9;i++)for(int j=0;j<8;j++){
  g.screen=ACT;g.now=18;
  g.action=(PlayAction){.actor=GP_DEALER,.kind=PLAY_ACTION_ITEM,.item=i+1,.effect=i+1,.slot=j,
                        .stolen_slot=side==GP_DEALER?-1:j};
  const float *p=pos[side][i][j]+9;
  bool right=side==GP_DEALER?j<4:j%4<2;
  Cue h=headAt(&g,actingAt(&g),p);
  assert(h.t==18&&h.take.first==(right?actor_lookRight:actor_lookLeft).first);
  // Position, not the slot number, controls the gaze.
  h=headAt(&g,actingAt(&g),pos[side][i][j^(side==GP_DEALER?4:2)]+9);
  assert(h.take.first==(right?actor_lookLeft:actor_lookRight).first);
  g.now=dealerPickup(&g);assert(!lookingForItem(&g));
 }
 g.screen=LOADING;g.view.major_round=1;g.readLines=3;g.view.upcoming_load=(GpLoadConfig){.live=4,.blank=4};
 for(g.now=0;g.now<68;g.now++){
  Cue h=headAt(&g,actingAt(&g),NULL);
  assert(h.take.first==actor_reach.first&&h.t==48+g.now);
  assert(bobAt(g.now)==bobAt(g.now+120));
 }
 assert(headAt(&g,actingAt(&g),NULL).take.first!=actor_reach.first);
 for(int side=0;side<2;side++){
  g=(Game){.screen=ACT,.previous=side?THINK:CHOICE};
  g.action=(PlayAction){.kind=PLAY_ACTION_ITEM,.actor=side,.item=GP_HANDSAW,.effect=GP_HANDSAW,.stolen_slot=-1};
  g.now=cutAt(&g)-1;assert(segmentAlpha(&g)==255);
  ++g.now;assert(segmentAlpha(&g)==0);
  g.view.sawed=true;g.screen=CHOICE;assert(!segmentAlpha(&g));
  g.action=(PlayAction){.kind=PLAY_ACTION_SHOT,.actor=side,.target=1-side};
  activate(&g);assert(g.sawnShot&&!segmentAlpha(&g));
  g.now+=impact(&g);g.resolved=true;g.event.shell=GP_BLANK;g.view.sawed=false;
  updateLoose(&g);assert(!g.emitted&&!segmentAlpha(&g));
  g.now=g.origin+baseEnd(&g);updateLoose(&g);
  assert(g.emitted&&g.loose[side].track&&recovering(&g)&&!segmentAlpha(&g));
  g.now+=36;assert(!segmentAlpha(&g));
  g.now+=60;assert(segmentAlpha(&g)==128);
  g.now+=60;assert(segmentAlpha(&g)==255);
  unsigned born=g.loose[side].at;
  jump(&g,LOAD);g.now+=500;updateLoose(&g);
  assert(g.loose[side].at==born&&propAlpha(&g,g.loose+side)==255);
  jump(&g,CLEAR_DECK);updateLoose(&g);g.now+=30;assert(propAlpha(&g,g.loose+side)==128);
  g.now+=30;updateLoose(&g);assert(!g.loose[side].track);
 }
}
static void testFirstArrival(void){
 Game g={.screen=ENTRY,.now=246};
 g.entrance.phase=PLAY_ENTRANCE_ENTER;
 assert(actingAt(&g).hidden);
 ++g.now;
 assert(!actingAt(&g).hidden&&ARRIVAL_FIRST==247&&ARRIVAL_LEAD==83);
 assert(arrivalKeys[0].hand==1&&arrivalKeys[29].hand==1&&arrivalKeys[30].hand==3);
 float x=arrivalKeys[0].m[0][3];
 assert(x>5.273f&&x<5.275f);
 for(unsigned i=1;i<=ARRIVAL_LEAD;i++)assert(arrivalKeys[i].m[0][3]<=arrivalKeys[i-1].m[0][3]);
 x=arrivalKeys[ARRIVAL_LEAD].m[0][3];
 assert(x>1.19f&&x<1.2f);
 g.now=330;jump(&g,SIGN);
 EXPECT(actor_arrive);
 assert(actingAt(&g).actor.t==returnPose(false,ARRIVAL_LEAD).t);
 g.now+=37;assert(actingAt(&g).actor.t==150);
 g.now+=2*actor_arrive.n-150;EXPECT(actor_idle);
}
int main(void){
 testFirstArrival();
 testPresentation();
 Game g;setup(&g,127);update(&g,(Input){0,-1,-1},1,1);
 g.now=0;
 FILE *timeline=fopen("build/showcase.tsv","w");assert(timeline);
 for(int k=0;k<58;k++){
  unsigned n=segment(&g,k,0);
  fprintf(timeline,"%d\t%u\t%u\n",k,g.now,n);
  assert(n);
  for(unsigned j=0;j<n;j++,g.now++){
   rehearsal(&g,(Input){0,-1,-1},0);
   assert(age(&g)==(k==57?impact(&g)+BATCH_WIN+j:k==31&&j>=293?j-293:j));
   Acting a=actingAt(&g);
   if(!a.hidden)assert(a.actor.take.n);
   Lens lens=gameplayLens(&g);(void)lens;
  }
 }
 fclose(timeline);
 printf("test reel: %u ticks\n",g.now);
 g.event=(PlayEvent){0};g.resolved=false;g.origin=0;g.screen=ACT;g.previous=THINK;
 for(int i=1;i<10;i++)for(int slot=0;slot<16;slot++){
  g.action=(PlayAction){.kind=PLAY_ACTION_ITEM,.effect=i,.actor=GP_DEALER,.slot=slot%8,.stolen_slot=slot<8?-1:slot-8};
  g.now=dealerPickup(&g)-1;EXPECT(pickupTakes[i-1][slot]);
  g.now++;EXPECT(dealerTakes[i]);assert(actingAt(&g).actor.t==0);
  g.action.actor=GP_PLAYER;g.previous=CHOICE;g.now=takeDelay(&g);
  if(i==GP_HANDCUFFS){EXPECT(actor_bindHands);}
  else assert(actingAt(&g).prop.take.first==userTakes[i].first);
  g.previous=THINK;
 }
 g.action=(PlayAction){.kind=PLAY_ACTION_ITEM,.effect=GP_MEDICINE,.actor=GP_DEALER,.stolen_slot=-1};
 g.now=reactionAt(&g);EXPECT(dealerTakes[GP_MEDICINE]);
 g.badMedicine=true;EXPECT(actor_ill);assert(impact(&g)<actionEnd(&g));
 g.badMedicine=false;
 g.screen=LOADING;g.view.major_round=1;g.readLines=3;g.view.upcoming_load=(GpLoadConfig){.live=4,.blank=4};
 g.now=0;EXPECT(actor_reach);g.now=27;EXPECT(actor_lift);
 for(int i=0;i<8;i++){g.now=countAt(&g,i);EXPECT(actor_insert);assert(actingAt(&g).actor.t==0);}
 g.now=returnHomeAt(&g)-48;EXPECT(actor_ready);
 g.screen=ACT;g.action=(PlayAction){.kind=PLAY_ACTION_SHOT,.actor=GP_DEALER};
 g.resolved=true;g.event.shell=GP_BLANK;
 for(int i=0;i<2;i++){
  g.action.target=i;g.now=impact(&g);EXPECT(i?actor_faceSelf:actor_facePlayer);
  g.now+=24;EXPECT(i?actor_recoverSelf:actor_recoverPlayer);
 }
 g.action.target=GP_DEALER;g.event.shell=GP_LIVE;g.changedFace=true;
 g.now=impact(&g);EXPECT(actor_fly);assert(!actingAt(&g).hidden);
 g.now+=12;assert(actingAt(&g).hidden);assert(returnLightTick(actingAt(&g))>120);g.now+=233;assert(actingAt(&g).hidden);
 g.now++;EXPECT(actor_arrive);assert(actingAt(&g).alternate&&!actingAt(&g).hidden);
 assert(returnLightTick(actingAt(&g))==0);
 g.view.cuffed[GP_DEALER]=true;EXPECT(actor_arriveCuffed);
 for(unsigned t=0;t<=120;t++,g.now++)assert(returnLightTick(actingAt(&g))==t);
 g.event.killed=true;assert(actingAt(&g).hidden);
 g.away=true;jump(&g,CLEAR_DECK);assert(actingAt(&g).hidden);
 g.view.cuffed[GP_DEALER]=false;jump(&g,INDICATOR);EXPECT(actor_arrive);
 assert(g.returning&&!g.away);
 for(unsigned t=0;t<=120;t++,g.now++)assert(returnLightTick(actingAt(&g))==t);
 jump(&g,CHECK_CUFF);g.cuffSide=GP_DEALER;
 EXPECT(actor_bound);g.now+=18;EXPECT(actor_release);
 g.view.cuffed[GP_DEALER]=true;EXPECT(actor_check);
 g.cuffSide=GP_PLAYER;g.now+=18;
 assert(actingAt(&g).prop.take.first==actor_playerRelease.first);
 g.view.cuffed[GP_PLAYER]=true;g.now++;
 assert(actingAt(&g).prop.take.first==actor_playerCheck.first&&actingAt(&g).prop.t==1);
 play_session_destroy(g.session);
 puts("dealer and player cues OK");
 return 0;
}
