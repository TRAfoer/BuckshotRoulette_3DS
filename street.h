#pragma once
#include "build/street_keys.h"

// The authored 5-second light and the .85-speed camera start together,
// then loop independently. The final key is the outgoing lamp position.
static inline unsigned streetWeight(unsigned phase,unsigned curve){
 unsigned key=phase/STREET_STEP,f=phase%STREET_STEP;
 return ((STREET_STEP-f)*streetKeys[key][curve]+f*streetKeys[key+1][curve]+STREET_STEP/2)/STREET_STEP;
}
static void illuminateCar(Vertex *vertices,unsigned *previous,unsigned time){
 unsigned phase=time%STREET_PERIOD;
 if(*previous==phase)return;
 unsigned first=STREET_VERTS,last=0;
 for(unsigned i=0;i<sizeof streetVertices/sizeof *streetVertices;i++){
  const struct StreetVertex *s=&streetVertices[i];
  unsigned power=streetWeight(phase,s->curve);
  unsigned old=*previous==STREET_PERIOD?0:streetWeight(*previous,s->curve);
  if(old==power)continue;
  unsigned char *color=vertices[s->id].color;
  for(int c=0;c<3;c++){
   unsigned value=s->base[c]+((s->base[c]*streetRGB[c]*power+16384)>>15);
   color[c]=value>255?255:value;
  }
  if(first>s->id)first=s->id;
  last=s->id;
 }
 *previous=phase;
 // FrameBegin already drained the previous list. Publish only the modified
 // range before binding this bank, including colours restored after the sweep.
 if(first<=last){
  first&=~1u;
  last|=1u;
  GSPGPU_FlushDataCache(vertices+first,(last+1-first)*sizeof(Vertex));
 }
}
