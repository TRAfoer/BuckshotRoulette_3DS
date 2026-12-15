// Host-side monitor check. Use the same compiler flags as monitor_win.c.
#include "game.h"
#include <assert.h>
typedef uint16_t u16;
typedef struct {int w,h;const u16 *rows;const unsigned *pixels;} Sprite;
#include "text_glyph.h"
typedef struct {void *data;unsigned size;} C3D_Tex;
static u16 pixels[64*256],snapshot[64*256];
static void C3D_TexFlush(C3D_Tex *t){assert(t->data==pixels&&t->size==sizeof pixels);}
static unsigned morton3(unsigned i){return (i&1)|((i&2)<<1)|((i&4)<<2);}
static struct {
 unsigned count;
 struct {unsigned role,tex;} draw[1];
 C3D_Tex tex[1];
 bool cached;Counter counter;char user[7];
} scene,*extra=&scene;
#include "display_ui.h"

static int ink(int left,int top,int right,int bottom){
 int count=0;
 for(int y=top;y<bottom;y++)for(int x=left;x<right;x++){
  unsigned i=((y>>3)*32+(x>>3))*64+morton3(x)+2*morton3(y);
  count+=pixels[i]==DISPLAY_LABEL;
 }
 return count;
}
static void checkLocale(int language){
 // Load a fresh monitor just as a new game does after a menu change.
 scene.cached=false;
 Game g={.language=language,.screen=COUNTER,.now=LCD_BOOT};
 updateDisplay(&g);
 int left=ink(0,0,106,20),right=ink(150,0,256,20);
 assert(left&&right&&ink(0,0,256,64)==left+right);
 strcpy(g.name,"WWWWWW");updateDisplay(&g);
 assert(ink(0,0,106,20)==left&&ink(150,0,256,20)>right);

 g.screen=ACT;g.resolved=true;g.event.shell=GP_LIVE;g.event.killed=true;
 g.action=(PlayAction){.kind=PLAY_ACTION_SHOT,.actor=GP_PLAYER,.target=GP_DEALER};
 g.now=impact(&g)+BATCH_WIN;
 updateDisplay(&g);
 int winner=ink(10,10,248,53);
 assert(winner&&winner==ink(0,0,256,64));
 memcpy(snapshot,pixels,sizeof pixels);
 strcpy(g.name,"I");updateDisplay(&g);
 assert(ink(10,10,248,53)&&memcmp(snapshot,pixels,sizeof pixels));

 g.mode=1;g.screen=PAYOUT;
 assert(play_payout_begin(&g.payout,true,g.now,0,100000));
 g.now+=309;updateDisplay(&g);
 int question=ink(10,10,248,53);
 assert(question&&question==ink(0,0,256,64));
 if(strchr(TR(&g,DOUBLE),'\n'))assert(ink(10,10,248,31)&&ink(10,32,248,53));
 g.now+=90;assert(play_payout_accept(&g.payout,false,g.now));
 updateDisplay(&g);assert(!ink(0,0,256,64));
}
int main(void){
 Game init;setup(&init,1);update(&init,(Input){0,-1,-1},1,0);
 play_session_destroy(init.session);
 scene.count=1;scene.draw[0].role=8;scene.tex[0]=(C3D_Tex){pixels,sizeof pixels};
 for(int i=0;i<LANG_COUNT;i++)checkLocale(i);
 // Deliberately constrain a long two-line caption to exercise the last
 // fallback and prove neither line can overwrite neighbouring indicators.
 memset(pixels,0,sizeof pixels);
 monitorTranslation(scene.tex,(PanelBox){12,4,48,28},1,"WWWWWWWWWWWW\nIIIIIIIIIIII");
 int a=ink(12,4,48,16),b=ink(12,16,48,28);
 assert(a&&b&&ink(0,0,256,64)==a+b);
 puts("All monitor locales, name plates, winner, offer and overflow OK");
}
