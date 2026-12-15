#pragma once
#include "touch.h"
typedef struct {int w,h;const unsigned short *rows;const unsigned *px;} Sprite;
#include "text_glyph.h"
#include "heaven_labels.h"
#include "display_ui.h"
static inline void pix(int x,int y,unsigned c){
 if((unsigned)x<(unsigned)width&&(unsigned)y<240)overlayPixel(x,y,c);
}
// Traverse from top to bottom. Each black pixel is written into a later
// row, so the source artwork always wins at shared pixels. This reuses
// the current tiled layer, opacity and draw call, with no extra texture.
static void spritePass(const Sprite *s,int cx,int cy,int offset){
 int x=cx-s->w/2,y=cy-s->h/2;
 for(int j=0;j<s->h;j++){
  const unsigned short *r=&s->rows[j*3];
  const unsigned *p=s->px+r[2];
  for(int k=r[0];k<r[1];k++,p++)if(*p){
   if(offset)pix(x+k+offset,y+j+offset,0);
   pix(x+k,y+j,*p>>8);
  }
 }
}
static void sprite(const Sprite *s,int cx,int cy){
 spritePass(s,cx,cy,0);
}
static void focusSprite(const Sprite *s,int cx,int cy){
 spritePass(s,cx,cy,s->w<=25?1:2);
}
static void inkRun(int x,int y,int face,const char *s,unsigned color,int w,int fit,unsigned visible){
 int at=0;
 while(*s&&*s!='\n'&&visible--){
  TextGlyph v=nextGlyph(face,&s);
  for(int i=0;i<v.h;i++){
   unsigned m=v.rows[i];
   while(m){
    int j=__builtin_ctz(m);m&=m-1;
    int p=at+j;
    pix(x+(w==fit?p:p*fit/w),y+i,color);
   }
  }
  at+=v.w;
 }
}
static void printLine(int x,int y,int face,const char *s,unsigned color){
 int offset=face==2||face==3?2:1;
 inkRun(x+offset,y+offset,face,s,0,0,0,~0u);
 inkRun(x,y,face,s,color,0,0,~0u);
}
static void drawFit(int center,int y,int face,const char *s,unsigned color,int maxW){
 int w=span(face,s);
 if(!w||maxW<=0)return;
 int fit=w<maxW?w:maxW,off=face==2||face==3?2:1;
 int x=center-fit/2;
 inkRun(x+off,y+off,face,s,0,w,fit,~0u);
 inkRun(x,y,face,s,color,w,fit,~0u);
}
enum {WHITE=0xffffff,HALF=0x808080};
static void caption(int center,int y,int face,const char *s,unsigned color){
 while(s&&*s){
  int f=face;
  while(f>0&&f<=3&&span(f,s)>width-4)f--;
  if(!f&&span(f,s)>width-4)f=5;
  drawFit(center,y,f,s,color,width-4);
  y+=f==2?20:f==1?16:13;
  s=strchr(s,'\n');if(s)s++;
 }
}
// Keep authored line breaks. If the translation only provides a single
// long line, replace the space nearest its midpoint. The reveal clock
// still advances by one character for the replaced space.
static const char *twoLines(char *buf,size_t size,const char *s,int face,int limit){
 if(strchr(s,'\n'))return s;
 int full=span(face,s);
 if(full<=limit||strlen(s)>=size)return s;
 int w=0,best=full;const char *split=NULL;
 for(const char *p=s;*p;){
  if(*p==' '&&abs(full-2*w)<best){best=abs(full-2*w);split=p;}
  w+=nextGlyph(face,&p).w;
 }
 if(!split)return s;
 memcpy(buf,s,strlen(s)+1);buf[split-s]='\n';return buf;
}
static int lineWidth(int face,const char *s){
 int w=span(face,s);
 const char *next=strchr(s,'\n');
 if(next){int other=span(face,next+1);if(other>w)w=other;}
 return w;
}
#include "menu.h"
#include "ending.h"
static void pillPrompt(const Game *g){
 overlayAlpha=pillOpacity(g);
 caption(160,40,2,TR(g,CONSUME),WHITE);
 caption(160,78,1,TR(g,IMPAIR),WHITE);
 drawFit(90,152,2,TR(g,YES),WHITE,82);
 drawFit(232,152,2,TR(g,NO),WHITE,82);
 overlayAlpha=255;
 if(g->pillStage==1&&g->now-g->pillTime>=96){
  const char *label=g->focus?TR(g,NO):TR(g,YES);
  focusSprite(span(2,label)>36?&ui_wide:&ui_square,g->focus?232:90,162);
 }
}
#include "signature.h"
#include "signature3d.h"
static void signatureCursor(const short *v,const short *q,int part,int duration){
 char marker[2]={SIGN_MARKER_CHAR,0};
 int x=v[0]+(q[0]-v[0])*part/duration;
 int y=v[1]+(q[1]-v[1])*part/duration;
 printLine(x-span(0,marker)/2,y-6,0,marker,SIGN_MARKER_RGB);
}
static void drawSpeech(const Speech *d,int language){
 const int room=WIDE_RIGHT-WIDE_LEFT-6;
 int face=language>=LANG_ZHS&&language<=LANG_KO?1:5;
 char buf[sizeof d->text];
 const char *text=twoLines(buf,sizeof buf,d->text,face,room);
 if(face==1&&lineWidth(face,text)>room)face=0;
 bool wide=d->wide||lineWidth(face,text)>TEXT_RIGHT-TEXT_LEFT-6;
 int l=wide?WIDE_LEFT:TEXT_LEFT,r=wide?WIDE_RIGHT:TEXT_RIGHT;
 for(int y=TEXT_TOP;y<TEXT_BOTTOM;y++)for(int x=l;x<r;x++)pix(x,y,0);
 int dy=face==1?15:face==0?12:11;
 int y=TEXT_Y-(strchr(text,'\n')?dy:(dy+1)/2);
 unsigned visible=d->shown;
 for(const char *s=text;*s&&visible;){
  int w=span(face,s),fit=w<r-l-6?w:r-l-6;
  if(w)inkRun(200-fit/2,y,face,s,WHITE,w,fit,visible);
  const char *next=strchr(s,'\n');
  if(!next)return;
  unsigned skip=textCount(s)-textCount(next+1);
  if(visible<=skip)return;
  visible-=skip;s=next+1;y+=dy;
 }
}
static void upperPanel(const Game *g){
 if(g->paused){
  if(!g->exitFade)return;
  char msg[128];
  beginLayer(true);snprintf(msg,sizeof msg,TR(g,HOLD_TO_EXIT),"SELECT");overlayAlpha=g->exitFade*255/EXIT_FADE;
  printLine(EXIT_X,EXIT_Y,5,msg,WHITE);
 }else if(showEntryMarker(g)){
  beginLayer(true);
  unsigned remaining=36-(g->now-g->focusSince);
  if(remaining<12)overlayAlpha=remaining*255/12;
  focusSprite(g->focus?&ui_small:&ui_pills,focusUpperX,focusUpperY);
 }else if(g->screen==SIGN&&g->waiver.phase>=PLAY_WAIVER_PICKUP&&g->waiver.phase<=PLAY_WAIVER_RETURN){
  return; // Already part of the 3D scene for this eye.
 }else{
  Speech d=speechAt(g);
  if(!d.shown)return;
  beginLayer(true);drawSpeech(&d,g->language);
 }
 composite();
}
#include "lower_health.h"
static void originalDesk(const Game *g){
 if(g->screen==AIM||g->screen==RAISE){
  const char *names[]={TR(g,DEALER),TR(g,YOU)};
  for(int i=0;i<2;i++){
   int f=span(3,names[i])>93?2:3;
   drawFit(160,30+80*i+(f==2?4:0),f,names[i],WHITE,93);
  }
  focusSprite(&ui_wide,160,g->aim==GP_DEALER?43:123);
  return;
 }
 bool donor=g->screen==DONOR,grant=g->screen==GRANT;
 if(!grant&&!donor&&g->screen!=CHOICE)return;
 if(grant&&g->delivery!=HOLDING){
  if(g->delivery==WAIT_INTAKE)focusSprite(&ui_take,160,120);
  return;
 }
 int j=g->focus-(donor||grant?0:1);
 int item=0;
 if(j>=0){
  int x=slotCenter[donor][j][0],y=slotCenter[donor][j][1];
  item=grant?g->grant.item:g->view.inventory[donor][j];
  focusSprite(&ui_square,x,y);
  if(!item)return;
 }else focusSprite(&ui_square,160,61);
 int y=donor?10:174;
 caption(160,y,1,gameText[g->language][itemTitle[item]],WHITE);
 char buf[160];
 const char *desc=twoLines(buf,sizeof buf,gameText[g->language][itemDetail[item]],0,316);
 caption(160,y+19,0,desc,WHITE);
}
static bool hasControls(const Game *g){
 if(g->paused||g->screen==ERROR_VIEW)return false;
 if(g->noticeUntil>g->now)return true;
 switch(g->screen){
 case ENTRY:
  if(g->pillStage)return pillOpacity(g)>0;
  return lowerScene(g);
 case SIGN:return lowerScene(g);
 case CHOICE:return choiceReady(g);
 case PRIZE:return age(g)>=PRIZE_READY;
 case PAYOUT:return g->mode&&play_payout_view(&g->payout,g->now).input_ready;
 case DONOR:return donorReady(g);
 case MENU:case FADE:case ENDING:case GRANT:case RAISE:case AIM:return true;
 default:return false;
 }
}
static void lowerPanel(const Game *g,unsigned opacity,bool controls,uint64_t health){
 // During automatic actions the table moves but the same footer often
 // lasts several seconds. Keep its existing tiled texture until it changes.
 static uint64_t cachedHealth;
 if(!controls&&health&&cachedHealth==health){
  width=320;layer=&hud;transferLayer(false,false);return;
 }
 cachedHealth=controls?0:health;
 beginLayer(false);overlayAlpha=opacity;
 if(controls)switch(g->screen){
 case MENU:case FADE:menuLabels(g);break;
 case ENTRY:
  if(g->pillStage)pillPrompt(g);
  else if(g->entrance.phase==PLAY_ENTRANCE_BATHROOM){
   if(pillsAvailable(g)&&g->focus)focusSprite(&ui_backroom,entryPillX(),entryPillY());
   else focusSprite(&ui_door,entryDoorX(g),entryDoorY(g));
  }else focusSprite(&ui_door,BACKROOM_X,BACKROOM_Y);
  break;
 case SIGN:{
  const PlayWaiverFlow *w=&g->waiver;
  if(w->phase==PLAY_WAIVER_READY){focusSprite(&ui_square3,SIGN_X,SIGN_Y);break;}
  if(signatureMarker(w,g->now)){
   const short *p=displayMarker[w->length];
   signatureCursor(p,p,0,1);
  }
  for(unsigned j=0;j<w->length&&j<6;j++){
   char letter[2]={(char)(w->name[j]-32),0};
   printLine(displayLetters[j][0]-4,displayLetters[j][1]-6,0,letter,SIGN_MARKER_RGB);
  }
  if(w->phase==PLAY_WAIVER_EDIT){
   focusSprite(&ui_key,signKeys[w->focus][0],signKeys[w->focus][1]);
  }
  break;}
 case PRIZE:
  if(lidReady(g)){
   focusSprite(&ui_square,160,146);
  }else if(g->latchMask!=3){
   for(int i=0;i<2;i++)if(!(g->latchMask&(1u<<i)))
    focusSprite(i==g->focus?&ui_square:&ui_small,latchX(i),190);
  }
  break;
 case PAYOUT:payoutControls(g);break;
 case ENDING:endStats(g);break;
 default:if(onTable(g))originalDesk(g);break;
 }
 if(controls&&g->now<g->noticeUntil){
  int x=160,y=120;
  if(g->screen==SIGN){x=signKeys[g->waiver.focus][0];y=signKeys[g->waiver.focus][1];}
  else if(g->screen==GRANT||g->screen==DONOR||(g->screen==CHOICE&&g->focus)){
   int k=g->focus-(g->screen==CHOICE);
   x=slotCenter[g->screen==DONOR][k][0];y=slotCenter[g->screen==DONOR][k][1];
  }
  focusSprite(&ui_invalid,x,y);
 }
 if(health)drawLowerHealth(g);
 composite();
}
// Diagnostics are sent to the host, never drawn over either LCD.
static void showFault(int code){
 char msg[64];int n=snprintf(msg,sizeof msg,"R24 fault %d\n",code);
 if(n>0&&n<(int)sizeof msg)svcOutputDebugString(msg,n);
}
