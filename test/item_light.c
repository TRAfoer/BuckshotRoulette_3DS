#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "build/takes.h"
typedef struct {int16_t pos[4],uv[2];uint8_t color[4];} Vertex;
#include "item_light.h"

static Vertex base[ART_VERTS],lit[ART_VERTS];
static unsigned glow(Take take,unsigned tick){
 lightItemTake(lit,take,tick);
 unsigned red=0,green=0;
 for(unsigned j=0;j<sizeof itemRanges/sizeof *itemRanges;j++){
  const LampRange *r=itemRanges+j;
  if(r->take!=take.first)continue;
  for(unsigned i=r->first;i<r->first+r->n;i++){
   assert(!memcmp(lit[i].pos,base[i].pos,sizeof base[i].pos));
   assert(lit[i].color[3]==base[i].color[3]);
   if(i>=ITEM_LCD&&i<ITEM_LCD+6)continue;
   assert(lit[i].color[0]>=base[i].color[0]);
   red+=lit[i].color[0]-base[i].color[0];
   green+=lit[i].color[1]-base[i].color[1];
  }
 }
 assert(red>=green);
 return red;
}
int main(void){
 FILE *f=fopen("romfs/performance.bin","rb");assert(f);
 assert(!fseek(f,-(long)sizeof base,SEEK_END));
 assert(fread(base,sizeof base,1,f)==1);fclose(f);
 memcpy(lit,base,sizeof base);
 initItemLights(lit);
 unsigned changes=0;
 for(unsigned i=0;i<ART_VERTS;i++)if(memcmp(&lit[i],&base[i],sizeof(Vertex))){
  assert(lit[i].color[0]==118&&lit[i].color[1]==128&&lit[i].color[2]==118);
  changes++;
 }
 assert(changes==16*36);
 assert(!glow(userTakes[2],92));
 unsigned onset=glow(userTakes[2],93),flame=glow(userTakes[2],120);
 assert(onset>0&&flame>onset&&glow(userTakes[2],154)>0);
 assert(!glow(userTakes[2],155));
 assert(glow(userTakes[2],120)==flame);
 assert(!glow(userTakes[2],0));
 assert(!glow(dealerTakes[2],132));
 unsigned tip=glow(dealerTakes[2],207);
 assert(lit[ITEM_TIP].color[0]==211&&lit[ITEM_TIP].color[1]==108&&!lit[ITEM_TIP].color[2]);
 assert(tip==211*ITEM_TIP_N&&glow(dealerTakes[2],222)==tip);
 assert(glow(dealerTakes[2],237)==26*ITEM_TIP_N);
 assert(!glow(dealerTakes[2],1));
 unsigned inverter=glow(userTakes[7],60);
 assert(inverter&&!glow(userTakes[7],0));
 unsigned drawer=glow(dealerTakes[8],130);
 assert(drawer&&glow(dealerTakes[8],30)==drawer);
 unsigned phone=glow(userTakes[8],120);
 assert(phone);
 glow(userTakes[8],66);
 assert(lit[ITEM_LCD].uv[0]==1180&&lit[ITEM_LCD].uv[1]==1001);
 glow(userTakes[8],366);
 assert(lit[ITEM_LCD].color[1]==128);
 assert(lit[ITEM_LCD].uv[0]-lit[ITEM_LCD+1].uv[0]>31000);
 glow(userTakes[8],367);
 assert(lit[ITEM_LCD].color[0]==128&&lit[ITEM_LCD].color[1]==0&&lit[ITEM_LCD].color[2]==0);
 assert(lit[ITEM_LCD].uv[0]-lit[ITEM_LCD+1].uv[0]<965);
 assert(glow(userTakes[8],120)==phone);
 for(unsigned j=0;j<sizeof itemGroups/sizeof *itemGroups;j++){
  const LampGroup *g=itemGroups+j;
  assert(g->begin+g->count<=sizeof itemProbes/sizeof *itemProbes);
  assert(g->positions+g->length<=sizeof itemPositions/sizeof *itemPositions);
  for(unsigned k=g->begin;k<g->begin+g->count;k++){
   const LampProbe *p=itemProbes+k;
   assert(p->corners+p->count<=sizeof itemCorners/sizeof *itemCorners);
   for(unsigned c=0;c<p->count;c++)assert(g->vertex+itemCorners[p->corners+c]<ART_VERTS);
  }
 }
 printf("AC10 lamps, 16 diodes and original phone UVs verified. Red sums %u %u %u %u %u\n",flame,tip,inverter,drawer,phone);
 return 0;
}
