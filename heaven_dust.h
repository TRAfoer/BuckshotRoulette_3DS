#pragma once
#include "build/heaven_dust.h"

// One 30 Hz emission cycle is split across the original 1,000 particles.
// Respawn only expired slices. Each slice has a clock-derived seed so a
// skipped display frame or a second eye cannot change the visible field.
enum { HV_FX_LIMIT=240 };
typedef struct { float p[3],v[3]; } HeavenMote;
typedef struct {
 HeavenMote motes[HV_FX_COUNT];
 unsigned generation[HV_FX_FPS],origin,visible;
} HeavenCloud;

static inline unsigned heavenNoise(unsigned *seed){
 unsigned s=*seed;
 s^=s<<13;s^=s>>17;s^=s<<5;
 return *seed=s;
}
static void heavenEmit(HeavenCloud *cloud,unsigned lo,unsigned hi,unsigned birth){
 unsigned seed=0x9e3779b9u^(0x85ebca6bu*(birth+1));
 if(!seed)seed=1;
 for(unsigned j=lo;j<hi;j++){
  HeavenMote *m=cloud->motes+j;
  float p[3];
  for(int k=0;k<3;k++)p[k]=hvFxBox[k]*((heavenNoise(&seed)>>8)*(1.f/8388608.f)-1.f);
  unsigned key=heavenNoise(&seed);
  const float *a=hvFxAngle[key&127],*b=hvFxAngle[(key>>7)&127];
  float dx=a[1]*b[1],dy=a[0],dz=a[1]*b[0];
  for(int r=0;r<3;r++){
   const float *w=hvFxWorld[r];
   m->p[r]=w[0]*p[0]+w[1]*p[1]+w[2]*p[2]+w[3];
   m->v[r]=hvFxSpeed*(w[0]*dx+w[1]*dy+w[2]*dz);
  }
 }
}

// Use a six-vertex sphere LOD for the original black SphereMesh. Positions
// are in view space so both off-axis projections can share one submission.
static void heavenDustFrame(HeavenCloud *cloud,Vertex *vertices,const C3D_Mtx *view,unsigned tick){
 unsigned frame=tick/2,slot=frame%HV_FX_FPS;
 cloud->visible=0;
 for(unsigned i=0;i<HV_FX_FPS;i++){
  unsigned elapsed=slot>=i?slot-i:slot+HV_FX_FPS-i;
  if(elapsed>frame)continue;
  unsigned birth=frame-elapsed;
  unsigned lo=i*HV_FX_COUNT/HV_FX_FPS,hi=(i+1)*HV_FX_COUNT/HV_FX_FPS;
  if(cloud->generation[i]!=birth+1){
   heavenEmit(cloud,lo,hi,birth);
   cloud->generation[i]=birth+1;
  }
  float t=elapsed*(1.f/HV_FX_FPS),fall=hvFxFall*t*t;
  for(unsigned j=lo;j<hi;j++){
   const HeavenMote *m=cloud->motes+j;
   float x=m->p[0]+m->v[0]*t+fall,y=m->p[1]+m->v[1]*t,z=m->p[2]+m->v[2]*t;
   if(y<-.4f)continue;
   #define HV_DOT(i) (view->r[i].x*x+view->r[i].y*y+view->r[i].z*z+view->r[i].w)
   float d=-HV_DOT(2);
   // Below half a pixel or too close for the fixed 6.25 stereo plane.
   if(d<2.45f||d>37.3f)continue;
   float u=HV_DOT(0);
   if(fabsf(u)>d*1.09f+.14f)continue;
   float v=HV_DOT(1);
   if(fabsf(v)>d*.644f+.06f)continue;
   #undef HV_DOT
   if(cloud->visible==HV_FX_LIMIT)return;
   Vertex *out=vertices+(cloud->visible++)*6;
   short sx=(short)(u*512),sy=(short)(v*512),sz=(short)(-d*512);
   for(unsigned k=0;k<6;k++){
    out[k].pos[0]=sx;out[k].pos[1]=sy;out[k].pos[2]=sz;
    out[k].pos[k>>1]+=k&1?-HV_FX_RADIUS:HV_FX_RADIUS;
   }
  }
 }
}

#ifdef __3DS__
typedef struct { Vertex v[6*HV_FX_LIMIT];u16 ix[24*HV_FX_LIMIT]; } HeavenDustMesh;
static HeavenCloud *heavenCloud;
static HeavenDustMesh *heavenParticles;
static void freeHeavenDust(void){
 if(heavenParticles)linearFree(heavenParticles);
 free(heavenCloud);
 heavenParticles=NULL;heavenCloud=NULL;
}
static bool initHeavenDust(void){
 if(heavenParticles)return true;
 heavenCloud=calloc(1,sizeof *heavenCloud);
 heavenParticles=linearAlloc(sizeof *heavenParticles);
 if(!heavenCloud||!heavenParticles){freeHeavenDust();return false;}
 memset(heavenParticles,0,sizeof *heavenParticles);
 static const u8 face[24]={0,2,4,2,1,4,1,3,4,3,0,4,2,0,5,1,2,5,3,1,5,0,3,5};
 for(unsigned i=0;i<6*HV_FX_LIMIT;i++){
  heavenParticles->v[i].pos[3]=1;
  heavenParticles->v[i].color[3]=255;
 }
 for(unsigned i=0;i<HV_FX_LIMIT;i++)for(unsigned k=0;k<24;k++)
  heavenParticles->ix[i*24+k]=(u16)(i*6+face[k]);
 GSPGPU_FlushDataCache(heavenParticles,sizeof *heavenParticles);
 return true;
}
static void drawHeavenDust(const Game *g,const C3D_Mtx *view,const C3D_Mtx *projection){
 if(g->heavenPhase&&age(g)>=HV_FX_END)return;
 if(eyeSign<=0){
  if(!g->heavenPhase)heavenCloud->origin=g->origin;
  heavenDustFrame(heavenCloud,heavenParticles->v,view,g->now-heavenCloud->origin);
  if(heavenCloud->visible)
   GSPGPU_FlushDataCache(heavenParticles->v,heavenCloud->visible*6*sizeof(Vertex));
 }
 if(!heavenCloud->visible)return;
 C3D_FVUnifMtx4x4(GPU_VERTEX_SHADER,uProj,projection);
 C3D_FVUnifSet(GPU_VERTEX_SHADER,uUnpack,1.f/512,1,1.f/255,0);
 C3D_BufInfo *bi=C3D_GetBufInfo();BufInfo_Init(bi);
 BufInfo_Add(bi,heavenParticles->v,sizeof(Vertex),3,0x210);
 C3D_AlphaTest(false,GPU_ALWAYS,0);
 C3D_DepthTest(true,GPU_GEQUAL,GPU_WRITE_ALL);
 C3D_AlphaBlend(GPU_BLEND_ADD,GPU_BLEND_ADD,GPU_ONE,GPU_ZERO,GPU_ONE,GPU_ZERO);
 for(int i=0;i<6;i++)C3D_TexEnvInit(C3D_GetTexEnv(i));
 C3D_TexEnv *e=C3D_GetTexEnv(0);
 C3D_TexEnvSrc(e,C3D_Both,GPU_PRIMARY_COLOR,GPU_PRIMARY_COLOR,GPU_PRIMARY_COLOR);
 C3D_TexEnvFunc(e,C3D_Both,GPU_REPLACE);
 C3D_DrawElements(GPU_TRIANGLES,24*heavenCloud->visible,C3D_UNSIGNED_SHORT,heavenParticles->ix);
}
#endif
