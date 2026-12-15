#pragma once
#include "kickoff.h"
#include "entry_controls.h"

// Isolate the selectable source meshes. The caller already cleared the
// touch depth/colour target and set the tilted 320-by-240 viewport.
static void drawEntryControls(const Game *g){
 C3D_BufInfo *bi=C3D_GetBufInfo();
 BufInfo_Init(bi);BufInfo_Add(bi,extra->vbo,sizeof(Vertex),3,0x210);
 C3D_DepthTest(true,GPU_GEQUAL,GPU_WRITE_ALL);
 C3D_AlphaTest(true,GPU_GREATER,0);
 C3D_AlphaBlend(GPU_BLEND_ADD,GPU_BLEND_ADD,GPU_ONE,GPU_ZERO,GPU_ONE,GPU_ZERO);
 for(int i=0;i<6;i++)C3D_TexEnvInit(C3D_GetTexEnv(i));
 C3D_TexEnv *env=C3D_GetTexEnv(0);
 C3D_TexEnvSrc(env,C3D_Both,GPU_TEXTURE0,GPU_PRIMARY_COLOR,GPU_PRIMARY_COLOR);
 C3D_TexEnvFunc(env,C3D_Both,GPU_MODULATE);
 C3D_TexEnvScale(env,C3D_RGB,GPU_TEVSCALE_4);
 C3D_Mtx projection;
 Mtx_PerspTilt(&projection,2.f*atanf(120.f/ENTRY_FOCAL),320.f/240,64,640,false);
 unsigned offset=0,last=0;
 for(unsigned j=0;j<extra->count;j++){
  ExtraGroup group=extra->draw[j];
  unsigned first=offset;offset+=group.n;
  if(group.role!=1&&group.role!=3)continue;
  if(group.role!=last){
   EntryControl c;
   if(!entryControl(g,group.role,&c))continue;
   last=group.role;
   C3D_Mtx lens=projection,view,clip;
   lens.r[0].z+=(c.y-120)/120.f;
   lens.r[1].z+=(c.x-160)/160.f;
   Mtx_Identity(&view);
   for(int r=0;r<3;r++)for(int k=0;k<4;k++)view.r[r].c[3-k]=c.view[r][k];
   Mtx_Multiply(&clip,&lens,&view);
   C3D_FVUnifMtx4x4(GPU_VERTEX_SHADER,uProj,&clip);
   // mesh.v.pica adds shadow.z * clip.z + shadow.w to each channel.
   // A constant fill keeps each face independent of projection depth.
   // Apply it before texture modulation, including on unselected meshes.
   C3D_FVUnifSet(GPU_VERTEX_SHADER,uUnpack,1.f/1024,1.f/2048,(1-c.fill)*c.gain/510.f,1);
   C3D_FVUnifSet(GPU_VERTEX_SHADER,uShadow,0,0,0,c.fill*c.gain*.25f);
  }
  C3D_Tex *tex=extra->tex+group.tex;
  C3D_TexSetFilter(tex,GPU_NEAREST,GPU_NEAREST);
  C3D_TexBind(0,tex);
  C3D_DrawArrays(GPU_TRIANGLES,first,group.n);
 }
 C3D_FVUnifSet(GPU_VERTEX_SHADER,uShadow,.5f,.5f,0,0);
}

static const Arrival *arrivalAt(const Game *g){
 if(g->screen!=ENTRY||g->entrance.phase!=PLAY_ENTRANCE_ENTER)return NULL;
 unsigned t=g->now-g->entrance.origin;
 if(t<ARRIVAL_FIRST)return NULL;
 t-=ARRIVAL_FIRST;
 return &arrivalKeys[t<ARRIVAL_LEAD?t:ARRIVAL_LEAD];
}
static void arrivalPose(C3D_Mtx *m,const float *key){
 Mtx_Identity(m);
 for(int r=0;r<3;r++)for(int c=0;c<4;c++)m->r[r].c[3-c]=key[r*4+c];
}
// Local meshes use the same view, depth target and grade as the static room.
// Roles in bath_fx / hall_fx are 1 door (with handle), 2 leg and 3 bottle.
static void drawEntrance(const Game *g,const C3D_Mtx *vp,float gain,bool lower){
 bool bath=activeBank==BANK_BATH;
 bool kicking=g->entrance.phase==(bath?PLAY_ENTRANCE_EXIT:PLAY_ENTRANCE_ENTER);
 bool lifting=g->pillStage==1||g->pillStage==2;
 unsigned tick=kicking?g->now-g->entrance.origin:0;
 C3D_Mtx door,leg,bottle,clip;
 poseKick(&door,&leg,bath,tick);
 if(bath&&pillsAvailable(g))poseBottle(&bottle,lifting?g->now-g->pillTime:0);
 C3D_BufInfo *bi=C3D_GetBufInfo();
 BufInfo_Init(bi);BufInfo_Add(bi,extra->vbo,sizeof(Vertex),3,0x210);
 C3D_FVUnifSet(GPU_VERTEX_SHADER,uUnpack,1.f/1024,1.f/2048,1.f/255,1);
 C3D_DepthTest(true,GPU_GEQUAL,GPU_WRITE_ALL);
 C3D_AlphaTest(true,GPU_GREATER,0);
 C3D_AlphaBlend(GPU_BLEND_ADD,GPU_BLEND_ADD,GPU_ONE,GPU_ZERO,GPU_ONE,GPU_ZERO);
 const Arrival *arrive=arrivalAt(g);
 unsigned offset=0;
 for(unsigned j=0;j<extra->count;j++){
  ExtraGroup b=extra->draw[j];unsigned start=offset;offset+=b.n;
  C3D_Mtx hand;
  const C3D_Mtx *pose=&door;
  float light=gain;
  if(b.role==2){
   if(!kicking||!legVisible(bath,tick))continue;
   pose=&leg;
  }else if(b.role==3){
   if(!bath||!pillsAvailable(g))continue;
   pose=&bottle;
   if(!lower)light*=bottleLight(g);
  }else if(b.role>=4){
   if(!arrive||!arrive->hand||b.role-3-arrive->hand>1)continue;
   arrivalPose(&hand,arrive->m[1+b.role-3-arrive->hand]);
   pose=&hand;
   C3D_FVUnifSet(GPU_VERTEX_SHADER,uUnpack,1.f/256,1.f/2048,1.f/255,1);
  }
  Mtx_Multiply(&clip,vp,pose);
  C3D_FVUnifMtx4x4(GPU_VERTEX_SHADER,uProj,&clip);
  // The original bottle lamp and the inspection key can exceed 1.
  // Clip only after texture modulation, so bright keys stay visible.
  bool hot=light>1.f;
  C3D_TexEnvScale(C3D_GetTexEnv(1),C3D_RGB,hot?GPU_TEVSCALE_4:GPU_TEVSCALE_2);
  C3D_TexEnvColor(C3D_GetTexEnv(1),0xff000000|0x010101*(u32)(limitf(hot?light*.5f:light,0,1)*255+.5f));
  GPU_TEXTURE_FILTER_PARAM filter=(!lower&&cameraLink.view.linear)?GPU_LINEAR:GPU_NEAREST;
  C3D_Tex *tex=&extra->tex[b.tex];
  C3D_TexSetFilter(tex,filter,filter);
  C3D_TexBind(0,tex);
  C3D_DrawArrays(GPU_TRIANGLES,start,b.n);
 }
}
