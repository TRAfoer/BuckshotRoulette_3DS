#pragma once
// Public presentation state is independent of the next round's concealed data.
// One reusable display object on each side, as in ShellEjectManager.
static inline bool itemAction(const Game *g,int item){
 return g->screen==ACT&&g->action.kind==PLAY_ACTION_ITEM&&(int)g->action.effect==item;
}
static inline unsigned cutAt(const Game *g){
 return impact(g);
}
static inline bool hasRecovery(const Game *g){
 return g->screen==ACT&&g->action.kind==PLAY_ACTION_SHOT&&g->sawnShot&&g->resolved&&
        !(g->event.killed&&g->action.target==GP_PLAYER);
}
static inline bool recovering(const Game *g){
 return hasRecovery(g)&&age(g)>=baseEnd(g);
}
static inline unsigned actionEnd(const Game *g){
 return baseEnd(g)+(hasRecovery(g)?180u:0u);
}
static inline unsigned segmentAlpha(const Game *g){
 if(itemAction(g,GP_HANDSAW))return age(g)<cutAt(g)?255:0;
 if(g->screen==ACT&&g->action.kind==PLAY_ACTION_SHOT&&g->sawnShot){
  if(!recovering(g))return 0;
  unsigned t=age(g)-baseEnd(g);
  return t<=36?0:t>=156?255:((t-36)*255+60)/120;
 }
 return g->view.sawed?0:255;
}
static inline unsigned propAlpha(const Game *g,const Loose *p){
 if(!p->track)return 0;
 if(!p->fading)return 255;
 unsigned d=g->now-p->fade;
 return d>=60?0:255-d*255/60;
}
static inline void fadeProp(Loose *p,unsigned at){
 if(p->track&&!p->fading){p->fading=true;p->fade=at;}
}
static inline void updateLoose(Game *g){
 if(g->screen==INDICATOR||g->screen==CLEAR_DECK||g->screen>=PAYOUT){
  for(int i=0;i<2;i++)fadeProp(&g->loose[i],g->origin);
 }
 for(int i=0;i<2;i++)if(!propAlpha(g,&g->loose[i]))g->loose[i]=(Loose){0};
 if(g->screen!=ACT)return;
 const PlayAction *a=&g->action;
 bool beer=itemAction(g,GP_BEER);
 if(!beer&&a->kind!=PLAY_ACTION_SHOT)return;
 bool player=a->actor==GP_PLAYER;
 unsigned t=age(g),when=impact(g);
 Loose *p=&g->loose[a->actor];
 unsigned fade=beer?(player?takeDelay(g)+84:0):(player?0:(a->target==GP_PLAYER?114:126));
 if(!g->emitted&&t>=fade)fadeProp(p,g->origin+fade);
 if(g->emitted||!g->resolved||g->event.shell==GP_UNKNOWN_SHELL)return;
 if(!beer){
  if(player)when=a->target==GP_PLAYER?(g->event.shell==GP_LIVE?impact(g):279):249;
  else if(!dealerHit(g))when+=24+(a->target==GP_PLAYER?66:62);
 }
 if(t>=when){
  *p=(Loose){.track=player?TOSS:beer?ASIDE:ACROSS,.color=g->event.shell,.at=g->origin+when};
  g->emitted=true;
 }
}

