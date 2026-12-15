#pragma once
#include "build/lines.h"
typedef struct {char text[256];unsigned shown,began;bool wide,low;} Speech;
// Substitute the campaign's single placeholder. Never treat
// a translated label as a printf argument describing a numeric type.
static inline void countLabel(char *dst,size_t n,const char *format,int value){
 char digits[12];
 snprintf(digits,sizeof digits,"%d",value);
 snprintf(dst,n,format,digits);
}
// Advance by characters, including line breaks, never by UTF-8 bytes.
static inline unsigned textCount(const char *s){
 unsigned n=0;
 for(;*s;s++)n+=((unsigned char)*s&0xc0)!=0x80;
 return n;
}
static inline Speech speechAt(const Game *g){
 Speech out={0};
 unsigned t=age(g),start=0;
 const char *text=NULL;
 if(g->paused)return out;
 switch(g->screen){
 case RESCUE:
  if(t<RESCUE_SPEAK||t>=RESCUE_FADE)return out;
  if(t<RESCUE_NAME){start=RESCUE_SPEAK;text=TR(g,YOURE_LUCKY);}
  else{
   start=RESCUE_NAME;
   char startLine[128];
   snprintf(startLine,sizeof startLine,TR(g,GET_UP),g->name);
   snprintf(out.text,sizeof out.text,"%s\n%s",startLine,TR(g,THE_NIGHT));
  }
  break;
 case SIGN:
  if(g->waiver.phase!=PLAY_WAIVER_INTRO||t<WAIVER_TALK||t>=WAIVER_MOVE)return out;
  start=WAIVER_TALK;
  text=g->greeting==WELCOME_BACK?TR(g,WELCOME):g->greeting==FINAL_RETURN?UI_RETURN_PAUSE:TR(g,WAIVER);
  break;
 case SHOWDOWN:
  if(t<36||t>=showdownEnd(g))return out;
  if(g->lessons&READ_SHOWDOWN){start=36;text=TR(g,BETTER_NOT);break;}
  start=t<276?36:t<516?276:516;
  text=t<276?TR(g,FINAL_SHOW1):t<516?TR(g,FINAL_SHOW2):TR(g,FINAL_SHOW3);
  out.wide=true;break;
 case CASE_OPEN:
  if(firstItems(g)&&t>=48&&t<228){start=48;text=TR(g,MORE_INTERESTING);break;}
  if(t<offerAt(g)||t>=caseEnd(g))return out;
  start=offerAt(g);
  if(t>=start+150){start+=150;text=TR(g,MORE_ITEMS);}
  else countLabel(out.text,sizeof out.text,TR(g,ITEMS_EACH),g->view.grants_each);
  break;
 case REVEAL:
  if(t<60)return out;
  start=60;
  if(quietTray(g)){
   if(g->mode||g->drillRead)return out;
   text=TR(g,DRILL);
  }else{
   int live=g->view.upcoming_load.live,blank=g->view.upcoming_load.blank;
   char liveLine[96],blankLine[96];
   countLabel(liveLine,sizeof liveLine,live==1?TR(g,LIVEROUND):TR(g,LIVEROUNDS),live);
   countLabel(blankLine,sizeof blankLine,blank==1?TR(g,BLANKROUND):TR(g,BLANKROUNDS),blank);
   snprintf(out.text,sizeof out.text,"%s %s",liveLine,blankLine);
  }
  break;
 case LOADING:
  start=spokenAt(g);
  if(t<start||t>=start+spokenHold(g))return out;
  text=g->readLines==1?TR(g,SHELL_INSERT1):TR(g,SHELL_INSERT2);break;
 case ACT:
  if(g->message.ticket!=g->action.ticket.id||!play_dialogue_visible(&g->message,g->now))return out;
  start=g->message.start-g->origin;
  if(g->message.cue==PLAY_DIALOGUE_CAREFUL)text=TR(g,CAREFUL);
  else if(g->message.cue==PLAY_DIALOGUE_INSPECTION)text=TR(g,INTERESTING);
  else if(g->message.cue==PLAY_DIALOGUE_PHONE){
   const char *sequence[]={TR(g,SEQUENCE2),TR(g,SEQUENCE3),TR(g,SEQUENCE4),TR(g,SEQUENCE5),TR(g,SEQUENCE6),TR(g,SEQUENCE7)};
   int i=g->event.offset;
   if(i<1||i>6)text=TR(g,UNFORTUNATE);
   else{
    char result[96];
    snprintf(result,sizeof result,g->event.shell==GP_LIVE?TR(g,LIVEROUND):TR(g,BLANKROUND),"");
    snprintf(out.text,sizeof out.text,"%s\n... %s",sequence[i-1],result+strspn(result," "));
   }
  }
  break;
 default:return out;
 }
 if(text)snprintf(out.text,sizeof out.text,"%s",text);
 out.began=g->origin+start;
 out.low=!g->mode&&(g->view.major_round==2||(g->screen==SIGN&&g->greeting==FINAL_RETURN));
 out.shown=(g->now-out.began)*5/6+1;
 unsigned n=textCount(out.text);
 if(out.shown>n)out.shown=n;
 return out;
}
