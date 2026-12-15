#include <assert.h>
#include "game.h"
#include "bridge/director.h"
#include "lighting.h"
#include "loss_setup.h"
static void step(Game *g,unsigned n,int key,int x,int y){
 update(g,(Input){key,x,y},n,997);
 assert(g->screen!=ERROR_VIEW);
}
static void waitTicks(Game *g,unsigned until,unsigned dt){
 while(age(g)<until){
  unsigned left=until-age(g);
  step(g,left>dt?dt:left,0,-1,-1);
 }
}
static void run(Game *g,unsigned seed,int mode,int round,int kind,unsigned dt,int exit){
 assert(seekImpact(g,seed,mode,round,kind));
 assert(!play_session_retry_classic(g->session,43));
 strcpy(g->name,"WILLIW");
 PlayTicket ticket=g->action.ticket;
 g->origin=~0u-impact(g)-10;g->now=g->origin+impact(g)-2;
 step(g,1,0,-1,-1);
 assert(g->screen==ACT&&g->view.health[GP_PLAYER]&&lowerScene(g));
 step(g,dt,0,-1,-1);
 assert(g->screen==DEFEAT&&!age(g)&&!lossVisibility(g)&&!lowerScene(g));
 assert(g->view.phase==GP_LOST&&!g->view.health[GP_PLAYER]&&!g->view.pending);
 assert(g->fx==(kind==MEDICINE_END?PA_SFX_PLAYER_DEATH_MEDICINE:PA_SFX_TEMP_GUNSHOT_LIVE));
 assert(g->counterFx==-1&&!g->slowActive&&!onImpact(g)&&!playerRevival(g));
 assert(!play_session_finish_shown(g->session,ticket));
 PlayView lost=g->view;
 waitTicks(g,LOSS_BLACK-1,dt);assert(!lossVisibility(g)&&g->fx<0);
 step(g,1,0,-1,-1);
 if(mode){
  assert(g->screen==ENTRY&&g->greeting==FIRST_VISIT&&!g->mode&&pillsAvailable(g)&&!g->name[0]);
  assert(!g->view.major_round&&!g->view.score&&!g->view.stats.live_shots_fired);
 }else if(round<2){
  assert(g->screen==RESCUE&&!lossVisibility(g));
  waitTicks(g,RESCUE_OPEN-1,dt);assert(!lossVisibility(g)&&!onImpact(g));
  step(g,1,ACCEPT,-1,-1);assert(onImpact(g)&&sceneExposure(g)>3.6f&&lossVisibility(g)==255);
  waitTicks(g,RESCUE_SPEAK-1,dt);assert(!speechAt(g).shown&&!lowerScene(g));
  step(g,1,0,-1,-1);assert(speechAt(g).shown==1&&!strcmp(speechAt(g).text,UI_YOURE_LUCKY));
  step(g,1,PAUSE,-1,-1);step(g,9,0,-1,-1);
  assert(g->paused&&age(g)==RESCUE_SPEAK);
  step(g,1,ACCEPT,-1,-1);assert(!g->paused);
  waitTicks(g,RESCUE_NAME,dt);
  char expected[256];
  snprintf(expected,sizeof expected,UI_GET_UP "\n" UI_THE_NIGHT,g->name);
  assert(!strcmp(speechAt(g).text,expected));
  waitTicks(g,RESCUE_FADE,dt);assert(!speechAt(g).shown);
  waitTicks(g,RESCUE_FADE+60,dt);assert(lossVisibility(g)==128);
  waitTicks(g,RESCUE_STAND,dt);assert(!lossVisibility(g));
  waitTicks(g,RESCUE_READY-1,dt);assert(lossVisibility(g)==255&&!lowerScene(g));
  step(g,1,0,-1,-1);assert(g->fx==PA_SFX_SHOW_CURSOR&&g->greeting==WELCOME_BACK);
 }else{
  assert(g->screen==HEAVEN&&!g->heavenPhase&&!lowerScene(g)&&!g->focus);
  step(g,HEAVEN_DOOR-1,ACCEPT,160,120);assert(!g->heavenPhase);
  step(g,dt,0,-1,-1);assert(g->fx==PA_SFX_SHOW_CURSOR&&lowerScene(g));
  step(g,1,0,0,0);assert(!g->heavenPhase);
  step(g,1,dt%2?ACCEPT:0,dt%2?-1:160,120);assert(g->heavenPhase==1&&!lowerScene(g));
  step(g,HEAVEN_CHOICE-1,ACCEPT,160,159);assert(g->heavenPhase==1&&!g->focus&&!lowerScene(g));
  step(g,dt,0,-1,-1);assert(g->fx==PA_SFX_SHOW_CURSOR&&lowerScene(g));
  step(g,1,DOWN,-1,-1);assert(g->focus==1);
  step(g,1,UP,-1,-1);assert(!g->focus);
  if(dt%2){if(exit)step(g,1,DOWN,-1,-1);step(g,1,ACCEPT,-1,-1);}
  else step(g,1,0,160,exit?159:141);
  assert(g->heavenPhase==2&&g->fx==PA_SFX_BUTTON_DEATH_NEW&&!lowerScene(g));
  waitTicks(g,HEAVEN_DONE-1,dt);assert(!g->quit&&g->screen==HEAVEN);
  step(g,1,0,-1,-1);
  if(exit){assert(g->quit);return;}
  assert(g->greeting==FINAL_RETURN);
 }
 if(!mode){
  assert(g->view.major_round==round&&!g->view.load_index&&!strcmp(g->name,"WILLIW")&&!pillsAvailable(g));
  assert(!memcmp(&g->view.stats,&lost.stats,sizeof lost.stats));
 }
 assert(g->view.epoch!=lost.epoch&&g->screen==ENTRY&&g->entrance.phase==PLAY_ENTRANCE_BATHROOM);
 assert(!play_session_finish_shown(g->session,ticket)&&!play_session_retry_classic(g->session,55));
 for(int i=0;i<2;i++){
  assert(!g->view.wire_cut[i]&&!g->view.cuffed[i]&&g->view.health[i]==g->view.max_health);
  for(int j=0;j<8;j++)assert(!g->view.inventory[i][j]);
 }
 step(g,21,0,-1,-1);assert(lowerScene(g));
 if(!mode){
  g->entrance.phase=PLAY_ENTRANCE_DONE;
  step(g,1,0,-1,-1);step(g,WAIVER_MOVE+PAN_TICKS,0,-1,-1);assert(!deckTime(g));
  assert(g->screen==INDICATOR&&g->view.major_round==round&&g->view.grants_each==round*2);
 }
}
int main(void){
 (void)routeCamera;(void)cameraFlags;(void)entryFill;(void)clubDim;(void)basinDim;
 Game g;setup(&g,15);
 for(unsigned dt=1;dt<=9;dt++){
  run(&g,2,0,0,DEALER_END,dt,0);run(&g,4,0,1,DEALER_END,dt,0);
  run(&g,1,0,2,DEALER_END,dt,0);run(&g,1,0,2,DEALER_END,dt,1);
  for(int i=0;i<3;i++)run(&g,1,0,i,PLAYER_END,dt,0);
  run(&g,1,1,0,DEALER_END,dt,0);run(&g,2,1,0,PLAYER_END,dt,0);run(&g,50,1,0,MEDICINE_END,dt,0);
 }
 play_session_destroy(g.session);
 puts("90 terminal scenarios passed, both actors, medicine, pause, clock wrap, touch and keys, same-batch restart");
}