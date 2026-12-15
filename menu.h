#pragma once
#include "build/menu_assets.h"
#include "credits_lang.h"

static void drawRecord(const Game *g){
 const short *rot=vinylRotation[vinylPhase(g)];
 const int half=RECORD_SIDE/2;
 for(int y=-half;y<=half;y++){
  int u=(half<<12)-half*rot[0]+y*rot[1]+2048;
  int v=(half<<12)+half*rot[1]+y*rot[0]+2048;
  for(int x=-half;x<=half;x++,u+=rot[0],v-=rot[1]){
   if((unsigned)u>=RECORD_SIDE*4096||(unsigned)v>=RECORD_SIDE*4096)continue;
   unsigned pixel=menu_vinylData[(v>>12)*RECORD_SIDE+(u>>12)];
   if(pixel)pix(RECORD_X+x,RECORD_Y+y,pixel>>8);
  }
 }
}

static void drawVolume(const Game *g){
 drawRecord(g);
 drawFit(160,23,2,TR(g,OPTIONS_LANGUAGE),menuOpacity[g->focus==OPTIONS_LANGUAGE]*0x010101,180);
 sprite(&menu_volume,145,115);
 const VolumeLabel *label=&meterLabels[g->volume];
 const unsigned char *tint=meterTint[g->now%(sizeof meterTint/sizeof *meterTint)];
 unsigned rgb=(tint[0]<<16)|(tint[1]<<8)|tint[2];
 for(unsigned y=0;y<label->h;y++){
  for(unsigned bits=label->rows[y];bits;bits&=bits-1){
   int x=label->x+__builtin_ctz(bits);
   pix(x+1,label->y+y+1,0);
   pix(x,label->y+y,rgb);
  }
 }
 if(g->focus<OPTIONS_BACK){
  const short *at=optionSelectors[g->focus];
  focusSprite(&menu_volume5,at[0],at[1]);
 }
 caption(RETURN_X,RETURN_Y-7,1,TR(g,RETURN),menuOpacity[g->focus==OPTIONS_BACK]*0x010101);
}

static void drawCredits(const Game *g){
 unsigned ticks=g->now-g->menuSince;
 if(ticks>CREDIT_SCROLL)ticks=CREDIT_SCROLL;
 int top=CREDIT_FIRST-(CREDIT_FIRST-CREDIT_LAST)*(int)ticks/CREDIT_SCROLL;
 drawCreditRoll(g,top);
 drawFit(CREDIT_RIGHT-53,CREDIT_Y-5,5,TR(g,RETURN),menuOpacity[1]*0x010101,102);
}

static void languageLabels(const Game *g){
 // Keep the original language buttons in source order, split into two
 // columns for 22-pixel touch rows. Use native names in every locale.
 for(int i=0;i<LANG_COUNT;i++){
  const char *name=gameText[i][localeNames[i]];
  int face=span(1,name)>154?0:1;
  drawFit(i<LANG_ROWS?80:240,LANG_TOP+LANG_DY*(i%LANG_ROWS)+(face==1?3:5),
          face,name,menuOpacity[g->focus==i]*0x010101,151);
 }
 drawFit(160,215,1,TR(g,RETURN),menuOpacity[g->focus==LANG_COUNT]*0x010101,164);
}

static void menuLabels(const Game *g){
 if(g->page==LANGUAGES){languageLabels(g);return;}
 if(g->page==OPTIONS){drawVolume(g);return;}
 if(g->page==CREDITS){drawCredits(g);return;}
 if(!menuFront(g))return;
 const char *entries[]={TR(g,START),TR(g,OPTIONS),TR(g,CREDITS),TR(g,EXIT)};
 for(int j=0;j<4;j++){
  unsigned shade=menuOpacity[g->focus==j];
  caption(menuCenters[j][0],menuCenters[j][1]-9,2,entries[j],shade*0x010101);
 }
}
