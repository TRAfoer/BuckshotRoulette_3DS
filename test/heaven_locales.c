// Host check against the five packed masks and their authored quads.
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
enum {LANG_COUNT=17};
typedef struct {int language;} Game;
#include "lang_text.h"
typedef uint16_t u16;
typedef struct {int w,h;const u16 *rows;const unsigned *pixels;} Sprite;
#include "text_glyph.h"
typedef struct {int16_t pos[4],uv[2];uint8_t color[4];} Vertex;
typedef struct {uint32_t role,tex,n;} ExtraGroup;
typedef struct {u16 *data;unsigned size;u16 width,height;} C3D_Tex;
typedef struct {
 Vertex *vbo;
 C3D_Tex tex[28];
 ExtraGroup draw[80];
 unsigned count;
 bool cached;
} SceneExtra;
static unsigned textures,quads;
static unsigned morton3(unsigned i){return (i&1)|((i&2)<<1)|((i&4)<<2);}
static void C3D_TexFlush(C3D_Tex *t){assert(t->data);textures++;}
static void GSPGPU_FlushDataCache(Vertex *v,unsigned n){assert(v&&n==6*sizeof *v);quads++;}
#include "heaven_labels.h"

static unsigned ink(const C3D_Tex *t,int left,int right){
 unsigned count=0;
 for(int y=0;y<t->height;y++)for(int x=left;x<right;x++){
  unsigned i=((y>>3)*(t->width>>3)+(x>>3))*64+morton3(x)+2*morton3(y);
  assert(t->data[i]<=1);count+=t->data[i];
 }
 return count;
}
int main(void){
 FILE *f=fopen("romfs/heaven.bin","rb");
 uint32_t head[4];
 assert(f&&fread(head,4,4,f)==4&&!memcmp(head,"EXT5",4)&&head[1]<=28&&head[2]<=80);
 SceneExtra scene={.count=head[2]};
 for(unsigned i=0;i<head[1];i++){
  C3D_Tex *t=scene.tex+i;
  assert(fread(&t->width,2,1,f)==1&&fread(&t->height,2,1,f)==1);
  t->size=2*t->width*t->height;
  t->data=malloc(t->size);
  assert(t->data&&fread(t->data,t->size,1,f)==1);
 }
 assert(fread(scene.draw,sizeof(ExtraGroup),scene.count,f)==scene.count);
 scene.vbo=malloc(head[3]*sizeof(Vertex));
 assert(scene.vbo&&fread(scene.vbo,sizeof(Vertex),head[3],f)==head[3]);
 fclose(f);
 Vertex source[5][6];unsigned base[5]={0},map[5]={0},start=0;
 for(unsigned i=0;i<scene.count;i++){
  ExtraGroup b=scene.draw[i];
  if(b.role>=10){
   unsigned j=b.role-10;assert(j<5&&b.n==6&&b.tex<head[1]);
   base[j]=start;map[j]=b.tex;memcpy(source[j],scene.vbo+start,sizeof source[j]);
  }
  start+=b.n;
 }
 assert(start==head[3]);
 // A malformed mask must never cause an out-of-bounds texture write.
 C3D_Tex bad=scene.tex[map[0]];
 bad.width/=2;
 heavenLabel(&(Game){LANG_ZHS},10,&bad,scene.vbo+base[0]);
 assert(!textures&&!quads);
 for(int language=0;language<LANG_COUNT;language++){
  Game g={language};
  scene.cached=false;textures=quads=0;
  heavenLabels(&g,&scene);heavenLabels(&g,&scene);
  assert(textures==(language==LANG_EN?0:5)&&quads==textures);
  for(int j=0;j<5;j++){
   Vertex *q=scene.vbo+base[j];C3D_Tex *t=scene.tex+map[j];
   if(language==LANG_EN){assert(!memcmp(q,source[j],sizeof source[j]));continue;}
   for(int k=0;k<6;k++){
    Vertex reference=source[j][k];
    reference.pos[0]=q[k].pos[0];
    assert(!memcmp(q+k,&reference,sizeof reference));
   }
   assert(q[0].pos[0]==-q[1].pos[0]&&q[1].pos[0]>0);
   assert(q[1].pos[0]<=(j?124*64*4/5:360*64));
   assert(ink(t,0,t->width)>50&&ink(t,t->width/4,t->width*3/4));
   if(j==2||j==4){
    assert(q[1].pos[0]>scene.vbo[base[j-1]+1].pos[0]);
    assert(ink(t,0,8)&&ink(t,t->width-8,t->width));
   }
  }
 }
 for(unsigned i=0;i<head[1];i++)free(scene.tex[i].data);
 free(scene.vbo);
 puts("Heaven title, retry, exit and focus masks fit all 17 locales. English preserved.");
}
