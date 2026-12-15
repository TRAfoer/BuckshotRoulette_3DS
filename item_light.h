#pragma once
#include <math.h>
#include <stdint.h>

typedef struct {
 unsigned take,vertex;
 uint16_t begin,count,positions,length,start;
 float scale,invRange4,energy,red,green,blue;
} LampGroup;
typedef struct {float x,y,z;} LampPoint;
typedef struct {uint16_t corners,count;int8_t nx,ny,nz;uint8_t base,albedo;} LampProbe;
typedef struct {uint8_t r,g,b;} LampColor;
typedef struct {unsigned first,n;} LampSpan;
typedef struct {unsigned take,first,n;} LampRange;
typedef int16_t LampUV[12];
#include "build/item_light.h"
#define ITEM_COUNT(a) (sizeof(a)/sizeof((a)[0]))

// FrameBegin retires the preceding command list. Only actor-specific vertex
// colors and the original phone material UVs vary between command lists.
static unsigned itemLastTake,itemLastTick;
static inline void itemTint(Vertex *v,unsigned n,LampColor color){
 for(unsigned j=0;j<n;j++){
  v[j].color[0]=color.r;v[j].color[1]=color.g;v[j].color[2]=color.b;
 }
}
static inline void initItemLights(Vertex *vbo){
 itemLastTake=0;
 // The original visibility tracks alternate the eight diodes as a group.
 // Its color is sampled after the original room's environment adjustments.
 for(unsigned j=0;j<ITEM_COUNT(itemLeds);j++)
  itemTint(vbo+itemLeds[j].first,itemLeds[j].n,inverterLed);
}
static inline uint8_t itemChannel(float energy){
 return energy>=65025.f?255:(uint8_t)(sqrtf(energy)+.5f);
}
static inline void itemIlluminate(Vertex *vbo,const LampGroup *g,unsigned tick,float power){
 unsigned t=tick/2>=g->start?tick/2-g->start:0;
 if(tick/2<g->start||(g->length>1&&t>=g->length)){power=0.f;t=0;}
 if(g->length==1)t=0;
 const LampPoint *p=itemPositions+g->positions+t;
 LampPoint lamp=*p;
 if((tick&1)&&t+1<g->length){
  lamp.x=(lamp.x+p[1].x)*.5f;
  lamp.y=(lamp.y+p[1].y)*.5f;
  lamp.z=(lamp.z+p[1].z)*.5f;
 }
 Vertex *surface=vbo+g->vertex;
 for(unsigned j=g->begin;j<g->begin+g->count;j++){
  const LampProbe *probe=itemProbes+j;
  const uint16_t *indices=itemCorners+probe->corners;
  const int16_t *v=surface[*indices].pos;
  float x=lamp.x-g->scale*v[0],y=lamp.y-g->scale*v[1],z=lamp.z-g->scale*v[2];
  float dist2=x*x+y*y+z*z,face=x*probe->nx+y*probe->ny+z*probe->nz;
  float fade=1.f-dist2*dist2*g->invRange4;
  uint8_t base=probe->base;
  LampColor rgb={base,base,base};
  if(fade>0.f&&face>0.f&&power>0.f){
   // Lambert cosine, inverse square distance and a smooth finite light radius.
   // The charts store display-space colors. Combine energy in linear space.
   float e=face*fade*fade*g->energy*power*probe->albedo*probe->albedo;
   e/=127.f*sqrtf(dist2)*(dist2<.01f?.01f:dist2);
   float b=base*base;
   rgb=(LampColor){itemChannel(b+e*g->red),itemChannel(b+e*g->green),itemChannel(b+e*g->blue)};
  }
  for(unsigned k=0;k<probe->count;k++)itemTint(surface+indices[k],1,rgb);
 }
}
static inline void itemPhone(Vertex *vbo,unsigned tick){
 unsigned t=tick/2;
 if(t>=ITEM_COUNT(itemCrackUV))t=ITEM_COUNT(itemCrackUV)-1;
 // Preserve the near-instant scale jump when the cracked screen switches red.
 unsigned next=t+((tick&1)&&t+1<ITEM_COUNT(itemCrackUV));
 if(tick==ITEM_RED)t=next;
 for(unsigned k=0;k<12;k++)
  vbo[ITEM_LCD+k/2].uv[k&1]=(itemCrackUV[t][k]+itemCrackUV[next][k])/2;
 uint8_t channel=tick<ITEM_RED?128:0;
 itemTint(vbo+ITEM_LCD,6,(LampColor){128,channel,channel});
}
static inline void lightItemTake(Vertex *vbo,Take take,unsigned tick){
 if(!take.n||(take.first==itemLastTake&&tick==itemLastTick))return;
 for(unsigned r=0;r<ITEM_COUNT(itemRanges);r++){
  const LampRange *range=itemRanges+r;
  if(range->take!=take.first)continue;
  itemLastTake=take.first;itemLastTick=tick;
  if(take.first==dealerTakes[2].first){
   unsigned t=tick<ITEM_COUNT(itemEmber)?tick:ITEM_COUNT(itemEmber)-1;
   itemTint(vbo+ITEM_TIP,ITEM_TIP_N,itemEmber[t]);
  }else{
   float power=1.f;
   if(take.first==userTakes[2].first)power=tick<ITEM_COUNT(itemIgnition)?itemIgnition[tick]:0.f;
   if(take.first==userTakes[8].first)itemPhone(vbo,tick);
   for(unsigned j=0;j<ITEM_COUNT(itemGroups);j++)if(itemGroups[j].take==take.first)
    itemIlluminate(vbo,itemGroups+j,tick,power);
  }
#ifdef __3DS__
  GSPGPU_FlushDataCache(vbo+range->first,range->n*sizeof(Vertex));
#endif
  return;
 }
}
#undef ITEM_COUNT
