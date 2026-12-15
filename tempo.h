#pragma once
#include "build/tempo_keys.h"
// Native and script animation clocks share whole scene ticks. NDSP and
// user interactions such as hold-to-exit continue to run in wall time.
static inline void beginFinish(Game *g){
 if(!dealerHit(g)||!g->event.killed)return;
 g->slowActive=true;
 g->slowAt=g->now;
 g->slowWall=0;
}
static inline unsigned sceneTicks(Game *g,unsigned wall){
 if(!g->slowActive||!wall)return wall;
 unsigned before=g->slowWall,left=SLOW_WALL-before;
 if(wall>=left){
  g->slowActive=false;
  g->slowWall=SLOW_WALL;
  return SLOW_TICKS-sceneAtWall[before]+(wall-left);
 }
 g->slowWall=before+wall;
 return sceneAtWall[g->slowWall]-sceneAtWall[before];
}
// DeathManager.Kill waits 2.2 seconds before OutOfHealth; the round
// manager then waits another second and .8 s before darkening the counter.
enum { BATCH_OFF=240,BATCH_WIN=300,BATCH_DONE=440,BATCH_FINAL=264 };
static inline void finishCues(Game *g,unsigned dt){
 if(!dealerHit(g)||!g->event.killed)return;
 unsigned t=age(g)-impact(g);
 if(g->view.major_round<2){
  if(crossed(t,dt,BATCH_OFF))g->fx=PA_SFX_ROUND_INDICATOR_SHUT_DOWN;
  if(crossed(t,dt,BATCH_WIN))g->fx=PA_SFX_WINNER;
  if(crossed(t,dt,BATCH_DONE)){
   g->fx=PA_SFX_ROUND_INDICATOR_SHUT_DOWN;
   g->batchQuiet=true;
  }
 }else{
  if(g->mode&&crossed(t,dt,BATCH_OFF))g->batchQuiet=true;
  if(crossed(t,dt,BATCH_OFF)||crossed(t,dt,BATCH_OFF+6)||crossed(t,dt,BATCH_OFF+13))
   g->fx=PA_SFX_HEALTH_COUNTER_ERROR1;
 }
}
