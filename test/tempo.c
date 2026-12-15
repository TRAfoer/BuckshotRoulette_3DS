#include "game.h"
#include <assert.h>
static void run(unsigned dt){
 Game g={.now=11,.screen=ACT,.resolved=true};
 g.action.kind=PLAY_ACTION_SHOT;g.action.target=GP_DEALER;g.event.shell=GP_LIVE;
 beginFinish(&g);assert(!g.slowActive);
 g.event.killed=true;g.action.target=GP_PLAYER;
 beginFinish(&g);assert(!g.slowActive);
 for(int a=0;a<2;a++){
  g.action.actor=a;g.action.target=GP_DEALER;
  g.event.shell=GP_BLANK;beginFinish(&g);assert(!g.slowActive);
  g.event.shell=GP_LIVE;g.now=~0u-100;beginFinish(&g);
  unsigned origin=g.now,wall=0;
  assert(g.slowActive&&g.slowAt==origin);
  while(wall<720){
   unsigned step=sceneTicks(&g,dt);
   assert(step<=dt);g.now+=step;wall+=dt;
   if(wall==60)assert(g.now-origin>=13&&g.now-origin<=16);
   if(wall==180)assert(g.now-origin>=50&&g.now-origin<70);
   if(wall==720)assert(g.now-origin==720+420-SLOW_WALL&&!g.slowActive);
  }
 }
 beginFinish(&g);assert(g.slowActive);
 g.paused=true;unsigned now=g.now;
 update(&g,(Input){HELD_EXIT,-1,-1},8,0);assert(g.now==now&&g.slowActive);
 update(&g,(Input){HELD_EXIT,-1,-1},120,0);assert(g.screen==MENU&&!g.slowActive);
}
static void counterFinish(int mode,unsigned round){
 Game g={.screen=ACT,.mode=mode,.resolved=true};
 g.view.major_round=round;
 g.action=(PlayAction){.kind=PLAY_ACTION_SHOT,.actor=GP_PLAYER,.target=GP_DEALER};
 g.event=(PlayEvent){.killed=true,.shell=GP_LIVE};
 unsigned hit=impact(&g);
 for(unsigned i=0;i<=440;i++){
  g.now=hit+i;g.fx=-1;
  finishCues(&g,1);
  Counter c=counterState(&g);
  assert(c.on==(i<(round<2?240:264)));
  if(round==2&&i>=240){
   bool flash=i<243||(i>=246&&i<253);
   assert(c.error[0]==flash&&c.error[1]==flash);
  }
  assert(c.winner==(round<2&&i>=300&&i<440));
  if(round<2){
   assert(g.fx==(i==240||i==440?PA_SFX_ROUND_INDICATOR_SHUT_DOWN:i==300?PA_SFX_WINNER:-1));
   assert(g.batchQuiet==(i>=440));
  }else{
   assert(g.fx==(i==240||i==246||i==253?PA_SFX_HEALTH_COUNTER_ERROR1:-1));
   assert(g.batchQuiet==(mode&&i>=240));
  }
  g.fx=-1;finishCues(&g,0);assert(g.fx==-1);
 }
}
int main(void){
 for(int i=0;i<2;i++)for(unsigned r=0;r<3;r++)counterFinish(i,r);
 (void)setup;
 for(unsigned i=1;i<=9;i++)if(720%i==0)run(i);
 for(unsigned mode=0;mode<2;mode++)for(unsigned r=0;r<3;r++)for(unsigned lines=1;lines<=3;lines++){
  Game g={.screen=LOADING,.mode=(int)mode,.readLines=lines};
  g.view.major_round=r;g.view.upcoming_load=(GpLoadConfig){.live=4,.blank=4};
  bool fast=mode||r;
  assert(loadLead(&g)==(fast?0:48));
  assert(spokenHold(&g)==(!mode&&lines<3?180:0));
  for(unsigned j=0;j<8;j++){
   unsigned t=countAt(&g,j),n=countAt(&g,j+1);
   assert(n-t>=(fast?10:19)&&n-t<=(fast?11:20));
   g.now=t;assert(actingAt(&g).actor.take.first==actor_insert.first);
  }
  g.now=countAt(&g,8);
  assert(actingAt(&g).actor.take.first!=actor_insert.first);
  assert(returnHomeAt(&g)==countAt(&g,8)+48+(fast?10:25)||returnHomeAt(&g)==countAt(&g,8)+48+(fast?11:26));
 }
 printf("Time scale 420 game ticks in %u wall ticks, pause, reset, and both load tempos OK\n",SLOW_WALL);
}
