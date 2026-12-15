#pragma once
// menu.scn snap: both orange lights fall from 400 to zero over 4 s.
// Map its first four seconds to the port's 60-tick start transition.
// The black overlay begins at 3.6 s. Credits retain their original times.
enum { MENU_SNAP=60, MENU_BLOCK=54, CREDIT_DARK=102, CREDIT_LIFT=7494, CREDIT_CLEAR=7758 };
static inline bool menuFront(const Game *g){
 return g->screen==MENU&&g->page==FRONT;
}
static inline unsigned menuWaterfallTime(const Game *g){
 return g->screen==FADE?g->fade.start:g->now;
}
static inline float menuLamps(const Game *g){
 unsigned t=g->now-g->fade.start;
 return t<MENU_SNAP?(MENU_SNAP-t)/(float)MENU_SNAP:0.f;
}
// A black ColorRect blends after posterization. Only its background is
// attenuated, so the scrolling credits and return button stay readable.
static inline unsigned menuVisibility(const Game *g){
 if(g->screen==FADE){
  unsigned t=g->now-g->fade.start,n=MENU_SNAP-MENU_BLOCK;
  return t<=MENU_BLOCK?255:t>=MENU_SNAP?0:((MENU_SNAP-t)*255+n/2)/n;
 }
 if(g->screen==MENU&&g->page==CREDITS){
  unsigned t=g->now-g->menuSince,n=CREDIT_CLEAR-CREDIT_LIFT;
  if(t<CREDIT_DARK)return ((CREDIT_DARK-t)*255+CREDIT_DARK/2)/CREDIT_DARK;
  if(t<CREDIT_LIFT)return 0;
  if(t<CREDIT_CLEAR)return ((t-CREDIT_LIFT)*255+n/2)/n;
 }
 return 255;
}
