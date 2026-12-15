#pragma once
#include "build/smoker_keys.h"
_Static_assert(sizeof smokerKeys/sizeof *smokerKeys==SMOKER_TICKS/SMOKER_STEP+1,"idle smoking track");

// One entry clock for the entire walk. Door cuts change banks, never the pose.
static inline void poseSmoker(Vertex *vertices,const struct SmokerSpan *s,unsigned tick){
 unsigned frame=tick/SMOKER_STEP,w=tick%SMOKER_STEP;
 for(unsigned j=s->first;j<s->first+s->count;j++){
  const struct SmokerBinding *v=smokerBindings+j;
  const short *a=smokerKeys[frame][v->track],*b=smokerKeys[frame+1][v->track];
  for(unsigned d=0;d<3;d++){
   int diff=(b[d]-a[d])*(int)w;
   vertices[v->offset].pos[d]=a[d]+(diff+(diff<0?-2:2))/SMOKER_STEP;
  }
 }
}

#ifdef __3DS__
static void updateSmoker(const Game *g){
 if(g->screen!=ENTRY||g->mode||(activeBank!=BANK_BATH&&activeBank!=BANK_APPROACH))return;
 if(g->entrance.phase==PLAY_ENTRANCE_BATHROOM&&!g->pillStage)return;
 unsigned tick=age(g)%SMOKER_TICKS;
 for(unsigned i=0;i<sizeof smokerSpans/sizeof *smokerSpans;i++){
  const struct SmokerSpan *s=smokerSpans+i;
  unsigned first=activeBank==BANK_BATH?s->bath:s->hall;
  if(first+s->span>bankSpec[activeBank].vertices)return;
  // Only position changes. Keep the RGB written by entryLighting, UVs and w.
  poseSmoker(vtx+first,s,tick);
  GSPGPU_FlushDataCache(vtx+first,s->span*sizeof(Vertex));
 }
}
#endif
