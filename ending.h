#pragma once

static void payoutControls(const Game *g){
 // Key faces use the same two UV islands as the buttons in the upper view.
 sprite(&payout_yes,YES_X,PAYOUT_Y);
 sprite(&payout_no,NO_X,PAYOUT_Y);
 focusSprite(&ui_wide,g->focus?NO_X:YES_X,PAYOUT_Y);
}

#define END_COUNT(array) (sizeof(array)/sizeof *(array))

// Sample the scene's label pivot and TextFire scale. Each row is a mask
// of the extracted Fake Receipt font, at that label's original aspect.
static void endingText(EndPrint f,const char *text,int slope,int sx,int sy,unsigned tone){
 int length=(int)strlen(text)*f.w;
 if(!length||!tone)return;
 int w=(length*sx+128)/256,h=(f.h*sy+128)/256;
 int left=f.x+f.pivotX-(f.pivotX*sx+128)/256;
 int top=f.y+f.pivotY-(f.pivotY*sy+128)/256;
 // Keep even the labels' initial expanded poses inside the LCD.
 if(left<0)left=0;
 if(w>320-left)w=320-left;
 for(int dx=0;dx<w;dx++){
  int x=dx*length/w;
  int code=(unsigned char)text[x/f.w]-32;
  if((unsigned)code>=95)continue;
  const unsigned short *rows=f.rows+code*f.h;
  unsigned mask=1u<<(x%f.w);
  int y=top+((left+dx-f.x-f.pivotX)*slope+2048)/4096;
  for(int dy=0;dy<h;dy++)
   if(rows[dy*f.h/h]&mask)pix(left+dx,y+dy,tone*0x010101);
 }
}

// TextFire uses a fixed-width English alphabet. Keep the same pivots and
// curves for other languages, sampling the native glyphs one at a time.
static void endingLabel(const Game *g,EndPrint f,const char *s,int slope,int sx,int sy,unsigned tone,int face,int limit){
 if(g->language==LANG_EN){endingText(f,s,slope,sx,sy,tone);return;}
 if(!tone||!*s)return;
 int left=f.x+f.pivotX-(f.pivotX*sx+128)/256;
 if(left<0)left=0;
 int top=f.y+f.pivotY-(f.pivotY*sy+128)/256;
 int length=span(face,s);
 int w=(length*sx+128)/256,h=(f.h*sy+128)/256;
 if(w>limit-left)w=limit-left;
 if(w<=0||length<=0)return;
 int at=0;
 while(*s&&*s!='\n'){
  TextGlyph v=nextGlyph(face,&s);
  int start=at*w/length,end=(at+v.w)*w/length;
  at+=v.w;
  for(int dx=start;dx<end;dx++){
   unsigned mask=1u<<((dx-start)*v.w/(end-start));
   int y=top+((left+dx-f.x-f.pivotX)*slope+2048)/4096;
   for(int dy=0;dy<h;dy++)if(v.rows[dy*v.h/h]&mask)pix(left+dx,y+dy,tone*0x010101);
  }
 }
}

static void endStats(const Game *g){
 const PlaySessionStats *st=&g->view.stats;
 const char *names[]={g->mode?TR(g,ROUNDS_BEAT):TR(g,SHOTS_FIRED),TR(g,SHELLS_EJECTED),TR(g,DOORS_KICKED),TR(g,CIGS_SMOKED),TR(g,ML_DRANK)};
 unsigned values[]={g->mode?st->rounds_beaten:g->view.shots_fired,st->shells_ejected,st->doors_kicked,st->cigarettes_smoked,st->beer_ml};
 unsigned t=(g->exitingCar?g->endingExitAt:g->now)-g->origin;
 if(t<CAR_LABELS)return;
 t-=CAR_LABELS;
 overlayAlpha=endingVisibility(g);
 if(!overlayAlpha)return;
 char text[128];
 snprintf(text,sizeof text,TR(g,CONGRATULATIONS),g->name);
 unsigned shown=1+t*1000/(END_CHAR_MS*60);
 const char *stop=text;
 while(*stop&&shown--)nextGlyph(2,&stop);
 text[stop-text]=0;
 endingLabel(g,endingHeading,text,endingHeadingLoop[t%END_COUNT(endingHeadingLoop)],256,256,255,2,318);
 for(int i=0;i<5;i++){
  if(t<(unsigned)endingTimes[i])return;
  unsigned frame=t-endingTimes[i];
  if(frame>=END_COUNT(endingRowZoom))frame=END_COUNT(endingRowZoom)-1;
  const unsigned short *zoom=endingRowZoom[frame];
  EndPrint row=endingRow;row.y=endingRowY[i];
  // The statistic is a separate child of the label in main.scn.
  char number[16];snprintf(number,sizeof number,"%u",values[i]);
  int space=320-row.x-(int)strlen(number)*row.w;
  int column=endingValueOffset[i]*zoom[0]/256;
  if(column>space)column=space;
  snprintf(text,sizeof text,"%s" END_DOTS,names[i]);
  int chars=endingValueOffset[i]/row.w;
  if(g->language==LANG_EN){
   text[chars]=0;
   endingText(row,text,0,column*256/(chars*row.w),zoom[1],255);
  }else{
   int length=span(1,names[i]),dot=span(1,".");
   size_t k=strlen(names[i]);
   while(dot>0&&length+dot<endingValueOffset[i]-3&&k+1<sizeof text){text[k++]='.';length+=dot;}
   text[k]=0;
   endingLabel(g,row,text,0,zoom[0],zoom[1],255,1,row.x+column-3);
  }
  row.x+=column;
  endingText(row,number,0,zoom[0],zoom[1],255);
 }
 if(t<(unsigned)endingTimes[5])return;
 unsigned frame=t-endingTimes[5];
 if(frame>=END_COUNT(endingCashZoom))frame=END_COUNT(endingCashZoom)-1;
 const unsigned short *zoom=endingCashZoom[frame];
 snprintf(text,sizeof text,"%s %llu $",TR(g,TOTAL_CASH),(unsigned long long)play_payout_view(&g->payout,g->now).amount);
 endingLabel(g,endingCash,text,endingCashLoop[t%END_COUNT(endingCashLoop)],zoom[0],zoom[1],255,2,318);
 if(t>=END_PROMPT_AT){
  unsigned fade=endingExitLoop[(t-END_PROMPT_AT)%END_COUNT(endingExitLoop)];
  endingLabel(g,endingExit,TR(g,PRESS_ANY_KEY),0,256,256,fade,0,318);
 }
}

#undef END_COUNT
