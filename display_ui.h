#include "monitor.h"
typedef struct {
 int x,y,w,h,pivotX,pivotY;
 const unsigned short *rows;
} EndPrint;
#include "ending_assets.h"
// Original display aperture, names and charge symbols, projected in 3D.
static void monitorPoint(C3D_Tex *tex,unsigned x,unsigned y,u16 c){
 if(x>=256||y>=64)return;
 unsigned i=((y>>3)*32+(x>>3))*64+morton3(x)+2*morton3(y);
 ((u16*)tex->data)[i]=c;
}
// All five Label3Ds share the same post-processed tint. The two rules
// instead use the rack's emissive material, which retains more blue.
enum { DISPLAY_LABEL=0xdff3, DISPLAY_RULE=0xdff7 };
static void monitorLabel(C3D_Tex *tex,PanelBox b,const unsigned char *pixels){
 for(int y=b.t;y<b.b;y++)for(int x=b.l;x<b.r;x++){
  if(*pixels++>=58)monitorPoint(tex,x,y,DISPLAY_LABEL);
 }
}
static void monitorScore(C3D_Tex *tex,unsigned long long amount){
 char s[24];snprintf(s,sizeof s,"%llu",amount);
 int length=0;
 for(const char *p=s;*p;p++)length+=scoreWidths[*p-'0'];
 // Very long runs can exceed the glass. Fit every digit inside the bezel.
 int available=length<238?length:238,left=SCORE_CENTER-available/2;
 int offset=0;
 for(const char *p=s;*p;p++){
  int digit=*p-'0',advance=scoreWidths[digit];
  int x0=left+offset*available/length;offset+=advance;
  int x1=left+offset*available/length;
  for(int y=0;y<SCORE_H;y++)for(int x=x0;x<x1;x++){
   int i=(x-x0)*advance/(x1-x0);
   if(panelNumber[digit][y][i]>=58)monitorPoint(tex,x,SCORE_TOP+y,DISPLAY_LABEL);
  }
 }
}
static void monitorMask(C3D_Tex *tex,PanelBox b,const unsigned char *pixels,int w,int h){
 for(int y=b.t;y<b.b;y++)for(int x=b.l;x<b.r;x++){
  if(!pixels){monitorPoint(tex,x,y,DISPLAY_RULE);continue;}
  unsigned intensity=pixels[(y-b.t)*h/(b.b-b.t)*w+(x-b.l)*w/(b.r-b.l)];
  if(intensity<48)continue;
  unsigned r=7+intensity*24/255,bv=6+intensity*23/255;
  monitorPoint(tex,x,y,(r<<11)|(31<<6)|(bv<<1)|1);
 }
}
static int panelGlyph(char c){
 if(c>='a'&&c<='z')c-='a'-'A';
 return c>='A'&&c<='Z'?c-'A':c=='!'?27:26;
}
static void panelText(C3D_Tex *tex,const PanelFont *font,const char *text){
 int length=0,x=font->x;
 for(const char *p=text;*p;p++)length+=font->widths[panelGlyph(*p)];
 if(font->align==2)x-=length;
 else if(font->align==1)x-=(length+1)/2;
 for(;*text;text++){
  int glyph=panelGlyph(*text),width=font->widths[glyph];
  const unsigned char *bits=font->bits+2*glyph*font->height;
  for(int y=0;y<font->height;y++)for(int k=0;k<width;k++)
   if(bits[2*y+(k>>3)]&(1u<<(k&7)))monitorPoint(tex,x+k,font->y+y,DISPLAY_LABEL);
  x+=width;
 }
}
// The original name plates end at the two vertical rules. Fit complete
// translated lines inside those bounds, keeping the source Label3D anchor.
static void monitorTranslation(C3D_Tex *tex,PanelBox box,int align,const char *text){
 static const int faces[]={2,1,0,5},heights[]={19,15,12,11};
 int lines=1;
 for(const char *s=text;*s;s++)if(*s=='\n')lines++;
 int available=box.r-box.l,pitch=(box.b-box.t)/lines;
 if(available<=0||pitch<=0)return;
 // Use one size for the whole caption, including the two-line offer.
 int size=0;
 for(;size<3;size++){
  if(heights[size]>pitch)continue;
  const char *s=text;
  while(s&&span(faces[size],s)<=available){
   s=strchr(s,'\n');
   if(s)s++;
  }
  if(!s)break;
 }
 int face=faces[size],h=heights[size]<pitch?heights[size]:pitch;
 int y=box.t+(box.b-box.t-pitch*lines+pitch-h)/2;
 while(*text){
  int w=span(face,text),used=w<available?w:available;
  int x=box.l+(available-used)*align/2,offset=0;
  while(*text&&*text!='\n'){
   TextGlyph glyph=nextGlyph(face,&text);
   for(int j=0;j<glyph.h;j++){
    unsigned bits=glyph.rows[j];
    int row=glyph.h==h?j:j*h/glyph.h;
    while(bits){
     int col=offset+__builtin_ctz(bits);bits&=bits-1;
     // Merge lit pixels only if the smallest font still overflows.
     if(col<w)monitorPoint(tex,x+(w==used?col:col*used/w),y+row,DISPLAY_LABEL);
    }
   }
   offset+=glyph.w;
  }
  if(*text)text++;
  y+=pitch;
 }
}
static void monitorWinner(C3D_Tex *tex,const Game *g){
 char text[192];
 if(!g->language){
  snprintf(text,sizeof text,UI_PLAYERWIN,g->name[0]?g->name:UI_YOU);
  panelText(tex,&panelWinnerFont,text);
 }else{
  snprintf(text,sizeof text,TR(g,PLAYERWIN),g->name[0]?g->name:TR(g,YOU));
  int center=panelWinnerFont.x;
  PanelBox box={center-119,panelDoubleBox.t,center+119,panelDoubleBox.b};
  monitorTranslation(tex,box,panelWinnerFont.align,text);
 }
}
static void monitorName(C3D_Tex *tex,const Game *g,int side){
 bool player=side==GP_PLAYER;
 const PanelFont *font=player?&playerNameFont:&dealerNameFont;
 if(!g->language||(player&&g->name[0])){
  panelText(tex,font,player?(g->name[0]?g->name:UI_YOU):UI_DEALER);
  return;
 }
 PanelBox rule=panelRules[side][0];
 PanelBox box={player?rule.r+1:font->x,1,player?font->x:rule.l-1,panelRules[side][1].t};
 monitorTranslation(tex,box,font->align,player?TR(g,YOU):TR(g,DEALER));
}
static void updateDisplay(const Game *g){
 C3D_Tex *tex=NULL;
 for(unsigned j=0;j<extra->count;j++)if(extra->draw[j].role==8){tex=&extra->tex[extra->draw[j].tex];break;}
 if(!tex||tex->size!=32768)return;
 Counter c=counterState(g);
 bool payout=g->screen==PAYOUT&&g->mode;
 if(!payout&&extra->cached&&!memcmp(&extra->counter,&c,sizeof c)&&!strcmp(extra->user,g->name))return;
 extra->counter=c;extra->cached=!payout;
 memcpy(extra->user,g->name,sizeof extra->user);
 u16 *dst=(u16*)tex->data;
 for(int y=0;y<8;y++)for(int x=0;x<32;x++){
  u16 c0=glassTiles[y][x];
  for(int j=0;j<64;j++)*dst++=c0;
 }
 if(c.winner){
  monitorWinner(tex,g);
 }else if(c.roundNumber){
  const unsigned char *mask=c.endless?&panel_endless[0][0]:&panel_rounds[0][0];
  monitorMask(tex,roundFrame,mask,120,70);
  if(c.lamp){
   PanelBox b=roundLamp[c.roundNumber-1];
   for(int y=b.t;y<b.b;y++)for(int x=b.l;x<b.r;x++){
    unsigned v=panel_lamp[(y-b.t)*12/(b.b-b.t)][(x-b.l)*14/(b.r-b.l)]*c.lamp/BLINK_PEAK;
    if(v>=24)monitorPoint(tex,x,y,((v*27/255)<<11)|((v*31/255)<<6)|((v*24/255)<<1)|1);
   }
  }
 }else if(payout){
  PlayPayoutView v=play_payout_view(&g->payout,g->now);
  if(v.mode==PLAY_PANEL_QUESTION&&!v.confirmed){
   if(g->language){
    // panelDoubleBox crops the English ink. A longer translation may use
    // the full score aperture once the amount has disappeared.
    PanelBox box={SCORE_CENTER-119,panelDoubleBox.t,SCORE_CENTER+119,panelDoubleBox.b};
    monitorTranslation(tex,box,1,TR(g,DOUBLE));
   }else monitorLabel(tex,panelDoubleBox,&panelDouble[0][0]);
  }
  if(v.mode==PLAY_PANEL_SCORE)monitorScore(tex,v.amount);
 }else{
  if(c.on&&!(c.broken[0]&&c.broken[1]))monitorMask(tex,divider,NULL,0,0);
  for(int side=0;c.on&&side<2;side++){
   if(c.error[side])monitorMask(tex,panelFault[side],&panel_corrupt[0][0],128,64);
   if(c.broken[side])continue;
   monitorName(tex,g,side);
   for(int i=0;i<2;i++)monitorMask(tex,panelRules[side][i],NULL,0,0);
   for(unsigned j=0;j<c.charge[side]&&j<6;j++){
    bool skull=c.skulls&&j<2;
    monitorMask(tex,skull?brokenBoxes[side][j]:chargeBoxes[side][j],
                skull?&panel_broken[0][0]:&panel_charge[0][0],20,32);
   }
  }
 }
 C3D_TexFlush(tex);
}
