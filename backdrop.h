#pragma once
#include "build/backdrop_keys.h"

// AnimationPlayer speed_scale is .65. Keep the fractional period and the
// short first segment instead of restarting on a rounded number of frames.
static inline float backdropOffset(unsigned tick){
 float phase=(tick*backdropStep)*0x1p-32f;
 if(phase<backdropBend)return backdropTravel[1]*phase/backdropBend;
 return backdropTravel[1]+(backdropTravel[2]-backdropTravel[1])*
        ((phase-backdropBend)/(1.f-backdropBend));
}

#ifdef __3DS__
static Vertex *roadside;
static C3D_Tex roadsideAtlas;
enum { ROADSIDE_BUFFER=BACKDROP_VERTICES*sizeof(Vertex)+BACKDROP_INDICES*sizeof(u16) };
_Static_assert(ROADSIDE_BUFFER+sizeof backdropTexture==BACKDROP_LINEAR_BYTES,"backdrop budget");

static bool initBackdrop(void){
 if(roadside)return true;
 roadside=linearAlloc(ROADSIDE_BUFFER);
 if(!roadside)return false;
 if(!C3D_TexInit(&roadsideAtlas,128,64,GPU_RGBA5551)){
  linearFree(roadside);roadside=NULL;return false;
 }
 memcpy(roadsideAtlas.data,backdropTexture,sizeof backdropTexture);
 C3D_TexSetFilter(&roadsideAtlas,GPU_NEAREST,GPU_NEAREST);
 C3D_TexSetWrap(&roadsideAtlas,GPU_CLAMP_TO_EDGE,GPU_CLAMP_TO_EDGE);
 C3D_TexFlush(&roadsideAtlas);
 return true;
}

static void freeBackdrop(void){
 if(!roadside)return;
 C3D_TexDelete(&roadsideAtlas);
 linearFree(roadside);roadside=NULL;
}

// Called once per upper frame, after the car. The vehicle depth buffer
// clips the roadside. Its albedo and tint use the same TEV scale 4.
static void drawBackdrop(const C3D_Mtx *vp,unsigned tick){
 if(!roadside)return;
 float offset=backdropOffset(tick);
 const u16 *range=backdropRanges[(unsigned)offset];
 int shift=(int)(offset*1024.f+.5f);
 for(unsigned i=0;i<range[1];i++){
  const struct BackdropPoint *p=&backdropMesh[range[0]+i];
  int x=p->x*8+shift;
  Vertex *v=roadside+i;
  *v=(Vertex){{x,p->y,p->z,1},{p->u,p->v},{0,0,0,255}};
  if(x<=-16384||x>=16384)continue;
  unsigned d=x+16384,j=d>>10,t=d&1023;
  const u8 (*tint)[3]=backdropTint[p->curve];
  for(unsigned c=0;c<3;c++)
   v->color[c]=(tint[j][c]*(1024-t)+tint[j+1][c]*t+512)>>10;
 }
 u16 *indices=(u16 *)(roadside+BACKDROP_VERTICES);
 for(unsigned i=0;i<range[3];i++)indices[i]=backdropFaces[range[2]+i]-range[0];
 GSPGPU_FlushDataCache(roadside,ROADSIDE_BUFFER);
 C3D_BufInfo *bi=C3D_GetBufInfo();
 BufInfo_Init(bi);BufInfo_Add(bi,roadside,sizeof(Vertex),3,0x210);
 C3D_Mtx model,clip;Mtx_Identity(&model);
 for(unsigned r=0;r<3;r++)model.r[r].w=backdropLamp[r];
 Mtx_Multiply(&clip,vp,&model);
 C3D_FVUnifMtx4x4(GPU_VERTEX_SHADER,uProj,&clip);
 C3D_TexBind(0,&roadsideAtlas);
 C3D_DrawElements(GPU_TRIANGLES,range[3],C3D_UNSIGNED_SHORT,indices);
}
#endif
