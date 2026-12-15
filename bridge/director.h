#pragma once
#include "camera.h"
// The native game owns the menus and the game clock. The Godot scene owns
// the socket, lens interpolation, texture mode and CameraShaker offsets.
enum { LAB_KEY=2048, LOOK_HELD=4096 };
typedef struct {
 BrView view;
 bool lab,shaking;
 int lastPlace,lastFlags;
} CameraLink;

static int cameraPlace(const Game *g){
 if(g->screen==ENTRY&&!g->pillStage&&!g->entrance.queued){
  if(g->entrance.phase==PLAY_ENTRANCE_BATHROOM)return BR_BATH;
  if(g->entrance.phase==PLAY_ENTRANCE_CORRIDOR)return BR_CORRIDOR;
 }
 if(g->screen==CHOICE||g->screen==GRANT||g->screen==ACT||g->screen==DONOR)return BR_TABLE;
 return BR_OTHER;
}
static bool onImpact(const Game *g){
 if(g->screen==RESCUE)return age(g)-RESCUE_OPEN<SHAKE_TICKS;
 if(g->screen!=ACT)return false;
 if(playerRevival(g)&&age(g)-revivalStart(g)-REV_OPEN<SHAKE_TICKS)return true;
 if(g->resolved&&g->action.kind==PLAY_ACTION_SHOT&&g->event.shell==GP_LIVE)
  return age(g)-impact(g)<SHAKE_TICKS;
 return g->badMedicine&&age(g)-reactionAt(g)-25<SHAKE_TICKS;
}
// Intercept lab controls before updating the game. No input crosses the
// boundary in either direction, and no extra PlaySession is created.
static bool routeCamera(CameraLink *c,const Game *g,Input *in,int *flags){
 int k=in->key;
 in->key&=~(LAB_KEY|LOOK_HELD);
 *flags=0;
 if(c->lab){
  if(k&(START|PAUSE))c->lab=false;
  else if(k&(ACCEPT|LEFT|RIGHT))*flags=BR_SWITCH;
  else if(k&BACK)*flags=BR_ZOOM;
  else if(k&ERASE)*flags=BR_SHAKE;
  else if(k&LAB_KEY)*flags=BR_FILTER;
  return true;
 }
 if(g->screen==MENU&&g->page==FRONT&&(k&LAB_KEY)){
  c->lab=true;
  return true;
 }
 if(!g->paused&&cameraPlace(g)!=BR_OTHER){
  if(k&LAB_KEY)*flags|=BR_FILTER;
  if(k&LOOK_HELD)*flags|=BR_HELD;
 }
 return false;
}
static int cameraFlags(CameraLink *c,const Game *g,int flags){
 if(c->lab)return flags;
 if(g->paused)return BR_PAUSE;
 bool shaking=onImpact(g);
 if(shaking&&!c->shaking)flags|=BR_SHAKE;
 c->shaking=shaking;
 if(cameraPlace(g)==BR_OTHER||g->screen==ACT)flags&=~BR_HELD;
 return flags;
}
