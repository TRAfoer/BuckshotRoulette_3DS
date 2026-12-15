#include "game.h"
#include "build/route.h"
#include <assert.h>
typedef uint32_t u32;
#include "build/banks.h"
typedef struct {Camera cam; unsigned first,count;} Pose;
static Pose *rail;
static int activeBank;
#include "view.h"
static FILE *out;
static void save(Lens l){
 Basis m=axes(l.cam);
 assert(fwrite(&l,sizeof l,1,out)==1 && fwrite(&m,sizeof m,1,out)==1);
}
static void check(Lens a,Lens b){assert(!memcmp(&a,&b,sizeof a));}
#define EXPORT(a) for(unsigned i=0;i<sizeof(a)/sizeof(Lens);i++)save(a[i])
static void checkDonorMove(void){
 Game g={.screen=DONOR,.previous=ACT,.origin=912,.now=912};
 Lens lens,path[PAN_TICKS+1];
 for(unsigned i=0;i<=DONOR_READY;i++){
  g.now=g.origin+i;
  int idx=viewFor(&g,true,&lens);
  assert(idx==(i>=PAN_TICKS?CAM_DONOR:CAM_PAD));
  assert(donorReady(&g)==(i==DONOR_READY));
  if(i<=PAN_TICKS)path[i]=lens;
  if(i&&i<=PAN_TICKS)assert(lens.cam.eye.x>path[i-1].cam.eye.x);
  if(i>=PAN_TICKS)check(lens,sockets[S_DONOR]);
  lens.cam.eye.x=sockets[S_PAD].cam.eye.x;check(lens,sockets[S_PAD]);
 }
 check(path[0],sockets[S_PAD]);
 jump(&g,CHOICE);
 for(unsigned i=0;i<=PAN_TICKS;i++){
  g.now=g.origin+i;
  viewFor(&g,true,&lens);check(lens,path[PAN_TICKS-i]);
  assert(choiceReady(&g)==(i==PAN_TICKS));
 }
 g.screen=DONOR;
 g.action=(PlayAction){.kind=PLAY_ACTION_ITEM,.actor=GP_PLAYER,.stolen_slot=2,.effect=GP_PHONE};
 jump(&g,ACT);
 float last=sockets[S_DONOR].cam.eye.x;
 for(unsigned i=0;i<=takeDelay(&g)+5;i++){
  g.now=g.origin+i;
  viewFor(&g,true,&lens);
  if(i<=LIFT_TICKS)check(lens,sockets[S_DONOR]);
  if(i>LIFT_TICKS&&i<=takeDelay(&g))assert(lens.cam.eye.x<last);
  if(i>=takeDelay(&g))check(lens,sockets[S_PAD]);
  last=lens.cam.eye.x;
 }
 g.previous=ACT;g.action.actor=GP_DEALER;g.now=g.origin+LIFT_TICKS;
 viewFor(&g,true,&lens);check(lens,sockets[S_PAD]);
}
int main(void){
 checkDonorMove();
 out=fopen("build/camera.bin","wb");assert(out);
 EXPORT(sockets);
 EXPORT(rig_waiver);EXPORT(rig_prize);EXPORT(rig_drive);EXPORT(rig_drink);EXPORT(rig_smoke);
 EXPORT(rig_inspect);EXPORT(rig_cut);EXPORT(rig_pills);EXPORT(rig_invert);EXPORT(rig_phone);EXPORT(rig_borrow);
 for(unsigned i=0;i<=PAN_TICKS;i++)save(pan(S_HEALTH,S_TRAY,i));
 Game g;setup(&g,0);update(&g,(Input){0,-1,-1},0,0);
 FILE *src=fopen("intermediate/route.bin","rb");assert(src);
 static Pose data[POSES];
 assert(fread(data,sizeof(Pose),POSES,src)==POSES);fclose(src);
 g.screen=ENTRY;
 for(int j=0;j<4;j++){
  int stages[]={PLAY_ENTRANCE_BATHROOM,PLAY_ENTRANCE_EXIT,PLAY_ENTRANCE_CORRIDOR,PLAY_ENTRANCE_ENTER};
  int base[]={CAM_BATH,CAM_EXIT,CAM_CORRIDOR,CAM_ENTER};
  int length[]={LEN_BATH-1,LEN_EXIT,1,LEN_ENTER};
  g.entrance.phase=stages[j];activeBank=j<2?BANK_BATH:BANK_APPROACH;
  rail=data+bankSpec[activeBank].first;
  for(int i=0;i<length[j];i++){
   g.now=i;Lens l;
   assert(viewFor(&g,false,&l)==base[j]+i);
   save(l);
  }
 }
 g.pillStage=1;g.pillTime=0;activeBank=BANK_BATH;rail=data;
 for(int i=0;i<LEN_PILLS;i++){
  g.now=i;Lens l;assert(viewFor(&g,false,&l)==CAM_PILLS+i);save(l);
 }
 g.pillStage=0;
 activeBank=BANK_TABLE;rail=data+CAM_TABLE;
 g.screen=SIGN;g.waiver.phase=PLAY_WAIVER_INTRO;g.now=175;assert(WAIVER_MOVE==175);
 check(gameplayLens(&g),sockets[S_ENEMY]);g.now+=36;check(gameplayLens(&g),sockets[S_HOME]);
 g.screen=PREVIEW;g.startLens=sockets[S_HEALTH];g.now=29;
 update(&g,(Input){0,-1,-1},2,1);
 assert(g.screen==REVEAL);
 check(gameplayLens(&g),pan(S_HEALTH,S_TRAY,31));
 g.screen=ACT;g.action.kind=PLAY_ACTION_ITEM;g.action.actor=GP_PLAYER;g.action.effect=GP_CIGARETTES;
 g.now=g.origin+174;check(gameplayLens(&g),rig_smoke[174]);
 g.now+=48;check(gameplayLens(&g),sockets[S_HEALTH]);
 g.now=g.origin+300;check(gameplayLens(&g),sockets[S_HOME]);
 for(int i=CLEAR_DECK;i<=DEFEAT;i++){
  g.screen=(Screen)i;Lens l;int index=viewFor(&g,true,&l);
  assert(index==(i==DONOR?CAM_DONOR:CAM_PAD));
  check(l,sockets[i==DONOR?S_DONOR:S_PAD]);
 }
 g.screen=ACT;g.action.kind=PLAY_ACTION_SHOT;g.now=g.origin+45;
 check(gameplayLens(&g),sockets[S_HOME]);g.now+=36;check(gameplayLens(&g),sockets[S_ENEMY]);
 g.screen=CHOICE;g.startLens=sockets[S_HOME];g.now=g.origin+PAN_TICKS;
 for(unsigned i=0;i<60;i++){
  g.now=g.origin+PAN_TICKS+2*i;
  Lens l,desk;viewFor(&g,false,&l);viewFor(&g,true,&desk);
  check(l,sockets[S_ENEMY]);check(desk,sockets[S_PAD]);save(l);
 }
 jump(&g,RAISE);
 for(int i=0;i<=PAN_TICKS;i+=2){g.now=g.origin+i;save(gameplayLens(&g));}
 g.screen=CHOICE;g.now=g.origin+PAN_TICKS;g.startLens=sockets[S_ENEMY];
 g.action.kind=PLAY_ACTION_ITEM;g.action.effect=GP_BEER;g.action.actor=GP_PLAYER;
 jump(&g,ACT);assert(takeDelay(&g)==LIFT_TICKS);
 check(gameplayLens(&g),sockets[S_ENEMY]);g.now+=PAN_TICKS;check(gameplayLens(&g),rig_drink[PAN_TICKS-LIFT_TICKS]);
 g.screen=SIGN;g.waiver.phase=PLAY_WAIVER_RETURN;g.waiver.origin=g.now;
 for(unsigned t=0;t<=104;t++){g.now=g.waiver.origin+t;assert(!lowerScene(&g));}
 for(int i=0;i<=ERROR_VIEW;i++){g.screen=(Screen)i;g.paused=true;assert(!lowerScene(&g));g.paused=false;}
 g.screen=ENTRY;assert(!lowerScene(&g));g.screen=DEFEAT;assert(!lowerScene(&g));
 g.screen=PAYOUT;assert(!lowerScene(&g));g.mode=0;g.now=g.origin+114;check(gameplayLens(&g),sockets[S_ENEMY]);
 jump(&g,PRIZE);g.now+=PRIZE_READY;check(gameplayLens(&g),sockets[S_CASH]);
 jump(&g,PRIZE_OPEN);check(gameplayLens(&g),rig_prize[0]);
 g.screen=ENDING;g.now=g.origin+T_DRIVE;check(gameplayLens(&g),rig_drive[0]);
 play_session_destroy(g.session);fclose(out);puts("camera transitions, both screen selectors OK");
}
