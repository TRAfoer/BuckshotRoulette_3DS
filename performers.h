#pragma once
// Geometry stays resident. A few original lamp and material tracks update vertex colors and UVs.
#include "item_light.h"
#include "draw_ranges.h"
#include "stock_detail.h"
#include "stock_action.h"
// Reject only complete meshes outside a clip plane. Both cameras operate on
// the same object transforms. The touch view can see either player's props.
static inline bool boxVisible(const C3D_Mtx *clip,const float *a){
 for(int axis=0;axis<2;axis++)for(int sign=-1;sign<=1;sign+=2){
  float best=clip->r[3].w+sign*clip->r[axis].w;
  for(int j=0;j<3;j++){
   float d=clip->r[3].c[3-j]+sign*clip->r[axis].c[3-j];
   best+=d*a[j]+fabsf(d)*a[j+3];
  }
  if(best<-.01f)return false;
 }
 return true;
}
typedef struct {u32 first,n;} ArtSpan;
typedef struct {u32 tex,start,count; float scale;} ArtPart;
typedef struct {u32 mesh;float m[12];} ArtCommand;
_Static_assert(sizeof(ArtCommand)==52&&sizeof(ArtPart)==16,"actor ABI");
static struct {
 C3D_Tex tex[ART_MAPS];
 unsigned loaded;
 ArtPart part[ART_SURFACES];
 ArtSpan mesh[ART_MESHES],frame[ART_FRAMES];
 ArtCommand *cmd;
 Vertex *vbo;
} art;
static void freePerformance(void){
 while(art.loaded)C3D_TexDelete(&art.tex[--art.loaded]);
 if(art.vbo)linearFree(art.vbo);
 free(art.cmd);art.cmd=NULL;art.vbo=NULL;
}
// The original stock geometry occupies one contiguous, isolated region
// of AC10. Replace only that region with the two indexed detail levels.
// Other animation and item-light offsets are unchanged.
_Static_assert((unsigned)STOCK_END<=ART_VERTS&&STOCK_BASE+STOCK_UNIQUE<=STOCK_END,"stock vertices");
_Static_assert(STOCK_BYTES<=(STOCK_END-STOCK_BASE)*sizeof(Vertex),"stock capacity");
// AC10 part offsets are in vertices. Use the high bit only after validating
// the file to identify an index range in the resident stock buffer.
#define ART_INDEXED (1u<<31)
static const u16 *stockIndices(void){
 return (const u16 *)((const u8 *)(art.vbo+STOCK_BASE)+STOCK_INDEX_OFF);
}
static bool readGeometry(FILE *fp){
 if(fread(art.vbo,sizeof(Vertex),STOCK_BASE,fp)!=STOCK_BASE||
    fseek(fp,(STOCK_END-STOCK_BASE)*sizeof(Vertex),SEEK_CUR)||
    fread(art.vbo+STOCK_END,sizeof(Vertex),ART_VERTS-STOCK_END,fp)!=ART_VERTS-STOCK_END||
    fgetc(fp)!=EOF)return false;
 FILE *f=fopen("romfs:/stock.bin","rb");
 if(!f)return false;
 bool ok=fread(art.vbo+STOCK_BASE,1,STOCK_BYTES,f)==STOCK_BYTES&&fgetc(f)==EOF;
 fclose(f);
 if(!ok)return false;
 for(unsigned i=0;i<sizeof stockBounds/sizeof *stockBounds;i++){
  ArtSpan a=art.mesh[STOCK_MESH+i];
  if(a.first<STOCK_PART||a.first+a.n>STOCK_PART+sizeof stockRange[0]/sizeof stockRange[0][0])return false;
 }
 for(unsigned i=0;i<9;i++){
  ArtSpan f=art.frame[stockTakes[i].first];
  if(f.first>ART_COMMANDS||f.n>ART_COMMANDS-f.first)return false;
  for(unsigned j=0;j<f.n;j++){
   ArtCommand *cmd=art.cmd+f.first+j;
   if(cmd->mesh-STOCK_MESH>=sizeof stockBounds/sizeof *stockBounds)return false;
   ArtSpan a=art.mesh[cmd->mesh];
   unsigned count=0;
   for(unsigned k=0;k<a.n;k++){
    unsigned part=a.first+k-STOCK_PART;
    count+=stockRange[0][part].count+stockRange[1][part].count;
   }
   // Empty child nodes (e.g. the insert inside a closed box) need no
   // model transform, extent test or draw submission on any pass.
   if(!count)cmd->mesh=0;
  }
 }
 const u16 *ix=stockIndices();
 for(unsigned i=0;i<(STOCK_BYTES-STOCK_INDEX_OFF)/2;i++)
  if(ix[i]<STOCK_BASE||ix[i]>=STOCK_BASE+STOCK_UNIQUE)return false;
 return true;
}
static bool readPerformance(FILE *fp){
 char tag[4];
 if(fread(tag,1,4,fp)!=4||memcmp(tag,"AC10",4))return false;
 for(int i=0;i<ART_MAPS;i++){
  u16 sz[2];C3D_Tex *t=art.tex+i;
  if(fread(sz,2,2,fp)!=2||!C3D_TexInit(t,sz[0],sz[1],GPU_RGBA5551))return false;
  ++art.loaded;
  if(fread(t->data,t->size,1,fp)!=1)return false;
  C3D_TexSetFilter(t,GPU_NEAREST,GPU_NEAREST);
  C3D_TexSetWrap(t,GPU_REPEAT,GPU_REPEAT);C3D_TexFlush(t);
 }
 art.cmd=malloc(ART_COMMANDS*sizeof(ArtCommand));
 art.vbo=linearAlloc(ART_VERTS*sizeof(Vertex));
 if(!art.cmd||!art.vbo||fread(art.part,sizeof art.part,1,fp)!=1||
    fread(art.mesh,sizeof art.mesh,1,fp)!=1||fread(art.frame,sizeof art.frame,1,fp)!=1||
    fread(art.cmd,sizeof(ArtCommand),ART_COMMANDS,fp)!=ART_COMMANDS||
    !readGeometry(fp))return false;
 for(int i=0;i<ART_SURFACES;i++){
  ArtPart p=art.part[i];
  if(p.tex>=ART_MAPS||p.start>ART_VERTS||p.count>ART_VERTS-p.start||p.count%3)return false;
 }
 for(int i=0;i<ART_MESHES;i++)if(art.mesh[i].first>ART_SURFACES||art.mesh[i].n>ART_SURFACES-art.mesh[i].first)return false;
 for(int i=0;i<ART_FRAMES;i++)if(art.frame[i].first>ART_COMMANDS||art.frame[i].n>ART_COMMANDS-art.frame[i].first)return false;
 for(int i=0;i<ART_COMMANDS;i++)if(art.cmd[i].mesh>=ART_MESHES)return false;
 // Preserve the authored vertex offsets, lights and shadow silhouettes.
 // These inner surfaces never reach either gameplay camera. Mark them
 // with an unused texture ID so only the colour pass skips them.
 for(unsigned j=0;j<sizeof stockActionHidden/sizeof *stockActionHidden;j++){
  unsigned index=stockActionHidden[j];
  if(index>=ART_SURFACES)return false;
  art.part[index].tex=ART_MAPS;
 }
 // Point intact handheld frames and cans at the same rounded profiles.
 // Independently animated tabs, inner contents and broken parts stay put.
 for(unsigned i=0;i<sizeof roundParts/sizeof *roundParts;i++){
  unsigned part=roundParts[i].part,first=roundParts[i].start,n=roundParts[i].count;
  if(part>=ART_SURFACES||(first&1)||!n||n%3||first+n>(STOCK_BYTES-STOCK_INDEX_OFF)/2)return false;
  art.part[part].start=ART_INDEXED|first;
  art.part[part].count=n;
  art.part[part].scale=roundParts[i].scale;
 }
 initItemLights(art.vbo);
 GSPGPU_FlushDataCache(art.vbo,ART_VERTS*sizeof(Vertex));
 return true;
}
static bool loadPerformance(void){
 FILE *fp=fopen("romfs:/performance.bin","rb");
 if(!fp)return false;
 bool ok=readPerformance(fp);fclose(fp);
 if(!ok)freePerformance();
 return ok;
}
typedef struct {ArtSpan a,b;} ArtPose;
typedef struct {ArtPose dealer,prop;} Performance;
static ArtPose sampleTake(Take take,unsigned ticks){
 if(!take.n)return (ArtPose){0};
 unsigned j=ticks/2;
 if(j>=take.n)j=take.n-1;
 unsigned k=j+((ticks&1)&&j+1<take.n);
 return (ArtPose){art.frame[take.first+j],art.frame[take.first+k]};
}
static Performance perform(Acting a){
 if(a.hidden||activeBank!=BANK_TABLE)return (Performance){0};
 lightItemTake(art.vbo,a.actor.take,a.actor.t);
 lightItemTake(art.vbo,a.prop.take,a.prop.t);
 return (Performance){.dealer=sampleTake(a.actor.take,a.actor.t),.prop=sampleTake(a.prop.take,a.prop.t)};
}
static void sampleTransform(C3D_Mtx *m,ArtPose pose,unsigned i){
 const ArtCommand *a=art.cmd+pose.a.first+i,*b=a;
 // Preserve discrete swaps of meshes and visibility keys.
 if(pose.b.first!=pose.a.first&&i<pose.b.n&&art.cmd[pose.b.first+i].mesh==a->mesh)
  b=art.cmd+pose.b.first+i;
 Mtx_Identity(m);
 for(int k=0;k<12;k++)m->r[k/4].c[3-k%4]=(a->m[k]+b->m[k])*.5f;
}
// Keep one art buffer binding while consecutive inventory instances draw.
static void beginArt(void){
 C3D_BufInfo *bi=C3D_GetBufInfo();BufInfo_Init(bi);
 BufInfo_Add(bi,art.vbo,sizeof(Vertex),3,0x210);
 if(!casting){
 C3D_DepthTest(true,GPU_GEQUAL,GPU_WRITE_ALL);
 C3D_AlphaTest(true,GPU_GREATER,0);
 C3D_AlphaBlend(GPU_BLEND_ADD,GPU_BLEND_ADD,GPU_ONE,GPU_ZERO,GPU_ONE,GPU_ZERO);
 }
}
static inline ArtPart partAt(unsigned index,int detail){
 ArtPart s=art.part[index];
 if(detail>=0){
  struct StockRange r=stockRange[detail][index-STOCK_PART];
  s.start=ART_INDEXED|r.start;s.count=r.count;s.scale=r.scale;
 }
 return s;
}
static void drawArt(const Performance *p,const C3D_Mtx *vp,float gain,int detail){
 if(!casting)C3D_TexEnvColor(C3D_GetTexEnv(1),0xff000000|0x010101*(u32)(gain*255+.5f));
 for(int layer=0;layer<2;layer++){
  ArtPose pose=layer?p->prop:p->dealer;
  for(unsigned j=0;j<pose.a.n;j++){
   u32 mesh=art.cmd[pose.a.first+j].mesh;if(!mesh)continue;
   C3D_Mtx m,clip;sampleTransform(&m,pose,j);
   Mtx_Multiply(&clip,vp,&m);
   const float *bounds=detail<0?meshBounds[mesh]:stockBounds[mesh-STOCK_MESH];
   if(!boxVisible(&clip,bounds))continue;
   C3D_FVUnifMtx4x4(GPU_VERTEX_SHADER,uProj,&clip);
   ArtSpan parts=art.mesh[mesh];
   for(unsigned k=0;k<parts.n;k++){
    ArtPart s=partAt(parts.first+k,detail);
    if(!s.count||(!casting&&s.tex==ART_MAPS))continue;
    // Casters use only vertex positions. Adjacent materials can share
    // a single submission if the position unpacking and transform agree.
    if(casting){
     while(k+1<parts.n){
      ArtPart next=partAt(parts.first+k+1,detail);
      if(next.start!=s.start+s.count||next.scale!=s.scale)break;
      s.count+=next.count;k++;
     }
    }else C3D_TexBind(0,&art.tex[s.tex]);
    C3D_FVUnifSet(GPU_VERTEX_SHADER,uUnpack,s.scale,1.f/2048,casting?0.f:1.f/255,1.f);
    if(s.start&ART_INDEXED)C3D_DrawElements(GPU_TRIANGLES,s.count,C3D_UNSIGNED_SHORT,stockIndices()+(s.start&~ART_INDEXED));
    else C3D_DrawArrays(GPU_TRIANGLES,s.start,s.count);
   }
  }
 }
}

static void drawPerformance(const Performance *p,const C3D_Mtx *vp,float gain){
 if(!p->dealer.a.n&&!p->prop.a.n)return;
 beginArt();
 drawArt(p,vp,gain,-1);
}
