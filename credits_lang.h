#pragma once
#include "build/credits_lang.h"

static void creditStrip(int top,int first,int end){
 for(int row=first;row<end;row++){
  for(unsigned i=creditRows[row];i<creditRows[row+1];i++){
   unsigned p=creditPixels[i];
   unsigned r=(p>>11)&31,green=(p>>5)&63,b=p&31;
   pix(p>>16,row+top,((r*255/31)<<16)|((green*255/63)<<8)|(b*255/31));
  }
 }
}

static void drawCreditRoll(const Game *g,int top){
 int first=top<0?-top:0,end=240-top;
 if(end>CREDIT_HEIGHT)end=CREDIT_HEIGHT;
 if(first>=end)return;
 // Same sheet, scroll clock and line breaks. Keep the original pixels for
 // every unchanged line, including names, logos and sound attribution.
 if(g->language>0&&g->language<LANG_COUNT){
  const char *text=NULL;
  int block=-1,line=0;
  for(unsigned i=0;i<sizeof creditLines/sizeof *creditLines;i++){
   const struct CreditLine *r=creditLines+i;
   if(r->y>=end)break;
   if(!(r->languages&(1u<<g->language))||r->y+12<=first)continue;
   if(r->block!=block){
    block=r->block;
    text=block?TR(g,ATTRIBUTION_SPECIAL_THANKS):TR(g,MAIN_CREDITS);
    line=0;
   }
   while(text&&line<r->line){
    text=strchr(text,'\n');
    if(text)text++;
    line++;
   }
   if(!text)continue;
   creditStrip(top,first,r->y);
   while(*text==' ')text++;
   drawFit(r->x,top+r->y,5,text,WHITE,308);
   if(first<r->end)first=r->end;
  }
 }
 creditStrip(top,first,end);
}
