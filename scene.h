#pragma once
#include <3ds.h>
#include <citro3d.h>
#ifdef STEREO_TEST
#include "test/measured.h"
#endif
#include <math.h>
#include "walk.h"
#include "mesh.h"
#include "route.h"
#include "motion.h"
#include "game.h"
#include "bridge/director.h"
static CameraLink cameraLink;
#include "banks.h"
#define TRANSFER (GX_TRANSFER_IN_FORMAT(GX_TRANSFER_FMT_RGBA8) | GX_TRANSFER_OUT_FORMAT(GX_TRANSFER_FMT_RGB8) | GX_TRANSFER_SCALING(GX_TRANSFER_SCALE_NO))
typedef struct {Camera cam;u32 first,count;} Pose;
typedef struct {u32 tex,flags,actor,count,start;} Batch;
typedef struct {s16 pos[4],uv[2];u8 color[4];} Vertex;
_Static_assert(sizeof(Vertex)==16 && sizeof(Pose)==32 && sizeof(Batch)==20,"route ABI");
#include "pan_edges.h"
static Pose *rail;
static Batch *batch;
static C3D_Tex images[TEXTURES],surface;
static bool resident[TEXTURES];
static C3D_RenderTarget *scene,*display;
static Vertex *vtx,*quad;
static u16 *idx;
static C3D_Mtx proj;
static int uProj,uUnpack,uShadow;
static C3D_Tex contactMap;
static C3D_RenderTarget *contactTarget;
static bool contactAllocated,casting;
static void opacity(unsigned amount){
 C3D_TexEnv *e=C3D_GetTexEnv(1);
 C3D_TexEnvColor(e,(amount<<24)|0x00ffffff);
 C3D_AlphaBlend(GPU_BLEND_ADD,GPU_BLEND_ADD,amount<255?GPU_SRC_ALPHA:GPU_ONE,
   amount<255?GPU_ONE_MINUS_SRC_ALPHA:GPU_ZERO,GPU_ONE,GPU_ZERO);
}
static bool initializedSurface;
static int activeBank=-1;
static u32 sceneBytes,peakBytes;
#include "performers.h"
#include "items.h"
#include "extra.h"
static bool prepareGeometry(void){
 Mtx_PerspTilt(&proj,vfov*((float)M_PI/180.f),400.f/240.f,nearClip,farClip,false);
 quad=linearAlloc(8*sizeof(Vertex)+sizeof panEdges);
 if(!quad)return false;
 for(int i=0;i<4;i++)quad[i]=(Vertex){{(i&1)?1:-1,(i&2)?1:-1,0,1},{(i&1)?480:0,(i&2)?400:0},{255,255,255,255}};
 for(int i=0;i<4;i++){quad[4+i]=quad[i];quad[4+i].uv[1]=(i&2)?320:0;}
 memcpy(quad+8,panEdges,sizeof panEdges);
 GSPGPU_FlushDataCache(quad,8*sizeof(Vertex)+sizeof panEdges);
 return true;
}
typedef struct {
 Pose *rail;
 Batch *batch;
 Vertex *vtx;
 u16 *idx;
} Room;
static Room rooms[BANKS];
#include "build/arrival_light.h"
static void shadeBackWall(Vertex *vertices,bool table){
 const unsigned short *wall=backWall[table];
 for(unsigned i=0;i<sizeof backWall[0]/sizeof *wall;i++)
  memset(vertices[wall[i]].color,0,3);
}
static bool geometry(FILE *f,const struct BankSpec *s,Room *r){
 r->rail=malloc(s->poses*sizeof(Pose));
 r->batch=malloc(s->batches*sizeof(Batch));
 r->vtx=linearAlloc(s->vertices*sizeof(Vertex));
 r->idx=linearAlloc(s->indices*2);
 if(!r->rail||!r->batch||!r->vtx||!r->idx||fseek(f,s->offset,SEEK_SET)||
    fread(r->rail,sizeof(Pose),s->poses,f)!=s->poses||
    fread(r->batch,sizeof(Batch),s->batches,f)!=s->batches||
    fread(r->vtx,sizeof(Vertex),s->vertices,f)!=s->vertices||
    fread(r->idx,2,s->indices,f)!=s->indices)return false;
 for(u32 i=0;i<s->poses;i++)
  if(r->rail[i].first>=s->batches||!r->rail[i].count||r->rail[i].count>s->batches-r->rail[i].first)return false;
 if(s==bankSpec+BANK_TABLE){
  const Pose *pad=r->rail+(CAM_PAD-s->first);
  if(pad->first+pad->count!=r->rail[CAM_DONOR-s->first].first)return false;
 }
 for(u32 i=0;i<s->batches;i++){
  Batch b=r->batch[i];
  if(((b.flags&64)&&(!(b.flags>>8)||(b.flags>>8)>=b.count||(b.flags>>8)%6))||b.tex>=TEXTURES||b.actor>=NUM_MODELS||!b.count||b.count%3||b.start%2||
     b.start>=s->indices||b.count>s->indices-b.start)return false;
 }
 for(u32 i=0;i<s->indices;i++)if(r->idx[i]>=s->vertices)return false;
 if(s==bankSpec+BANK_TABLE||s==bankSpec+BANK_APPROACH)
  shadeBackWall(r->vtx,s==bankSpec+BANK_TABLE);
 GSPGPU_FlushDataCache(r->vtx,s->vertices*sizeof(Vertex));
 GSPGPU_FlushDataCache(r->idx,s->indices*2);
 return true;
}
static bool readMaps(FILE *f,unsigned mask){
 u32 pos=0;
 for(int i=0;i<TEXTURES;i++){
  struct MapSpec m=maps[i];
  if(!(m.mask&mask)||resident[i])continue;
  if(m.offset!=pos&&fseek(f,m.offset,SEEK_SET))return false;
  C3D_Tex *tex=images+i;
  if(!C3D_TexInit(tex,m.width,m.height,m.rgba?GPU_RGBA4:GPU_RGB565))return false;
  resident[i]=true;
  if(tex->size!=2*m.width*m.height||fread(tex->data,1,tex->size,f)!=tex->size)return false;
  pos=m.offset+tex->size;
  C3D_TexSetFilter(tex,GPU_NEAREST,GPU_NEAREST);C3D_TexFlush(tex);
 }
 return true;
}
#include "stream.h"
static int bankFor(const Game *g){
 if(g->screen==MENU||g->screen==FADE||g->screen==HEAVEN)return BANK_MENU;
 if(g->screen==RESCUE)return BANK_BATH;
 if(g->screen==ENDING)return BANK_CAR;
 if(g->screen!=ENTRY)return BANK_TABLE;
 return g->entrance.phase==PLAY_ENTRANCE_BATHROOM||g->entrance.phase==PLAY_ENTRANCE_EXIT
     ?BANK_BATH:BANK_APPROACH;
}
