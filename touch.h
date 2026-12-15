#pragma once
// Tiled RGBA overlay. Alpha is zero where the second camera remains visible.
static inline unsigned morton3(unsigned i){
 return (i&1)|((i&2)<<1)|((i&4)<<2);
}
static int width;
static unsigned overlayAlpha;
static C3D_Tex *layer;
static inline void overlayPixel(int x,int y,u32 rgb){
 unsigned s=239-y,t=512-width+x;
 unsigned i=((t>>3)*32+(s>>3))*64+morton3(s)+2*morton3(t);
 ((u32*)layer->data)[i]=(rgb<<8)|overlayAlpha;
}
static void beginLayer(bool top){
 overlayAlpha=255;width=top?400:320;layer=top?&upperHud:&hud;
 memset((u32*)layer->data+256*(512-width),0,256*width*4);
}
// Reuse the original top overlay on the second eye. Paper text and
// the machine cursor use their own world transform inside scenePass.
static unsigned topOverlay;
static void transferLayer(bool add,bool changed){
 if(width==400&&eyeSign<=0)topOverlay=add?2:1;
 if(changed&&eyeSign<=0)GSPGPU_FlushDataCache((u32*)layer->data+256*(512-width),256*width*4);
 C3D_SetViewport(0,0,240,width);
 C3D_Mtx id;Mtx_Identity(&id);
 C3D_FVUnifMtx4x4(GPU_VERTEX_SHADER,uProj,&id);
 C3D_FVUnifSet(GPU_VERTEX_SHADER,uUnpack,1,1.f/512,1.f/255,1);
 C3D_BufInfo *bi=C3D_GetBufInfo();
 BufInfo_Init(bi);BufInfo_Add(bi,quad+(width==320?4:0),sizeof(Vertex),3,0x210);
 for(int i=0;i<6;i++)C3D_TexEnvInit(C3D_GetTexEnv(i));
 C3D_TexEnvSrc(C3D_GetTexEnv(0),C3D_Both,GPU_TEXTURE0,GPU_PRIMARY_COLOR,GPU_PRIMARY_COLOR);
 C3D_TexBind(0,layer);
 C3D_DepthTest(false,GPU_ALWAYS,GPU_WRITE_COLOR);
 C3D_AlphaTest(true,GPU_GREATER,0);
 C3D_AlphaBlend(GPU_BLEND_ADD,GPU_BLEND_ADD,GPU_SRC_ALPHA,add?GPU_ONE:GPU_ONE_MINUS_SRC_ALPHA,GPU_ONE,GPU_ZERO);
 C3D_DrawArrays(GPU_TRIANGLE_STRIP,0,4);
}
static void compositeMode(bool add){transferLayer(add,true);}
static void composite(void){compositeMode(false);}
#include "build/finish_tiles.h"
// The original plane is additive, on the player camera. Composite before
// gradePass so both the material and its background share the same bands.
static bool finishLayer(const Game *g){
 if(!g->slowActive||g->paused||g->screen!=ACT)return false;
 unsigned t=g->now-g->slowAt;
 if(t<10||t>=130)return false;
 unsigned i=t<15?0:t<20?1:t<25?2:3;
 unsigned opacity=((130-t)*255+60)/120;
 beginLayer(true);
 u32 *out=(u32*)layer->data+256*(512-400);
 for(unsigned j=finishOffsets[i];j<finishOffsets[i+1];j++){
  u32 v=finishTiles[j],rgb=v>>17;
  unsigned r=rgb&31,green=rgb>>5&31,b=rgb>>10;
  out[v&0x1ffff]=(r<<27)|(green<<19)|(b<<11)|opacity;
 }
 compositeMode(true);
 return true;
}
