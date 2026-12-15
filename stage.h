#pragma once
#include "build/arrival.h"
// Action selection is shared by both LCD passes. Scene time is in 60 Hz ticks.
typedef struct {Take take;unsigned t;} Cue;
typedef struct {Cue actor,prop;bool hidden,alternate,upperHands;} Acting;
static inline Cue poseOf(Take take,unsigned t){return (Cue){take,t};}
static inline unsigned reactionAt(const Game *g){
 // The dealer medicine cue starts 5 seconds after the item's actual animation starts.
 return dealerPickup(g)+300;
}
static inline unsigned dealerHealthAt(const Game *g){
 if(g->badMedicine)return reactionAt(g)+61;
 return dealerPickup(g)+dealerTakes[actingItem(g)].impact;
}
static inline bool dealerHit(const Game *g){
 return g->screen==ACT&&g->action.kind==PLAY_ACTION_SHOT&&g->resolved&&
  g->action.target==GP_DEALER&&g->event.shell==GP_LIVE;
}
// Look clips are independent AnimationPlayers. Use local Z of the actual
// inventory instance, including a borrowed item on the other side of the table.
static inline bool lookingForItem(const Game *g){
 return g->screen==ACT&&g->action.actor==GP_DEALER&&g->action.kind!=PLAY_ACTION_SHOT&&
  actingItem(g)>=1&&actingItem(g)<=9&&age(g)<dealerPickup(g);
}
static inline Cue headAt(const Game *g,Acting a,const float target[3]){
 if(lookingForItem(g)&&target){
  float z=spawnZ[3];
  for(int j=0;j<3;j++)z+=spawnZ[j]*target[j];
  return poseOf(z>0?actor_lookRight:actor_lookLeft,age(g));
 }
 unsigned lead=g->screen==LOADING?loadLead(g):0;
 if((g->screen==LOADING||(g->screen==ACT&&!g->dealerCarry&&g->action.kind==PLAY_ACTION_SHOT&&g->action.actor==GP_DEALER))&&
    age(g)>=lead&&age(g)-lead<2*actor_reach.n-48)return poseOf(actor_reach,48+age(g)-lead);
 return a.actor;
}
static inline float bobAt(unsigned time){
 unsigned k=(time/2)%60;
 return time&1?(headBob[k]+headBob[(k+1)%60])*.5f:headBob[k];
}
static inline Cue returnPose(bool cuffed,unsigned t){
 Take a=cuffed?actor_arriveCuffed:actor_arrive;
 return poseOf(a,t+ARRIVAL_PREROLL);
}
static inline unsigned returnLightTick(Acting a){
 unsigned first=a.actor.take.first;
 if(a.hidden||a.actor.t<ARRIVAL_PREROLL||
    (first!=actor_arrive.first&&first!=actor_arriveCuffed.first))return ~0u;
 return a.actor.t-ARRIVAL_PREROLL;
}
static inline Acting actingAt(const Game *g){
 Acting a={0};
 unsigned t=age(g);
 bool cuffed=g->view.cuffed[GP_DEALER];
 a.alternate=g->changedFace;
 a.hidden=g->away||g->screen>=PAYOUT;
 if(g->screen==ENTRY){
  a.hidden=g->entrance.phase!=PLAY_ENTRANCE_ENTER||g->now-g->entrance.origin<ARRIVAL_FIRST;
  return a;
 }
 if(a.hidden||g->screen<SIGN)return a;
 a.actor=poseOf(actor_idle,g->now%(actor_idle.n*2));
 if(cuffed)a.actor=poseOf(actor_bound,g->now%(actor_bound.n*2));
 if(g->screen==SIGN&&t+ARRIVAL_LEAD+ARRIVAL_PREROLL<2*actor_arrive.n)
  a.actor=returnPose(false,t+ARRIVAL_LEAD);
 if(g->screen==INDICATOR&&g->returning)a.actor=returnPose(cuffed,t);
 if(g->screen==CHECK_CUFF&&g->cuffSide==GP_DEALER){
  // Never show the default uncuffed pose in the .3 s camera lead-in.
  a.actor=t<18?poseOf(actor_bound,g->now%(actor_bound.n*2)):poseOf(cuffed?actor_check:actor_release,t);
 }
 if(g->screen==CHECK_CUFF&&g->cuffSide==GP_PLAYER){
  a.prop=poseOf(g->view.cuffed[GP_PLAYER]?actor_playerCheck:actor_playerRelease,t<36?0:t-36);
 }
 if(dealerHit(g)){
  unsigned dt=t-impact(g);
  if(dt<246){
   a.actor=poseOf(actor_fly,dt);
   a.hidden=dt>=12;
  }else if(g->event.killed)a.hidden=true;
  else a.actor=returnPose(cuffed,dt-246);
  return a;
 }
 if(g->screen==LOADING){
  unsigned lead=loadLead(g),drop=returnHomeAt(g);
  if(t<lead||t>=drop)return a;
  unsigned q=t-lead;
  a.upperHands=true;
  if(q<27)a.actor=poseOf(actor_reach,48+q);
  else if(t<countAt(g,0))a.actor=poseOf(actor_lift,q<39?0:q-39);
  else if(t>=drop-48)a.actor=poseOf(actor_ready,t-(drop-48));
  else{
   unsigned count=g->view.upcoming_load.live+g->view.upcoming_load.blank;
   // The animation player resets as soon as the last repeated cue
   // ends. Do not keep its right-hand pose throughout the rest.
   if(t>=countAt(g,count)){a.actor=poseOf(actor_lift,actor_lift.n*2-1);return a;}
   unsigned j=0;
   while(j+1<count&&countAt(g,j+1)<=t)j++;
   a.actor=poseOf(actor_insert,t-countAt(g,j));
  }
  return a;
 }
 if(g->screen!=ACT)return a;
 if(g->action.kind==PLAY_ACTION_SHOT){
  if(g->action.actor!=GP_DEALER)return a;
  bool self=g->action.target==GP_DEALER;
  unsigned turn=self?126:114,hit=impact(g);
  if(t>=hit+156)return a;
  a.upperHands=true;
  if(g->dealerCarry&&t<turn)a.actor=poseOf(actor_recoverSelf,102);
  else if(t<27)a.actor=poseOf(actor_reach,48+t);
  else if(t<turn)a.actor=poseOf(actor_lift,t<39?0:t-39);
  else if(t<hit+24)a.actor=poseOf(self?actor_faceSelf:actor_facePlayer,t-turn);
  else a.actor=poseOf(self?actor_recoverSelf:actor_recoverPlayer,t-hit-24);
  return a;
 }
 int item=actingItem(g);
 if(item<1||item>9)return a;
 if(g->action.actor==GP_DEALER){
  if(item==GP_HANDCUFFS&&t>=impact(g)){
   unsigned start=dealerPickup(g)+72;
   a.prop=poseOf(actor_playerCheck,t<start?0:t-start);
  }
  int slot=borrowing(g)?8+g->action.stolen_slot:g->action.slot;
  if(slot>=0&&slot<16){
   Take pickup=pickupTakes[item-1][slot];
   a.actor=t<2*pickup.n?poseOf(pickup,t):poseOf(dealerTakes[item],t-2*pickup.n);
   if(g->badMedicine&&t>=reactionAt(g))a.actor=poseOf(actor_ill,t-reactionAt(g));
  }
 }else if(t>=takeDelay(g)){
  t-=takeDelay(g);
  if(item==GP_HANDCUFFS)a.actor=poseOf(actor_bindHands,t);
  else a.prop=poseOf(userTakes[item],t);
 }
 return a;
}

