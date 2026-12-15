#include "game.h"
#include "build/monitor.h"
#include <assert.h>
typedef struct {int w,h;const unsigned short *rows;const unsigned *px;} Sprite;
#include "text_glyph.h"

// Exercise the real monitor masks with a bounded lower-LCD pixel sink. The
// test font records extents, so glyph pixels cannot hide a charge-mask error.
enum { WHITE=0xffffff };
static unsigned raster[240][320];
static int writes;
static struct { int x,y,face,width; const char *text; } label[2];
static void printLine(int x,int y,int face,const char *s,unsigned color){
 assert(color==WHITE&&(face==0||face==1||face==5));
 int side=x<160?GP_DEALER:GP_PLAYER;
 assert(!label[side].text);
 label[side].text=s;label[side].x=x;label[side].y=y;
 label[side].face=face;label[side].width=span(face,s);
 assert(x>=0&&x+label[side].width+1<=320&&y>=222&&y+(face==1?15:12)<=238);
 int at=x;
 while(*s){
  TextGlyph glyphInfo=nextGlyph(face,&s);
  for(int j=0;j<glyphInfo.h;j++){
   unsigned mask=glyphInfo.rows[j];
   if(!mask)continue;
   assert(y+j+1<=238&&at+32-__builtin_clz(mask)<(side==GP_DEALER?160:320));
  }
  at+=glyphInfo.w;
 }
 assert(at==x+label[side].width);
}
static void pix(int x,int y,unsigned color){
 assert(x>=0&&x<320&&y>=222&&y<=238);
 raster[y][x]=color?color:1u;
 writes++;
}
#include "lower_health.h"

