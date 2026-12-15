#pragma once
// Source times in 60 Hz ticks, starting on RoundManager.RoundIndicator.
enum { ROUND_FRAME=48,ROUND_FIRST=96,ROUND_END=216,BLINK_TIME=36,BLINK_PEAK=18 };
static inline bool fastLoad(const Game *g){return g->mode||g->view.major_round>0;}
static inline unsigned loadLead(const Game *g){return fastLoad(g)?0:48;}
static inline unsigned spokenAt(const Game *g){return loadLead(g)+66;}
static inline unsigned spokenHold(const Game *g){return !g->mode&&g->readLines<3?180:0;}
static inline unsigned returnHomeAt(const Game *g){
 const GpLoadConfig *v=&g->view.upcoming_load;
 unsigned n=v->live+v->blank;
 return spokenHold(g)+((fastLoad(g)?1242+n*102:1872+n*192)+5)/10;
}
static inline unsigned countAt(const Game *g,unsigned index){
 return spokenAt(g)+spokenHold(g)+((fastLoad(g)?102:192)*index+5)/10;
}
static inline bool finalIntro(const Game *g){
 return !g->mode&&g->view.major_round==2&&!g->view.load_index;
}
static inline unsigned showdownEnd(const Game *g){return g->lessons&READ_SHOWDOWN?216:804;}
// DefibCutter.InitialSetup, in 60 Hz ticks. Round the cumulative 90 ms
// line spacing, keeping all five labels locked to their respective cues.
enum { CONSOLE_RISE=36, CONSOLE_CLOSEUP=252, CONSOLE_BACK=417, CONSOLE_OPEN=453,
       CONSOLE_MOVE=483, CONSOLE_DETAIL=519, CONSOLE_HOME=627, CONSOLE_END=663 };
static const unsigned consoleLineAt[5]={366,371,377,382,388};
static inline bool consoleActive(const Game *g){
 return !g->mode&&g->view.major_round==2&&(g->screen==CONSOLE_SETUP||g->consoleReady);
}
static inline bool firstItems(const Game *g){return !g->mode&&!g->itemsRead;}
// At 144 ticks the panels are back in place. The remaining .6 s of
// ItemManager's .8 + 1.4 + .8 s sequence overlaps the lower LCD slide.
enum { CLEAR_END=144, CASE_AFTER_CLEAR=180-CLEAR_END };
static inline unsigned caseOpenAt(const Game *g){
 return firstItems(g)?276:g->previous==CLEAR_DECK?CASE_AFTER_CLEAR:48;
}
static inline unsigned deckAt(const Game *g){return caseOpenAt(g)+48;}
static inline unsigned deckTime(const Game *g){
 if(g->deckOpen)return SHOW_TICKS;
 if(g->screen!=CASE_OPEN||age(g)<=deckAt(g))return 0;
 unsigned t=age(g)-deckAt(g);
 return t<SHOW_TICKS?t:SHOW_TICKS;
}
static inline unsigned offerAt(const Game *g){return caseOpenAt(g)+144;}
static inline unsigned caseEnd(const Game *g){return offerAt(g)+(firstItems(g)?300:finalIntro(g)&&!(g->lessons&READ_FINAL_ITEMS)?150:0);}
static inline unsigned gridLight(const Game *g){
 if(!g->gridFlashing||g->screen!=GRANT)return 0;
 unsigned t=g->now-g->gridStart;
 if(t>=24)return 0;
 t%=12;
 return ((t>6?12-t:t)*255+3)/6;
}
static inline bool quietTray(const Game *g){return g->mode||g->view.major_round==2;}
static inline unsigned trayLength(const Game *g){
 return quietTray(g)&&(g->mode||g->drillRead)?138:210;
}
static inline unsigned trayToneAt(unsigned i){return (222+42*i+5)/10;}
static inline unsigned previewCount(const Game *g){
 unsigned n=g->view.upcoming_load.live+g->view.upcoming_load.blank;
 return n>8?8:n;
}
// A separate public permutation. Never advance or copy the session's hidden sequence.
static inline void arrangeTray(Game *g){
 unsigned n=previewCount(g);
 for(unsigned i=0;i<n;i++)g->tray[i]=i<g->view.upcoming_load.live?GP_LIVE:GP_BLANK;
 if(!g->view.upcoming_load.shuffle_display)return;
 uint32_t r=g->seed^(0x9e3779b9u*(1+g->view.reload_count))^g->origin;
 for(unsigned i=n;i>1;i--){
  r=1664525u*r+1013904223u;
  unsigned j=(uint64_t)r*i>>32;
  uint8_t v=g->tray[j];g->tray[j]=g->tray[i-1];g->tray[i-1]=v;
 }
}
static inline bool trayRed(const Game *g,unsigned i){
 return g->view.upcoming_load.shuffle_display?g->tray[i]==GP_LIVE:i<g->view.upcoming_load.live;
}
static inline unsigned closeAt(const Game *g){
 if(g->screen==CLOSE_FLAP)return age(g);
 if(g->screen==LOADING&&fastLoad(g))return age(g)+12;
 return 60;
}
static inline bool trayOnScreen(const Game *g){return g->screen==REVEAL||closeAt(g)<18;}
static inline int blinkStrength(unsigned t){
 unsigned q=t%BLINK_TIME;
 return q>BLINK_PEAK?BLINK_TIME-q:q;
}
static inline bool crossed(unsigned t,unsigned dt,unsigned cue){return t>=cue&&t-cue<dt;}

static inline int consoleCue(unsigned t,unsigned dt){
 if(crossed(t,dt,CONSOLE_MOVE))return PA_SFX_DEFIB_BLADE_MOVE;
 if(crossed(t,dt,CONSOLE_OPEN))return PA_SFX_DEFIB_BLADE_OPEN;
 for(unsigned i=0;i<5;i++)if(crossed(t,dt,consoleLineAt[i]))return PA_SFX_DEFIB_CONSOLE_BEEP;
 if(crossed(t,dt,CONSOLE_CLOSEUP))return PA_SFX_DEFIB_BOOTUP;
 if(crossed(t,dt,CONSOLE_RISE))return PA_SFX_DEFIB_MOTOR;
 return -1;
}
