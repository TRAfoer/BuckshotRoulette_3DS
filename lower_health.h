#pragma once
// The DS footer places the dealer at the left edge and the signature at the
// right. Use the 3DS monitor's presentation clock, including delayed changes,
// last-charge blink, broken leads and fault pulses. No touch targets live here.
enum { LOWER_HEALTH_TOP=222, LOWER_HEALTH_MARGIN=7, LOWER_HEALTH_STEP=11 };

static inline bool lowerHealthCounter(const Game *g,Counter *c){
 if(!onTable(g)||!lowerScene(g)||tableSlide(g))return false;
 *c=counterState(g);
 return c->on&&(!c->broken[0]||!c->broken[1]||c->error[0]||c->error[1]);
}

static inline bool lowerHealthVisible(const Game *g){
 Counter c;
 return lowerHealthCounter(g,&c);
}

// Each visible charge count fits in three bits. Codes 7 and 8 distinguish a
// disconnected side from its brief error image. Signatures are six ASCII keys.
static inline uint64_t lowerHealthKey(const Game *g){
 Counter c;
 if(!lowerHealthCounter(g,&c))return 0;
 uint64_t key=1u+2u*(unsigned)g->language+c.skulls;
 const char *name=g->name;
 for(int i=0;i<6;i++)key=(key<<7)|(*name?(unsigned char)*name++:0u);
 for(int side=0;side<2;side++)
  key=(key<<4)|(c.error[side]?8u:c.broken[side]?7u:c.charge[side]);
 return key;
}

// Sample the same masks as monitorMask. Average each source cell before
// applying the monitor threshold so thin strokes survive at LCD resolution.
// A repeated symbol needs one sampling pass per side, independent of health.
static void lowerHealthMask(int left,int step,unsigned copies,const unsigned char *source,int scale){
 const int w=scale==2?10:32;
 const int stride=w*scale,shift=scale==2?2:4;
 for(int y=0;y<16;y++){
  const unsigned char *p=source+y*scale*stride;
  for(int x=0;x<w;x++,p+=scale){
   unsigned v=0;
   for(int row=0;row<scale;row++)
    for(int col=0;col<scale;col++)v+=p[row*stride+col];
   v=(v+(1u<<(shift-1)))>>shift;
   if(v<48)continue;
   unsigned r=(7+v*24/255)*255/31,b=(6+v*23/255)*255/31;
   int dx=left+x;
   for(unsigned j=0;j<copies;j++,dx+=step){
    pix(dx+1,LOWER_HEALTH_TOP+y+1,0);
    pix(dx,LOWER_HEALTH_TOP+y,(r<<16)|0xff00u|b);
   }
  }
 }
}

static void drawLowerHealth(const Game *g){
 Counter c;
 if(!lowerHealthCounter(g,&c))return;
 for(int side=0;side<2;side++){
  bool left=side==GP_DEALER;
  if(c.broken[side]){
   if(c.error[side])lowerHealthMask(left?LOWER_HEALTH_MARGIN:320-LOWER_HEALTH_MARGIN-32,
                                    0,1,&panel_corrupt[0][0],4);
   continue;
  }
  const char *text=left?TR(g,DEALER):g->name[0]?g->name:TR(g,YOU);
  // Reserve all six slots even while the counter is booting or blinking.
  int face=1,w=span(face,text);
  const int available=160-LOWER_HEALTH_MARGIN-6*LOWER_HEALTH_STEP-6;
  if(w>available){face=0;w=span(face,text);}
  if(w>available){face=5;w=span(face,text);}
  int edge=left?LOWER_HEALTH_MARGIN:320-LOWER_HEALTH_MARGIN;
  if(w<=available){
   printLine(left?edge:edge-w,LOWER_HEALTH_TOP+(face==1?0:2),face,text,WHITE);
   edge+=left?w+5:-w-5;
  }
  int step=left?LOWER_HEALTH_STEP:-LOWER_HEALTH_STEP,x=left?edge:edge-10;
  unsigned n=c.charge[side]>6?6:c.charge[side];
  if(c.skulls&&n){
   unsigned first=n>2?2:n;
   lowerHealthMask(x,step,first,&panel_broken[0][0],2);
   x+=step*(int)first;n-=first;
  }
  if(n)lowerHealthMask(x,step,n,&panel_charge[0][0],2);
 }
}