static uint64_t render(Game *g){
 unsigned char before[sizeof *g];
 memcpy(before,g,sizeof *g);
 memset(raster,0,sizeof raster);memset(label,0,sizeof label);writes=0;
 const uint64_t key=lowerHealthKey(g);
 drawLowerHealth(g);
 assert(!memcmp(before,g,sizeof *g));
 assert(!!key==lowerHealthVisible(g));
 assert(!!key==!!(writes||label[0].text||label[1].text));
 return key;
}
static int countInk(int side){
 int count=0,x0=side==GP_DEALER?0:160;
 for(int y=222;y<=238;y++)for(int x=x0;x<x0+160;x++)count+=raster[y][x]>1;
 return count;
}
static void verifyRow(int side,unsigned n,bool final){
 const bool left=side==GP_DEALER;
 assert(label[side].text&&n<=6);
 int edge=left?label[side].x+label[side].width+5:label[side].x-5;
 int total=0;
 for(unsigned j=0;j<n;j++){
  int x0=left?edge:edge-10;
  assert(x0>=(left?0:160)&&x0+10<(left?160:320));
  const unsigned char (*a)[20]=final&&j<2?panel_broken:panel_charge;
  for(int y=0;y<16;y++)for(int x=0;x<10;x++){
   unsigned sum=a[y*2][x*2]+a[y*2][x*2+1]+a[y*2+1][x*2]+a[y*2+1][x*2+1];
   bool on=sum>=4*48-2;
   assert((raster[222+y][x0+x]>1)==on);
   total+=on;
   if(on)assert(raster[223+y][x0+x+1]);
  }
  edge+=left?11:-11;
 }
 assert(countInk(side)==total);
}
static void tableStates(void){
 Game g={.screen=CHOICE,.now=108,.name="MWWMWM"};
 g.view.health[0]=g.view.health[1]=4;
 for(int s=MENU;s<=ERROR_VIEW;s++){
  g.screen=(Screen)s;g.view.load_index=1;
  bool live=s==LOAD||(s>=CASE_OPEN&&s<=DONOR);
  assert(!!render(&g)==live);
  if(live){verifyRow(GP_PLAYER,4,false);verifyRow(GP_DEALER,4,false);}
  g.paused=true;assert(!render(&g));g.paused=false;
 }
 g.screen=LOAD;g.returning=true;assert(!render(&g));
 g.returning=false;g.view.load_index=0;assert(!render(&g));
 g.screen=CHECK_CUFF;g.clearingCuffs=true;assert(!render(&g));
 g.screen=CASE_OPEN;g.previous=INDICATOR;g.clearingCuffs=false;
 for(g.now=0;g.now<TABLE_SLIDE_TICKS;g.now++)assert(!render(&g));
 g.screen=COUNTER;g.now=LCD_BOOT-1;assert(!render(&g));
 ++g.now;assert(render(&g)&&!writes);
 g.now=LCD_CHARGE-1;assert(render(&g)&&!writes);
 ++g.now;assert(render(&g));verifyRow(GP_DEALER,4,false);verifyRow(GP_PLAYER,4,false);
}
static void namesAndCharges(void){
 Game g={.screen=CHOICE,.name="MMMMMM"};
 for(int language=0;language<LANG_COUNT;language++){
  g.language=language;
  for(int final=0;final<=1;final++){
   g.view.major_round=final?2:0;
   for(unsigned p=0;p<=6;p++)for(unsigned d=0;d<=6;d++){
    g.view.health[0]=p;g.view.health[1]=d;
    uint64_t key=render(&g);assert(key);
    verifyRow(GP_DEALER,d,final);verifyRow(GP_PLAYER,p,final);
    assert(!strcmp(label[GP_DEALER].text,TR((&g),DEALER)));
    assert(!strcmp(label[GP_PLAYER].text,g.name));
    assert(render(&g)==key);
   }
  }
 }
 uint64_t key=render(&g);
 g.mode=1;assert(key!=render(&g));verifyRow(GP_PLAYER,6,false);
 key=render(&g);g.name[0]=0;assert(render(&g)!=key);
 assert(!strcmp(label[GP_PLAYER].text,TR((&g),YOU)));
 key=render(&g);g.language=LANG_ZHS;assert(render(&g)!=key);
 assert(!strcmp(label[GP_PLAYER].text,TR((&g),YOU)));
}
static void timing(void){
 Game g={.screen=ACT,.resolved=true,.action={.kind=PLAY_ACTION_SHOT,.actor=GP_PLAYER,.target=GP_DEALER}};
 g.event.shell=GP_LIVE;
 g.view.health[0]=g.priorHealth[0]=3;
 g.view.health[1]=1;g.priorHealth[1]=2;
 unsigned cue=counterAt(&g);
 g.now=cue-1;uint64_t before=render(&g);verifyRow(GP_DEALER,2,false);
 g.now=cue;counterTick(&g,1);uint64_t hit=render(&g);
 assert(hit!=before);verifyRow(GP_DEALER,1,false);
 g.now+=17;assert(hit==render(&g));
 g.now++;assert(hit!=render(&g));verifyRow(GP_DEALER,0,false);
 g.now+=18;assert(hit==render(&g));
 g.view.major_round=2;g.view.wire_cut[1]=g.event.wire_cut_now[1]=true;
 g.now=cue-1;assert(render(&g));verifyRow(GP_DEALER,2,true);
 for(unsigned t=0;t<=19;t++){
  g.now=cue+t;assert(render(&g));
  assert(!label[GP_DEALER].text);
  assert(!!countInk(GP_DEALER)==faultPulse(t,true));
  verifyRow(GP_PLAYER,3,true);
 }
 g.event.killed=true;g.now=impact(&g)+BATCH_OFF;
 assert(render(&g)&&countInk(0)&&countInk(1));g.now+=3;assert(!render(&g));
 g.view.major_round=0;g.now=impact(&g)+BATCH_WIN;assert(!render(&g));
 g=(Game){.screen=ACT,.resolved=true,.action={.kind=PLAY_ACTION_ITEM,.actor=GP_PLAYER,.effect=GP_CIGARETTES}};
 g.priorHealth[0]=2;g.view.health[0]=3;
 g.now=counterAt(&g)-1;before=render(&g);verifyRow(GP_PLAYER,2,false);
 ++g.now;assert(before!=render(&g));verifyRow(GP_PLAYER,3,false);
 g.screen=CHOICE;g.view.health[0]=1;g.flickerAt[0]=UINT32_MAX-10;
 g.now=7;assert(render(&g));verifyRow(GP_PLAYER,0,false);
 g.now=25;assert(render(&g));verifyRow(GP_PLAYER,1,false);
}
int main(void){
 (void)setup;(void)update;
 tableStates();namesAndCharges();timing();
 puts("Lower health row, signatures, masks, phases, timing and cache keys OK");
 return 0;
}
