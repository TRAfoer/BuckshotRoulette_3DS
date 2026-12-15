#pragma once
// The engine animates rotation_degrees as three components (YXZ), not a slerp.
static Lens moveLens(Lens start,Lens end,unsigned ticks){
 if(ticks>=PAN_TICKS)return end;
 float u=1-(float)ticks/PAN_TICKS;
 float a=1-u*u*u*u*u;
 #define BLEND(field) start.field+=(end.field-start.field)*a
 BLEND(cam.eye.x);BLEND(cam.eye.y);BLEND(cam.eye.z);
 BLEND(cam.yaw);BLEND(cam.pitch);BLEND(cam.roll);BLEND(fov);
 #undef BLEND
 return start;
}
static Lens pan(enum Socket a,enum Socket b,unsigned t){return moveLens(sockets[a],sockets[b],t);}
#define CLIP(array,t) (array)[(t)<sizeof(array)/sizeof(Lens)?(t):sizeof(array)/sizeof(Lens)-1]
static Lens counterLens(Lens origin, enum Socket back, unsigned t){
 return t<90?moveLens(origin,sockets[S_HEALTH],t):pan(S_HEALTH,back,t-90);
}
static Lens itemLens(const Game *g,unsigned t){
 const PlayAction *a=&g->action;
 if(a->actor==GP_DEALER){
  if(borrowing(g)&&t<66){
   int from=(a->stolen_slot&3)<2?S_LEFT_GRID:S_RIGHT_GRID;
   return t<30?pan(S_ENEMY,from,t):moveLens(pan(S_ENEMY,from,30),sockets[S_ENEMY],t-30);
  }
  int item=actingItem(g);
  if((item==GP_CIGARETTES||item==GP_MEDICINE)&&t>=dealerHealthAt(g))return counterLens(sockets[S_ENEMY],S_ENEMY,t-dealerHealthAt(g));
  if(item==GP_HANDSAW&&t>=175)return t<241?pan(S_ENEMY,S_CUT,t-175):pan(S_CUT,S_ENEMY,t-241);
  if(item==GP_HANDCUFFS&&t>=109)return t<193?pan(S_ENEMY,S_CUFF_CHECK,t-109):pan(S_CUFF_CHECK,S_ENEMY,t-193);
  return sockets[S_ENEMY];
 }
 if(a->kind==PLAY_ACTION_ADRENALINE_PRELUDE)return CLIP(rig_borrow,t);
 switch(a->effect){
  case GP_BEER:return CLIP(rig_drink,t);
  case GP_CIGARETTES:return t<174?rig_smoke[t]:counterLens(rig_smoke[174],S_HOME,t-174);
  case GP_MAGNIFIER:return CLIP(rig_inspect,t);
  case GP_HANDSAW:return CLIP(rig_cut,t);
  case GP_HANDCUFFS:
   if(t<60)return sockets[S_HOME];
   if(t<138)return pan(S_HOME,S_ENEMY,t-60);
   if(t<216)return pan(S_ENEMY,S_CUFF,t-138);
   return pan(S_CUFF,S_HOME,t-216);
  case GP_MEDICINE:{
   Lens shot=CLIP(rig_pills,t);
   if(medicineLoss(g))shot.cam.roll=0; // DeathManager.MedicineDeath
   unsigned panAt=medicinePan(g);
   return t<panAt?shot:counterLens(shot,S_HOME,t-panAt);
  }
  case GP_INVERTER:return CLIP(rig_invert,t);
  case GP_PHONE:return CLIP(rig_phone,t);
  default:return sockets[S_HOME];
 }
}
static Lens gameplayLens(const Game *g){
 unsigned t=age(g);
 switch(g->screen){
  case SIGN:
   if(g->waiver.phase==PLAY_WAIVER_INTRO)return t<WAIVER_MOVE?sockets[S_ENEMY]:pan(S_ENEMY,S_HOME,t-WAIVER_MOVE);
   if(g->waiver.phase==PLAY_WAIVER_PICKUP)return CLIP(rig_waiver,g->now-g->waiver.pickup_origin);
   return sockets[S_HOME];
  case CLEAR_DECK:return moveLens(g->startLens,sockets[S_HOME],t);
  case LOAD:return moveLens(g->startLens,sockets[S_HOME],t);
  case INDICATOR:return moveLens(g->startLens,sockets[S_HEALTH],t);
  case SHOWDOWN:return moveLens(g->startLens,sockets[S_ENEMY],t);
  case CONSOLE_SETUP:
   if(t<CONSOLE_CLOSEUP)return moveLens(g->startLens,sockets[S_RIG],t);
   if(t<CONSOLE_BACK)return pan(S_RIG,S_CONSOLE,t-CONSOLE_CLOSEUP);
   if(t<CONSOLE_DETAIL)return pan(S_CONSOLE,S_RIG,t-CONSOLE_BACK);
   if(t<CONSOLE_HOME)return pan(S_RIG,S_INSERT,t-CONSOLE_DETAIL);
   return pan(S_INSERT,S_HOME,t-CONSOLE_HOME);
  case CASE_OPEN:
   if(firstItems(g)&&t<228)return moveLens(g->startLens,sockets[S_ENEMY],t);
   if(t<caseOpenAt(g)+96)return firstItems(g)?pan(S_ENEMY,S_HOME,t-228):moveLens(g->startLens,sockets[S_HOME],t);
   return pan(S_HOME,S_CASE,t-caseOpenAt(g)-96);
  case GRANT:return sockets[S_CASE];
  case CASE_CLOSE:return t<60?sockets[S_CASE]:pan(S_CASE,S_HOME,t-60);
  case COUNTER:return moveLens(g->startLens,sockets[S_HEALTH],t);
  case PREVIEW:return moveLens(g->startLens,sockets[S_TRAY],t);
  case REVEAL:return moveLens(g->startLens,sockets[S_TRAY],t+30);
  case CLOSE_FLAP:return sockets[S_TRAY];
  case LOADING:{
   unsigned time=returnHomeAt(g);
   return t<time?pan(S_TRAY,S_ENEMY,t):pan(S_ENEMY,S_HOME,t-time);}
  case DONOR:return pan(S_HOME,S_STEAL,t);
  case CHECK_CUFF:{
   if(g->cuffSide==GP_PLAYER)return moveLens(g->startLens,sockets[S_CUFF_CHECK],t);
   unsigned start=g->view.cuffed[GP_DEALER]?60:66;
   return t<start?moveLens(g->startLens,sockets[S_CUFF_CLOSE],t):
     pan(S_CUFF_CLOSE,g->view.cuffed[GP_DEALER]?S_HOME:S_ENEMY,t-start);
  }
  case THINK:return moveLens(g->startLens,sockets[S_ENEMY],t);
  case ACT:
   if(g->action.kind!=PLAY_ACTION_SHOT){
    if(g->previous==DONOR&&t<takeDelay(g))return t<LIFT_TICKS?g->startLens:moveLens(g->startLens,sockets[S_HOME],t-LIFT_TICKS);
    if(t<takeDelay(g)||(g->previous==CHOICE&&t<PAN_TICKS))return moveLens(g->startLens,sockets[S_HOME],t);
    return itemLens(g,t-takeDelay(g));
   }
   if(recovering(g)){
    unsigned u=t-baseEnd(g);
    int from=g->event.killed?S_HEALTH:
     g->action.actor==GP_PLAYER&&g->action.target==GP_PLAYER&&g->event.shell==GP_BLANK?S_HOME:S_ENEMY;
    return u<144?pan(from,S_GROW,u):pan(S_GROW,from,u-144);
   }
   if(g->resolved&&g->event.shell==GP_LIVE){
    unsigned start=impact(g)+counterAfterHit(g);
    if(t>=start){
     if(g->event.killed)return pan(S_ENEMY,S_HEALTH,t-start);
     unsigned u=t-start,wait=revivalHold(g);
     if(u>=REV_WARNING_AT)u=u<REV_WARNING_AT+wait?REV_WARNING_AT:u-wait;
     return counterLens(sockets[S_ENEMY],S_ENEMY,u);
    }
   }
   if(g->action.actor==GP_PLAYER){
    if(t<45)return sockets[S_HOME];
    if(g->resolved&&g->action.target==GP_PLAYER&&g->event.shell==GP_BLANK&&t>=234)
     return pan(S_ENEMY,S_HOME,t-234);
    return pan(S_HOME,S_ENEMY,t-45);
   }
   return sockets[S_ENEMY];
  case CHOICE:return moveLens(g->startLens,sockets[S_ENEMY],t);
  case RAISE:return moveLens(g->startLens,sockets[S_HOME],t);
  case DEFEAT:return g->startLens;
  case PAYOUT:
   if(g->mode)return moveLens(g->startLens,sockets[S_YESNO],t);
   return moveLens(g->startLens,sockets[S_ENEMY],t);
  case PRIZE:return t<PRIZE_ZOOM?moveLens(g->startLens,sockets[S_ENEMY],t):pan(S_ENEMY,S_CASH,t-PRIZE_ZOOM);
  case PRIZE_OPEN:return CLIP(rig_prize,t);
  case ENDING:return rig_drive[t%T_DRIVE];
  default:return sockets[S_HOME];
 }
}
