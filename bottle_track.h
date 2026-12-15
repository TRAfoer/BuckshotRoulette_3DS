#pragma once
#include "build/bottle_track.h"

#define BOTTLE_COUNT(data) (sizeof(data)/sizeof((data)[0]))
#define BOTTLE_AT(data,t) ((data)[(t)<BOTTLE_COUNT(data)?(t):BOTTLE_COUNT(data)-1])

#ifdef __3DS__
// Source vertices stay in mesh space. Rows include the parent transform,
// original scale and translation, with the last pose held while choosing.
static inline void poseBottle(C3D_Mtx *bottle,unsigned tick){
 const float *pose=BOTTLE_AT(bottleWorld,tick);
 Mtx_Identity(bottle);
 for(int r=0;r<3;r++)for(int c=0;c<4;c++)bottle->r[r].c[3-c]=pose[r*4+c];
}
#endif

static inline unsigned pillOpacity(const Game *g){
 if(g->pillStage==1){
  unsigned elapsed=g->now-g->pillTime;
  if(elapsed<BOTTLE_PROMPT)return 0;
  return BOTTLE_AT(bottleShow,elapsed-BOTTLE_PROMPT);
 }
 if(g->pillStage==2)return BOTTLE_AT(bottleHide,g->now-g->pillChosen);
 return 0;
}

static inline float pillGain(const Game *g){
 unsigned elapsed=g->now-g->pillChosen;
 if(g->pillStage==2)return BOTTLE_AT(bottleFadeOut,elapsed);
 if(g->pillStage==3)return BOTTLE_AT(bottleFadeIn,g->now-g->entrance.origin);
 // Input resumes 0.6 s into the two-second fade. Opening the door can
 // change entrance.origin before the fade has finished.
 if(g->pillChosen&&elapsed>=BOTTLE_RESET)return BOTTLE_AT(bottleFadeIn,elapsed-BOTTLE_RESET);
 return 1.f;
}

static inline float bottleLight(const Game *g){
 if(g->pillStage==1||g->pillStage==2){
  float gain=BOTTLE_AT(bottleLift,g->now-g->pillTime);
  if(g->pillStage==2)gain*=BOTTLE_AT(bottleRestore,g->now-g->pillChosen);
  return gain;
 }
 if(g->pillStage==3)return 1.f;
 unsigned elapsed=g->now-g->entrance.origin;
 // NO restarts the local lamp as the controls become available again.
 unsigned start=g->pillChosen?BOTTLE_ENABLE:0;
 return elapsed<start?1.f:bottleFlash[(elapsed-start)%BOTTLE_COUNT(bottleFlash)];
}

#undef BOTTLE_AT
#undef BOTTLE_COUNT
