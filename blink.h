#pragma once
#include "build/blink_keys.h"

// Separate cosmetic streams: no draw or camera change advances the game RNG.
typedef struct { unsigned rng; unsigned short phase,delay; } BlinkClock;
static unsigned blinkDelay(BlinkClock *clock,const struct BlinkGroup *group){
 unsigned x=clock->rng;
 x^=x<<13;x^=x>>17;x^=x<<5;
 clock->rng=x;
 return group->minimum+(((x>>16)*(group->maximum-group->minimum+1u))>>16);
}

// Called after the entrance fill, once before rendering either screen.
// _ready starts all the timers together even behind closed doors. The two
// awaits in BlinkerBranch.Loop use the same random duration for on and off.
static void blinkLighting(const Game *g){
 static BlinkClock clocks[BLINK_COUNT];
 static unsigned last;
 static bool running;
 if(activeBank!=BANK_BATH&&activeBank!=BANK_APPROACH&&activeBank!=BANK_TABLE){
  running=false;
  return;
 }
 bool restart=!running||g->now<last;
 unsigned dt=restart?0:g->now-last;
 running=true;
 last=g->now;
 unsigned slot=activeBank==BANK_TABLE;
 for(unsigned j=0;j<sizeof blinkGroups/sizeof *blinkGroups;j++){
  const struct BlinkGroup *group=blinkGroups+j;
  unsigned lo=0xffffu,hi=0;
  for(unsigned i=group->first;i<group->end;i++){
   BlinkClock *clock=clocks+i;
   if(restart){
    clock->rng=g->seed^(0x9e3779b9u*(i+1u));
    if(!clock->rng)clock->rng=1;
    clock->phase=0;
    clock->delay=blinkDelay(clock,group);
   }
   unsigned phase=clock->phase+dt*BLINK_UNIT;
   while(phase>=2u*clock->delay){
    phase-=2u*clock->delay;
    clock->delay=blinkDelay(clock,group);
   }
   clock->phase=phase;
   if(activeBank==BANK_BATH)continue;
   const struct BlinkRange *r=blinkRanges+i;
   unsigned start=r->start[slot],end=start+r->count[slot];
   if(end>bankSpec[activeBank].vertices)continue;
   const unsigned char *rgb=phase<clock->delay?group->rgb:blinkOff;
   // A cached room may have been inactive, and entryLighting may have
   // rewritten individual vertices. Restore only this material's RGB.
   for(unsigned k=start;k<end;k++){
    unsigned char *c=vtx[k].color;
    if(c[0]==rgb[0]&&c[1]==rgb[1]&&c[2]==rgb[2])continue;
    c[0]=rgb[0];c[1]=rgb[1];c[2]=rgb[2];
    if(k<lo)lo=k;
    if(k>hi)hi=k;
   }
  }
  if(lo<=hi){
   lo&=~1u;hi|=1u;
   GSPGPU_FlushDataCache(vtx+lo,(hi+1u-lo)*sizeof(Vertex));
  }
 }
}
