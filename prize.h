#pragma once
// BriefcaseMachine.MainRoutine, relative to the machine sound. The two
// controls are at the projected latch centres on the 320 x 240 touch view.
enum { PRIZE_TRAVEL=102, PRIZE_ZOOM=410, PRIZE_READY=458, PRIZE_UNLOCK=18 };
// BriefcaseMachine.MainRoutine reveals both emissive meshes together.
static inline bool prizeEyes(const Game *g){
 return g->screen==PRIZE&&age(g)>=25&&age(g)<PRIZE_TRAVEL;
}
static inline int latchX(unsigned side){return side?227:91;}
static inline bool lidReady(const Game *g){
 return g->latchMask==3 && g->now-g->latchAt[0]>=PRIZE_UNLOCK &&
        g->now-g->latchAt[1]>=PRIZE_UNLOCK;
}
static inline bool prizeInput(Game *g,Input in){
 if(age(g)<PRIZE_READY)return false;
 if(g->latchMask==3){
  bool lid=in.x>=49&&in.x<=256&&in.y>=111&&in.y<=182;
  return lidReady(g)&&((in.key&ACCEPT)||lid);
 }
 if(!g->latchMask){
  if(in.key&LEFT)g->focus=0;
  if(in.key&RIGHT)g->focus=1;
 }
 int side=in.key&ACCEPT?g->focus:-1;
 if(abs(in.y-190)<=22){
  for(int i=0;i<2;i++)if(abs(in.x-latchX(i))<=22)side=i;
 }
 if(side<0||side>1||(g->latchMask&(1u<<side)))return false;
 g->latchMask|=1u<<side;g->latchAt[side]=g->now;
 g->fx=side?PA_SFX_BRIEFCASE_LATCH2:PA_SFX_BRIEFCASE_LATCH1;
 g->focus=1-side;
 return false;
}
