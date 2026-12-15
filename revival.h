#pragma once
// DeathManager.Kill and MedicineDeath in 60 Hz ticks. The player RESET
// branch creates a timer but never awaits its timeout (see plan_hit).
enum {
 REV_BLACK=5, REV_SOUND=24, REV_OPEN=75, REV_PULL=REV_OPEN+36,
 REV_COUNTER=REV_PULL+24, REV_HIDE=REV_COUNTER+114,
 REV_WARNING_AT=90, REV_WARNING_LENGTH=180,
 REV_PILL_HUSH=183, REV_PILL_RESULT=264, REV_PILL_END=527
};
static inline bool medicineLoss(const Game *g){
 return g->screen==ACT&&g->action.kind==PLAY_ACTION_ITEM&&g->action.actor==GP_PLAYER&&
  g->action.effect==GP_MEDICINE&&g->resolved&&g->event.health_delta<0;
}
static inline bool playerRevival(const Game *g){
 return g->screen==ACT&&g->resolved&&!g->event.killed&&
  (medicineLoss(g)||(g->action.kind==PLAY_ACTION_SHOT&&g->action.target==GP_PLAYER&&g->event.shell==GP_LIVE));
}
static inline unsigned revivalStart(const Game *g){
 return impact(g)+(g->action.kind==PLAY_ACTION_SHOT?REV_BLACK:0);
}
static inline unsigned medicinePan(const Game *g){
 return REV_PILL_RESULT+(medicineLoss(g)&&!g->event.killed?REV_COUNTER:0);
}
static inline unsigned counterAfterHit(const Game *g){
 return g->action.target==GP_DEALER?132:REV_BLACK+REV_COUNTER;
}
// HealthCounter waits .8 s for the display, then .7 s before CAREFUL.
static inline void planReaction(Game *g){
 if(g->screen!=ACT||!g->resolved)return;
 bool returning=playerRevival(g)&&g->action.kind==PLAY_ACTION_SHOT;
 unsigned at=impact(g)+counterAfterHit(g)+REV_WARNING_AT;
 bool ready=!returning||age(g)>=at;
 play_dialogue_plan(&g->message,&g->policy,&g->view,&g->action,&g->event,g->now,false,ready);
 if(returning&&ready&&g->message.cue==PLAY_DIALOGUE_CAREFUL&&g->message.ticket==g->action.ticket.id)
  g->message.start=g->origin+at;
}
static inline unsigned revivalHold(const Game *g){
 return playerRevival(g)&&g->action.kind==PLAY_ACTION_SHOT&&g->message.cue==PLAY_DIALOGUE_CAREFUL&&
   g->message.epoch==g->view.epoch&&g->message.ticket==g->action.ticket.id?REV_WARNING_LENGTH:0;
}
// Return elapsed withdrawal time, or -1 outside the entire visible interval.
static inline int defibPose(const Game *g){
 if(!playerRevival(g))return -1;
 unsigned t=age(g)-revivalStart(g);
 if(t<REV_OPEN||t>=(medicineLoss(g)?REV_COUNTER:REV_HIDE+revivalHold(g)))return -1;
 return t<REV_PULL?0:t-REV_PULL>48?48:(int)(t-REV_PULL);
}
