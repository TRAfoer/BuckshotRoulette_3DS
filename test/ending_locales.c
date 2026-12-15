// Run the production typewriter, five statistics and TextFire through a bounded LCD.
#include "game.h"
#include <assert.h>
typedef struct {int w,h;const unsigned short *rows;const unsigned *px;} Sprite;
#include "text_glyph.h"
typedef struct {int x,y,w,h,pivotX,pivotY;const unsigned short *rows;} EndPrint;
#include "monitor.h"
#include "ending_assets.h"
static unsigned char ink[240][320];
static unsigned overlayAlpha;
static void pix(int x,int y,unsigned c){
 assert((unsigned)x<320&&(unsigned)y<240&&c>0&&c<=0xffffff);
 ink[y][x]=1;
}
static void sprite(const Sprite *s,int x,int y){(void)s;(void)x;(void)y;}
#define focusSprite sprite
#include "ending.h"
static unsigned area(int left,int right,int y,int bottom){
 unsigned n=0;
 for(;y<bottom;y++)for(int x=left;x<right;x++)n+=ink[y][x];
 return n;
}
int main(void){
 (void)setup;(void)update;(void)payoutControls;
 for(int i=0;i<LANG_COUNT;i++)for(int mode=0;mode<2;mode++){
  Game g={.screen=ENDING,.language=i,.mode=mode,.name="WWWWWW"};
  assert(play_payout_begin(&g.payout,mode,0,0,100000));
  for(int tick=-1;tick<635;tick++){
   memset(ink,0,sizeof ink);
   g.now=CAR_LABELS+tick;
   endStats(&g);
   if(tick<0){assert(!area(0,320,0,240));continue;}
   assert(area(0,320,12,55)>0);
   if(tick<END_PROMPT_AT)assert(!area(0,320,210,240));
   if(tick>=500){
    for(int j=0;j<5;j++){
     int y=endingRowY[j];
     assert(area(28,250,y+3,y+16)>15&&area(270,320,y+3,y+16)>2);
    }
    assert(area(0,320,142,175)>12);
   }
  }
  assert(area(0,320,210,240)>25);
 }
 puts("Ending, rows, totals and exit prompt OK in both modes, 17 languages");
}
