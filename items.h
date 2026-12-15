#pragma once

typedef struct {uint16_t frame;int16_t m[12];} PpKey;
typedef struct {uint16_t first,count;} PpTrack;
#include "../NDS/nds_first_person_test/build/pure_3d/pure_props.inc"
static bool propMatrix(C3D_Mtx *m,unsigned index,unsigned frame){
 PpTrack track=pp_tracks[index];
 const PpKey *key=pp_keys+track.first;
 unsigned i=0,j=track.count-1;
 if(frame<key[0].frame||frame>key[j].frame)return false;
 while(j>i+1){
  unsigned mid=(i+j)/2;
  if(frame<key[mid].frame)j=mid;else i=mid;
 }
 float t=i==j?0:(float)(frame-key[i].frame)/(key[j].frame-key[i].frame);
 for(int k=0;k<12;k++)m->r[k%3].c[3-k/3]=(key[i].m[k]+t*(key[j].m[k]-key[i].m[k]))/512.f;
 return true;
}
static float slots3d[2][9][8][12];
static bool loadItems(void){
 FILE *f=fopen("romfs:/items.bin","rb");
 if(!f)return false;
 bool ok=fread(slots3d,sizeof slots3d,1,f)==1;
 fclose(f);return ok;
}
// A single world-space inventory snapshot feeds both LCDs and the contact map.
// All 16 slots plus the pending grant can be present during a frame.
typedef struct { C3D_Mtx model; Performance visual; float light; unsigned detail; } StockPose;
static StockPose stock[17];
static unsigned stockCount;
static void appendStock(int type,const C3D_Mtx *m,float light,bool detail){
 stock[stockCount++]=(StockPose){.model=*m,.visual={.prop=sampleTake(stockTakes[type-1],0)},.light=light,.detail=detail};
}
static void drawStock(const C3D_Mtx *vp){
 if(!stockCount)return;
 beginArt();
 for(unsigned i=0;i<stockCount;i++){
  const StockPose *item=stock+i;
  C3D_Mtx clip;Mtx_Multiply(&clip,vp,&item->model);
  drawArt(&item->visual,&clip,item->light,casting?0:item->detail);
 }
}
#include "build/item_moves.h"
static void sampleInventory(C3D_Mtx *m,const int keys[][12],unsigned ticks,unsigned last){
 unsigned j=ticks/2;
 if(j>last)j=last;
 unsigned k=j+(j<last&&(ticks&1));
 Mtx_Identity(m);
 for(int i=0;i<12;i++)m->r[i%3].c[3-i/3]=(keys[j][i]+keys[k][i])/8192.f;
}
static void prepareStock(const Game *g){
 stockCount=0;
 if(g->screen<CLEAR_DECK || g->screen>DONOR)return;
 for(int side=0;side<2;side++)for(int slot=0;slot<8;slot++){
  int type=visibleStock(g,side,slot);if(!type||type>9)continue;
  float *data=slots3d[side][type-1][slot];C3D_Mtx m;Mtx_Identity(&m);float light=1;
  for(int r=0;r<3;r++)for(int k=0;k<4;k++)m.r[r].c[3-k]=data[k*3+r];
  bool selected=(g->screen==CHOICE&&side==GP_PLAYER&&g->focus==slot+1)||
   (g->screen==DONOR&&side==GP_DEALER&&g->focus==slot&&age(g)>=PAN_TICKS);
  if(g->screen==CLEAR_DECK){
   int plate=side*2+(m.r[2].w>0);
   const short *off=sink[clearFrame(g)][plate];
   for(int r=0;r<3;r++)m.r[r].w+=off[r]/4096.f;
   light=limitf((CLEAR_COMMIT*2.f-age(g))/(2*(CLEAR_COMMIT-CLEAR_START)),0,1);

  }
  bool detail=selected;
  if(selected)m.r[1].w+=.05f;
  if(g->screen==ACT&&(g->action.kind==PLAY_ACTION_ITEM||g->action.kind==PLAY_ACTION_ADRENALINE_PRELUDE)){
   bool take=borrowing(g)?(side!=(int)g->action.actor&&slot==g->action.stolen_slot):
    (side==(int)g->action.actor&&slot==g->action.slot);
   if(take){
    unsigned t=age(g);
    if(g->action.actor==GP_PLAYER){
     if(t>=LIFT_TICKS)continue;
     detail=true;
     sampleInventory(&m,liftKeys[side][type-1][slot],t,12);
    }else if(t>=18)continue;
   }
  }
  appendStock(type,&m,light,detail);
 }
 if(g->screen==GRANT&&g->delivery!=WAIT_INTAKE){
  int type=g->grant.item;
  C3D_Mtx m;
  unsigned t=g->now-g->deliveryStart;
  if(g->delivery==PLACING)sampleInventory(&m,placeKeys[type-1][g->focus],t,14);
  else sampleInventory(&m,takeKeys[type-1],g->delivery==HOLDING?28:t,14);
  appendStock(type,&m,1,true);
 }
}
