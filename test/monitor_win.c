// Render the real 256 x 64 monitor texture into host memory, including
// its tiled layout, display cache, batch result and campaign payout.
#include "game.h"
#include <assert.h>
typedef uint16_t u16;
typedef struct {int w,h;const u16 *rows;const unsigned *pixels;} Sprite;
#include "text_glyph.h"
typedef struct {void *data;unsigned size;} C3D_Tex;
static unsigned flushes;
static void C3D_TexFlush(C3D_Tex *t){assert(t->size==32768);flushes++;}
static unsigned morton3(unsigned i){return (i&1)|((i&2)<<1)|((i&4)<<2);}
static struct {
 unsigned count;
 struct {unsigned role,tex;} draw[1];
 C3D_Tex tex[1];
 bool cached;Counter counter;char user[7];
} scene,*extra=&scene;
#include "display_ui.h"

static u16 texture[64*256],earlier[64*256];
static void render(Game *g,const char *name){
 snprintf(g->name,sizeof g->name,"%s",name);
 unsigned count=flushes;
 updateDisplay(g);
 assert(flushes>count);
 if(g->screen!=PAYOUT){updateDisplay(g);assert(flushes==count+1);}
}
static void printLabels(void){
 for(int y=0;y<64;y++)for(int x=0;x<256;x++){
  unsigned index=((y>>3)*32+(x>>3))*64+morton3(x)+2*morton3(y);
  putchar(texture[index]==DISPLAY_LABEL?'1':'0');
 }
 putchar('\n');
}
int main(int argc,char **argv){
 Game g;setup(&g,1);update(&g,(Input){0,-1,-1},1,0);
 scene.count=1;scene.draw[0].role=8;scene.tex[0]=(C3D_Tex){texture,sizeof texture};
 g.screen=ACT;g.resolved=true;g.event.shell=GP_LIVE;g.event.killed=true;
 g.action=(PlayAction){.kind=PLAY_ACTION_SHOT,.actor=GP_PLAYER,.target=GP_DEALER};
 g.now=g.origin+impact(&g)+BATCH_WIN;
 assert(counterState(&g).winner);
 render(&g,"A");memcpy(earlier,texture,sizeof texture);
 render(&g,"WWWWWW");assert(memcmp(earlier,texture,sizeof texture));
 assert(play_payout_begin(&g.payout,false,g.now,0,100));
 for(int j=1;j<argc;j++){
  g.screen=ACT;scene.cached=false;render(&g,argv[j]);
  memcpy(earlier,texture,sizeof texture);
  printLabels();
  g.screen=PAYOUT;render(&g,argv[j]);assert(memcmp(earlier,texture,sizeof texture));
  Game idle={.screen=COUNTER,.now=LCD_BOOT};
  render(&idle,argv[j]);printLabels();
 }
 play_session_destroy(g.session);
}
