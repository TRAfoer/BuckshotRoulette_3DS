#pragma once
#include "build/rescue_keys.h"

// main.scn floor camera. The original clip runs once, then the actor
// holds the final pose through both dialogue lines and the fade.
_Static_assert(sizeof rescueSkin/sizeof *rescueSkin==RESCUE_KEYS,"rescue skin keys");
_Static_assert(sizeof rescueRigid/sizeof *rescueRigid==RESCUE_KEYS,"rescue attachment keys");
enum { RESCUE_MOVERS=sizeof rescueBindings/sizeof *rescueBindings };
static inline void rescuePose(Vertex *vertices,unsigned tick){
 if(tick>=RESCUE_KEYS)tick=RESCUE_KEYS-1;
 for(unsigned i=0;i<RESCUE_MOVERS;i++){
  const unsigned short *b=rescueBindings[i];
  memcpy(vertices[b[0]].pos,rescueSkin[tick][b[1]],3*sizeof(short));
 }
}

#ifdef __3DS__
static struct {
 Vertex *mesh;
 u16 *indices;
 C3D_Tex texture[3];
 unsigned loaded,pose;
 bool ready;
} rescue;

static void freeRescue(void){
 while(rescue.loaded)C3D_TexDelete(rescue.texture+ --rescue.loaded);
 if(rescue.mesh)linearFree(rescue.mesh);
 if(rescue.indices)linearFree(rescue.indices);
 memset(&rescue,0,sizeof rescue);
}
static bool readRescue(FILE *f){
 u32 h[4];
 if(fread(h,sizeof h,1,f)!=1||memcmp(h,"RSC1",4)||h[1]!=RESCUE_VERTS||
    h[2]!=RESCUE_INDICES||h[3]!=RESCUE_KEYS)return false;
 for(unsigned i=0;i<3;i++){
  C3D_Tex *texture=rescue.texture+i;
  if(!C3D_TexInit(texture,i?64:512,i?64:256,GPU_RGB565))return false;
  rescue.loaded++;
  if(fread(texture->data,texture->size,1,f)!=1)return false;
  GPU_TEXTURE_WRAP_PARAM wrap=i?GPU_REPEAT:GPU_CLAMP_TO_EDGE;
  C3D_TexSetWrap(texture,wrap,wrap);
  C3D_TexFlush(texture);
 }
 rescue.mesh=linearAlloc(RESCUE_VERTS*sizeof(Vertex));
 rescue.indices=linearAlloc(RESCUE_INDICES*sizeof(u16));
 if(!rescue.mesh||!rescue.indices||
    fread(rescue.mesh,sizeof(Vertex),RESCUE_VERTS,f)!=RESCUE_VERTS||
    fread(rescue.indices,sizeof(u16),RESCUE_INDICES,f)!=RESCUE_INDICES||fgetc(f)!=EOF)return false;
 for(unsigned i=0;i<RESCUE_INDICES;i++)if(rescue.indices[i]>=RESCUE_VERTS)return false;
 for(unsigned i=0;i<4;i++){
  const unsigned short *range=rescueRange[i];
  if(range[0]%2||range[1]%3||range[0]+range[1]>RESCUE_INDICES)return false;
 }
 GSPGPU_FlushDataCache(rescue.mesh,RESCUE_VERTS*sizeof(Vertex));
 GSPGPU_FlushDataCache(rescue.indices,RESCUE_INDICES*sizeof(u16));
 return true;
}
static bool prepareRescue(void){
 if(rescue.ready)return true;
 FILE *f=fopen("romfs:/rescue.bin","rb");
 if(!f)return false;
 bool ok=readRescue(f);
 fclose(f);
 if(!ok){freeRescue();return false;}
 rescue.ready=true;
 return true;
}
static void rescuePart(unsigned slot,unsigned material,const C3D_Mtx *matrix){
 const unsigned short *range=rescueRange[slot];
 C3D_Tex *texture=rescue.texture+material;
 GPU_TEXTURE_FILTER_PARAM filter=cameraLink.view.linear?GPU_LINEAR:GPU_NEAREST;
 C3D_TexSetFilter(texture,filter,filter);
 C3D_TexBind(0,texture);
 C3D_FVUnifMtx4x4(GPU_VERTEX_SHADER,uProj,matrix);
 C3D_DrawElements(GPU_TRIANGLES,range[1],C3D_UNSIGNED_SHORT,rescue.indices+range[0]);
}
// Called after scenePass selects the 400x240 target. The shared gradePass
// applies the original brightness track and the dialogue is composited later.
static void drawRescue(unsigned tick){
 if(tick>=RESCUE_KEYS)tick=RESCUE_KEYS-1;
 if(rescue.pose!=tick){
  rescuePose(rescue.mesh,tick);
  unsigned a=rescueBindings[0][0],b=rescueBindings[RESCUE_MOVERS-1][0];
  GSPGPU_FlushDataCache(rescue.mesh+a,(b-a+1)*sizeof(Vertex));
  rescue.pose=tick;
 }
 C3D_Mtx lens;
 Mtx_PerspTilt(&lens,vfov*((float)M_PI/180.f),400.f/240.f,nearClip,farClip,false);
 lens.r[0].y*=cameraLink.view.zoom;
 lens.r[1].x*=cameraLink.view.zoom;
 lens.r[0].z+=cameraLink.view.dy;
 lens.r[1].z-=cameraLink.view.dx;
 // Closest visible attachment depth 1.466, head about 7.5, far wall
 // over 30. Limit full-slider separation to three pixels at either end.
 eyeConvergence=2.8f;
 lens.r[1].w+=eyeConvergence*eyeShift;
 lens.r[1].z+=eyeShift;
 C3D_BufInfo *bi=C3D_GetBufInfo();
 BufInfo_Init(bi);BufInfo_Add(bi,rescue.mesh,sizeof(Vertex),3,0x210);
 C3D_DepthTest(true,GPU_GEQUAL,GPU_WRITE_ALL);
 C3D_AlphaTest(false,GPU_ALWAYS,0);
 C3D_AlphaBlend(GPU_BLEND_ADD,GPU_BLEND_ADD,GPU_ONE,GPU_ZERO,GPU_ONE,GPU_ZERO);
 C3D_FVUnifSet(GPU_VERTEX_SHADER,uShadow,.5f,.5f,0,0);
 for(unsigned i=0;i<6;i++)C3D_TexEnvInit(C3D_GetTexEnv(i));
 C3D_TexEnv *env=C3D_GetTexEnv(0);
 C3D_TexEnvSrc(env,C3D_Both,GPU_TEXTURE0,GPU_PRIMARY_COLOR,GPU_PRIMARY_COLOR);
 C3D_TexEnvFunc(env,C3D_Both,GPU_MODULATE);
 C3D_Mtx room=lens;
 // Homogeneous camera-space vertices store a scaled inverse depth as W.
 for(int r=0;r<4;r++)room.r[r].w/=RESCUE_W;
 C3D_FVUnifSet(GPU_VERTEX_SHADER,uUnpack,1.f/RESCUE_UV,1.f/RESCUE_UV,1.f/255,1);
 rescuePart(3,0,&room);
 C3D_TexEnvScale(env,C3D_RGB,GPU_TEVSCALE_2);
 env=C3D_GetTexEnv(1);
 C3D_TexEnvSrc(env,C3D_RGB,GPU_PREVIOUS,GPU_CONSTANT,GPU_PREVIOUS);
 C3D_TexEnvFunc(env,C3D_RGB,GPU_ADD);
 C3D_TexEnvColor(env,0xff000000u|0x010101u*RESCUE_AMBIENT);
 C3D_FVUnifSet(GPU_VERTEX_SHADER,uUnpack,1.f/RESCUE_S,1.f/RESCUE_UV,1.f/255,1);
 rescuePart(2,2,&lens);
 for(int side=0;side<2;side++){
  C3D_Mtx local,combined;
  Mtx_Identity(&local);
  for(int r=0;r<3;r++)for(int c=0;c<4;c++)local.r[r].c[3-c]=rescueRigid[tick][side][4*r+c];
  Mtx_Multiply(&combined,&lens,&local);
  rescuePart(side,1,&combined);
 }
}
#endif
