#pragma once
// ShellSpawner pans for .5 s. HealthCounter.Bootup then lights the frame and
// names, waits .85 s, and only then calls UpdateDisplay.
enum { LCD_BOOT=30, LCD_CHARGE=81, LCD_BEAT=48 };
typedef struct {
 bool on,broken[2],error[2],skulls,winner;
 unsigned charge[2];
 unsigned roundNumber,lamp;bool endless;
} Counter;
static inline bool thirdPanel(const Game *g){return !g->mode&&g->view.major_round==2;}
static inline unsigned counterAt(const Game *g){
 if(g->screen==COUNTER)return LCD_CHARGE;
 if(g->screen!=ACT||!g->resolved)return 0;
 const PlayAction *a=&g->action;
 if(a->kind==PLAY_ACTION_SHOT&&g->event.shell==GP_LIVE)
  return impact(g)+counterAfterHit(g)+LCD_BEAT;
 if(itemAction(g,GP_CIGARETTES)||itemAction(g,GP_MEDICINE)){
  if(a->actor==GP_DEALER)return dealerHealthAt(g)+LCD_BEAT;
  return takeDelay(g)+(a->effect==GP_MEDICINE?medicinePan(g):174)+LCD_BEAT;
 }
 return 0;
}
static inline bool faultPulse(unsigned t,bool fresh){
 return t<3||(t>=6&&t<13)||(fresh&&t>=16&&t<19);
}
static inline Counter counterState(const Game *g){
 unsigned t=age(g),cue=counterAt(g);
 Counter c={0};
 if(dealerHit(g)&&g->event.killed&&t>=impact(g)+BATCH_OFF){
  unsigned elapsed=t-impact(g);
  c.winner=g->view.major_round<2&&elapsed>=BATCH_WIN&&elapsed<BATCH_DONE;
  if(g->view.major_round==2&&elapsed<BATCH_FINAL){
   c.on=c.broken[0]=c.broken[1]=true;
   c.error[0]=c.error[1]=faultPulse(elapsed-BATCH_OFF,false);
  }
  return c;
 }
 if(g->screen==INDICATOR){
  if(t>=ROUND_FRAME&&t<ROUND_END){
   c.roundNumber=1+g->view.major_round%3;
   c.endless=g->mode!=0;
   c.lamp=t<ROUND_FIRST?0:(unsigned)blinkStrength(t-ROUND_FIRST);
  }
  return c;
 }
 c.on=g->screen==COUNTER?t>=LCD_BOOT:
      (g->screen>=PREVIEW&&g->screen<PAYOUT)||(g->view.load_index&&g->screen>=LOAD&&g->screen<COUNTER);
 if(!c.on||(g->screen==COUNTER&&t<LCD_CHARGE))return c;
 c.skulls=thirdPanel(g);
 for(int s=0;s<2;s++){
  bool first=cue&&t<cue;
  bool now=g->screen==ACT&&g->event.wire_cut_now[s];
  c.broken[s]=g->view.wire_cut[s]&&!(first&&now);
  if(c.broken[s]){
   if(cue&&!first&&(now||(g->action.kind==PLAY_ACTION_SHOT?(int)g->action.target:(int)g->action.actor)==s))
    c.error[s]=faultPulse(t-cue,now);
   continue;
  }
  c.charge[s]=first?g->priorHealth[s]:g->view.health[s];
  // Native flicker digit targets the first charge mesh only.
  if(c.charge[s]==1&&!c.skulls&&(g->now-g->flickerAt[s])%36>=18)c.charge[s]=0;
 }
 return c;
}
static inline void counterTick(Game *g,unsigned dt){
 unsigned t=age(g),cue=counterAt(g);
 if(g->screen==COUNTER&&t>=LCD_BOOT&&t-dt<LCD_BOOT)g->counterFx=PA_SFX_HEALTH_COUNTER_BOOTUP;
 if(!cue||t<cue)return;
 unsigned d=t-cue;
 if(d<dt){
  for(int i=0;i<2;i++)if(g->view.health[i]==1&&(g->priorHealth[i]!=1||g->screen==COUNTER))
   g->flickerAt[i]=g->origin+cue;
  if(g->screen==COUNTER||g->event.health_delta>0)g->counterFx=PA_SFX_HEALTH_COUNTER_BEEP2;
  else if(g->action.kind==PLAY_ACTION_SHOT||g->event.health_delta<0)
   g->counterFx=PA_SFX_HEALTH_COUNTER_REDUCE_HEALTH;
 }
 if(g->screen!=ACT)return;
 int side=g->action.kind==PLAY_ACTION_SHOT?g->action.target:g->action.actor;
 if(side<0||side>=2||!g->view.wire_cut[side])return;
 bool fresh=g->event.wire_cut_now[side];
 unsigned offsets[]={0,6,13,16,19};
 for(int i=0;i<5;i++){
  if(fresh?i==2:i>=3)continue;
  if(d>=offsets[i]&&d-offsets[i]<dt)g->counterFx=PA_SFX_HEALTH_COUNTER_ERROR1+(i%4);
 }
}
