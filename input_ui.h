#pragma once
#include "bottle_track.h"
#include "build/signkeys.h"
#include "build/menu_layout.h"
#include "build/nds_layout.h"
#include "play_waiver_assets.h"
static int machineKey(int x,int y){
 if((unsigned)x>=320||(unsigned)y>=240)return -1;
 // 320x240 touch coordinates to WAV1 subpixels (256x192, four fractional bits).
 int sx=(x*64+2)/5,sy=(y*64+2)/5;
 for(int i=0;i<28;i++)for(int t=0;t<keyRanges[i][1];t++)
  if(play_waiver_point_triangle(keyMesh[keyRanges[i][0]+t],sx,sy))return i;
 return -1;
}
static int machineMove(int i,int k){
 int d=k&LEFT?0:k&RIGHT?1:k&UP?2:k&DOWN?3:4;
 return d==4?i:keyNeighbor[i][d];
}
#include "build/entry_layout.h"
enum { YES_X=103, NO_X=217, PAYOUT_Y=48 };
// Use one layout for object projections, original selectors and touch.
// A solo door stays centred when the bottle is absent or already taken.
static inline bool pairedEntry(const Game *g){
 return pillsAvailable(g)&&g->entrance.phase==PLAY_ENTRANCE_BATHROOM;
}
static inline int entryDoorX(const Game *g){return pairedEntry(g)?222:160;}
static inline int entryDoorY(const Game *g){return pairedEntry(g)?112:120;}
static inline int entryPillX(void){return 78;}
static inline int entryPillY(void){return 140;}
static inline bool tapDoor(const Game *g,Input in){
 return abs(in.x-entryDoorX(g))<=49&&abs(in.y-entryDoorY(g))<=88;
}
static inline bool tapBottle(Input in){
 return abs(in.x-entryPillX())<=28&&abs(in.y-entryPillY())<=49;
}
static inline bool entryHit(Input in,int x,int y,int radius){
 return abs(in.x-x)<=radius&&abs(in.y-y)<=radius;
}
enum { VOLUME_UP, VOLUME_DOWN, MUSIC_TOGGLE, OPTIONS_BACK, OPTIONS_LANGUAGE };
enum { LANG_ROWS=(LANG_COUNT+1)/2, LANG_DY=22, LANG_TOP=7 };
static inline int languageHit(Input in){
 if(in.x<0||in.x>=320||in.y<LANG_TOP)return -1;
 if(in.y>=208&&in.y<238&&in.x>=75&&in.x<245)return LANG_COUNT;
 int row=(in.y-LANG_TOP)/LANG_DY;
 int idx=row+(in.x>=160?LANG_ROWS:0);
 return row<LANG_ROWS&&idx<LANG_COUNT?idx:-1;
}
static inline bool inMenuButton(Input in,const short *box){
 return in.x>=box[0]&&in.y>=box[1]&&in.x<box[2]&&in.y<box[3];
}
static inline int optionHit(Input in){
 if(in.x>=69&&in.x<251&&in.y>=14&&in.y<49)return OPTIONS_LANGUAGE;
 for(int j=VOLUME_UP;j<=OPTIONS_BACK;j++)if(inMenuButton(in,optionZones[j]))return j;
 return -1;
}
// The source AnimationPlayer pauses on mute. Save a phase while frozen and
// a phase offset while playing, so switching away or resuming never snaps.
static inline unsigned vinylPhase(const Game *g){
 return g->muted?g->vinylTicks:(g->now+g->vinylTicks)%VINYL_PERIOD;
}
static void mainMenu(Game *g,Input in){
 int k=in.key;
 bool ok=(k&(ACCEPT|START))!=0;
 if(g->page==CREDITS){
  bool done=g->now-g->menuSince>=CREDIT_END;
  if(done||inMenuButton(in,creditZone)||(in.x>=215&&in.y>=220)||ok||(k&BACK)){
   g->page=FRONT;g->focus=2;
   if(!done)g->fx=PA_SFX_BUTTON_PRESS3;
  }
  return;
 }
 if(g->page==LANGUAGES){
  int hit=languageHit(in),old=g->focus;
  if(k&BACK){g->page=OPTIONS;g->focus=OPTIONS_LANGUAGE;g->fx=PA_SFX_BUTTON_PRESS3;return;}
  if(hit>=0){g->focus=hit;ok=true;}
  else{
   int col=old>=LANG_ROWS&&old!=LANG_COUNT?LANG_ROWS:0;
   int last=col?LANG_COUNT-1:LANG_ROWS-1;
   if(k&UP)g->focus=old==LANG_COUNT?LANG_ROWS-1:old==col?LANG_COUNT:old-1;
   else if(k&DOWN)g->focus=old==LANG_COUNT?0:old==last?LANG_COUNT:old+1;
   else if((k&(LEFT|RIGHT))&&old!=LANG_COUNT)
    g->focus=col?old-LANG_ROWS:old+LANG_ROWS<LANG_COUNT?old+LANG_ROWS:LANG_COUNT-1;
  }
  if(ok){
   if(g->focus<LANG_COUNT)g->language=g->focus;
   g->page=OPTIONS;g->focus=OPTIONS_LANGUAGE;g->fx=PA_SFX_BUTTON_PRESS3;
  }else if(g->focus!=old)g->fx=PA_SFX_BUTTON_HOVER;
  return;
 }
 if(g->page==OPTIONS){
  int hit=optionHit(in),old=g->focus;
  if(g->language!=LANG_EN&&in.x>=76&&in.x<244&&in.y>=198&&in.y<222)hit=OPTIONS_BACK;
  // At most one action per scan, even if the stylus and D-pad coincide.
  if(k&BACK){g->focus=OPTIONS_BACK;ok=true;}
  else if(k&ERASE){
   g->lessons=0;g->fx=PA_SFX_BUTTON_PRESS3;
   return;
  }
  else if(hit>=0){g->focus=hit;ok=true;}
  else if((k&(LEFT|RIGHT))==LEFT){g->focus=VOLUME_DOWN;ok=true;}
  else if((k&(LEFT|RIGHT))==RIGHT){g->focus=VOLUME_UP;ok=true;}
  else{
   if(k&UP)g->focus=(g->focus+4)%5;
   if(k&DOWN)g->focus=(g->focus+1)%5;
  }
  if(old!=g->focus)g->fx=PA_SFX_BUTTON_HOVER;
  if(!ok)return;
  g->fx=PA_SFX_BUTTON_PRESS3;
  switch(g->focus){
  case VOLUME_UP:if(g->volume<10)g->volume++;break;
  case VOLUME_DOWN:if(g->volume>0)g->volume--;break;
  case MUSIC_TOGGLE:
   g->vinylTicks=g->muted?(VINYL_PERIOD+g->vinylTicks-g->now%VINYL_PERIOD)%VINYL_PERIOD:vinylPhase(g);
   g->muted=!g->muted;
   break;
  case OPTIONS_LANGUAGE:g->page=LANGUAGES;g->focus=g->language;break;
  case OPTIONS_BACK:g->page=FRONT;g->focus=1;break;
  }
  return;
 }
 int old=g->focus;
 if(k&UP)g->focus=(g->focus+3)%4;
 if(k&DOWN)g->focus=(g->focus+1)%4;
 // Godot resolves overlapping Control edges in reverse sibling order.
 for(int j=3;j>=0;j--){
  const short *zone=frontZones[j];
  bool translated=g->language!=LANG_EN&&abs(in.x-160)<=104&&in.y>=zone[1]&&in.y<zone[3];
  if(translated||inMenuButton(in,zone)){g->focus=j;ok=true;break;}
 }
 if(old!=g->focus)g->fx=PA_SFX_BUTTON_HOVER;
 if(!ok)return;
 g->fx=PA_SFX_BUTTON_PRESS3;
 if(g->focus==3){g->quit=true;return;}
 if(g->focus){g->page=g->focus;g->focus=0;g->menuSince=g->now;return;}
 g->mode=0;g->fx=PA_SFX_BUTTON_START_MAIN;
 play_menu_start_begin(&g->fade,g->mode,g->now,0);jump(g,FADE);
}
static bool bathroomSelect(Game *g,Input in,unsigned entropy){
 PlayEntranceFlow *e=&g->entrance;
 if(e->phase!=PLAY_ENTRANCE_BATHROOM||e->queued)return false;
 int k=in.key,x=in.x,y=in.y;
 if(g->pillStage==2){
  if(g->now-g->pillChosen<BOTTLE_RESET)return true;
  unsigned chosen=g->pillChosen;
  if(!g->focus){
   g->mode=1;
   enter(g,entropy);
   if(g->screen==ERROR_VIEW)return true;
  }
  g->pillChosen=chosen;e->origin=chosen+BOTTLE_RESET;
  g->pillStage=3;g->focus=0;
  return true;
 }
 if(g->pillStage==3){
  if(g->now-e->origin<BOTTLE_ENABLE)return true;
  g->pillStage=0;
 }
 if(g->pillStage==1){
  unsigned elapsed=g->now-g->pillTime;
  if(elapsed>=36&&!g->choiceStarted){
   g->choiceStarted=true;g->fx=PA_SFX_PILL_CHOICE_AUDIO;
  }
  if(elapsed<96)return true;
  if(k&LEFT)g->focus=0;
  if(k&RIGHT)g->focus=1;
  bool tap=x>=46&&x<=274&&y>=128&&y<=193&&abs(x-160)>24;
  if(tap)g->focus=x>160;
  if(k&BACK)g->focus=1;
  if(tap||(k&(BACK|ACCEPT))){g->pillStage=2;g->pillChosen=g->now;g->fx=PA_SFX_PILL_SELECT1;}
  return true;
 }
 if(!pillsAvailable(g))return false;
 if(k&(LEFT|DOWN)){g->focus=1;return true;}
 if((k&UP)&&g->focus){g->focus=0;return true;}
 if((k&RIGHT)&&g->focus){g->focus=0;return true;}
 if((lowerScene(g)&&tapBottle(in))||(g->focus&&(k&ACCEPT))){
  g->pillStage=1;g->pillTime=g->now;g->choiceStarted=false;g->focus=1;g->fx=PA_SFX_PILL_GRAB2;return true;
 }
 return false;
}
