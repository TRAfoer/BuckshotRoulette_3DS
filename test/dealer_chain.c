// Exercise the single-player animation scheduler through production session tickets.
#include "game.h"
#include <assert.h>
#include <stdio.h>

static unsigned continuations, repeats, changes, afterItems, empty;
static unsigned forced[2], checks[2], releases[2], wrap;

static bool sameTicket(PlayTicket a,PlayTicket b){
 return a.id==b.id&&a.epoch==b.epoch;
}
static void step(Game *g,unsigned dt,int key){
 unsigned before=g->now;
 update(g,(Input){key,-1,-1},dt,0);
 assert(g->screen!=ERROR_VIEW);
 if(g->now<before)wrap++;
}
static void pauseHere(Game *g){
 unsigned now=g->now,elapsed=age(g);
 PlayTicket ticket=g->action.ticket;
 step(g,2,PAUSE);assert(g->paused);
 step(g,8,0);step(g,3,ACCEPT);
 assert(!g->paused&&g->now==now&&age(g)==elapsed&&sameTicket(ticket,g->action.ticket));
}

static void checkRelease(Game *g){
 int side=g->cuffSide;
 bool forcedRelease=g->clearingCuffs;
 bool check=!forcedRelease&&g->view.cuffed[side];
 unsigned cue=side==GP_PLAYER?36u:18u;
 unsigned end=side==GP_PLAYER?84u:forcedRelease?46u:check?60u:66u;
 PlayTicket ticket=g->action.ticket;
 assert(age(g)==0);
 if(forcedRelease){
  assert(g->view.phase==GP_NEED_LOAD&&g->view.pending==PLAY_ACTION_LOAD&&g->view.cuffed[side]);
  for(int owner=0;owner<2;owner++)for(int slot=0;slot<8;slot++)
   assert(visibleStock(g,owner,slot)==g->oldStock[owner][slot]);
  if(side==GP_PLAYER)assert(!g->view.cuffed[GP_DEALER]);
  forced[side]++;
 }else if(check)checks[side]++;
 else releases[side]++;
 step(g,cue-1,0);
 if(forcedRelease)assert(g->view.cuffed[side]);
 pauseHere(g);
 step(g,1+g->seed%9,0);
 assert(g->view.cuffed[side]==check);
 Acting a=actingAt(g);
 if(side==GP_PLAYER)
  assert(a.prop.take.first==(check?actor_playerCheck:actor_playerRelease).first);
 else assert(a.actor.take.first==(check?actor_check:actor_release).first);
 step(g,end-age(g)-1,0);
 assert(g->screen==CHECK_CUFF&&age(g)==end-1&&g->cuffSide==side);
 step(g,1,0);
 if(forcedRelease){
  assert(sameTicket(g->action.ticket,ticket)&&g->view.pending==PLAY_ACTION_LOAD);
  assert(!g->view.cuffed[side]&&!g->view.cuff_skipped[side]);
  if(g->clearingCuffs)assert(side==GP_DEALER&&g->cuffSide==GP_PLAYER&&g->screen==CHECK_CUFF);
  else assert(g->screen==CLEAR_DECK||g->screen==CASE_OPEN||g->screen==PREVIEW||g->screen==COUNTER||g->screen==SHOWDOWN);
 }else assert(!g->clearingCuffs&&(g->screen==CHOICE||g->screen==THINK));
}
static void checkContinuation(Game *g){
 // Original EndDealerTurn reaches the next decision at .4 + 1.7 seconds.
 PlayTicket prior=g->action.ticket;
 bool chained=g->dealerCarry;
 unsigned when=impact(g)+126;
 assert(actionEnd(g)==when&&age(g)==impact(g));
 step(g,125,0);
 assert(g->screen==ACT&&g->resolved&&age(g)==when-1);
 assert(actingAt(g).actor.take.first==actor_recoverSelf.first);
 unsigned oldCount=g->view.shots_fired;
 pauseHere(g);
 // A frame can land several ticks beyond the transition. Decide only once.
 step(g,1+continuations%9,0);
 assert(g->dealerCarry&&g->action.actor==GP_DEALER);
 assert(!sameTicket(prior,g->action.ticket)&&g->view.shots_fired==oldCount);
 assert(!play_session_finish_shown(g->session,prior));
 assert(g->view.pending==g->action.kind);
 continuations++;
 if(chained)repeats++;
 if(g->screen==THINK){
  changes++;
  PlayTicket queued=g->action.ticket;
  assert(g->action.kind!=PLAY_ACTION_SHOT&&age(g)==0);
  assert(!g->resolved&&!g->emitted&&g->event.action.kind==PLAY_ACTION_NONE);
  pauseHere(g);
  step(g,26,0);
  assert(g->screen==THINK&&g->dealerCarry&&sameTicket(queued,g->action.ticket));
  step(g,1+changes%9,0);
  assert(g->screen==ACT&&!g->dealerCarry&&!g->resolved&&age(g)==0);
  assert(sameTicket(queued,g->action.ticket));
  return;
 }
 assert(g->screen==ACT&&g->action.kind==PLAY_ACTION_SHOT&&!g->resolved);
 assert(age(g)==54&&g->fx<0);
 pauseHere(g);
 unsigned turn=g->action.target==GP_DEALER?126u:114u;
 for(;age(g)<turn;step(g,1,0)){
  Acting a=actingAt(g);
  assert(a.actor.take.first==actor_recoverSelf.first&&a.actor.t==102);
  assert(headAt(g,a,NULL).take.first==actor_recoverSelf.first);
  assert(g->fx!=PA_SFX_CRACK1&&g->view.shots_fired==oldCount);
 }
 assert(actingAt(g).actor.take.first==
        (g->action.target==GP_DEALER?actor_faceSelf:actor_facePlayer).first);
 assert(actingAt(g).actor.t==0);
}
static void run(unsigned seed){
 Game state;
 Game *g=&state;
 setup(g,seed);
 assert(g->session);
 g->mode=seed&1;
 assert(play_session_restart_mode(g->session,seed,(PlayMode)g->mode));
 g->now=~0u-3000;
 g->readLines=3;
 g->itemsRead=g->gridShown=g->drillRead=true;
 refreshView(g);dispatch(g);
 for(int guard=0;guard<20000;guard++){
  if(g->screen==PAYOUT||g->screen==DEFEAT){
   play_session_destroy(g->session);
   return;
  }
  if(g->screen==CHECK_CUFF){checkRelease(g);continue;}
  if(g->screen==ACT){
   if(g->action.kind==PLAY_ACTION_ADRENALINE_PRELUDE){
    PlayTicket ticket=g->action.ticket;
    step(g,useTicks(g),0);
    assert(sameTicket(ticket,g->action.ticket));
    assert(g->screen==DONOR||(g->screen==ACT&&g->action.kind==PLAY_ACTION_ITEM));
    continue;
   }
   if(!g->resolved){
    unsigned len=impact(g);
    assert(age(g)<=len);
    step(g,len-age(g),0);
    if(g->screen==DEFEAT){
     assert(!age(g)&&g->view.phase==GP_LOST&&!g->view.health[GP_PLAYER]);
     continue;
    }
    assert(g->screen==ACT&&g->resolved);
    if(g->action.kind==PLAY_ACTION_SHOT&&g->action.actor==GP_DEALER&&
       g->action.target==GP_DEALER&&g->event.shell==GP_BLANK&&!g->sawnShot){
     if(g->view.ammo_remaining){
      checkContinuation(g);
      continue;
     }
     assert(actionEnd(g)==len+192);
     empty++;
    }
   }
   bool item=g->action.actor==GP_DEALER&&g->action.kind==PLAY_ACTION_ITEM;
   PlayTicket prior=g->action.ticket;
   assert(actionEnd(g)>=age(g));
   step(g,actionEnd(g)-age(g),0);
   if(item&&g->screen==ACT){
    assert(!sameTicket(prior,g->action.ticket)&&!g->resolved&&!g->dealerCarry);
    assert(g->action.actor==GP_DEALER&&age(g)==0);
    afterItems++;
   }else if(item)assert(g->screen!=THINK);
   continue;
  }
  if(g->screen==THINK){
   assert(!g->dealerCarry);
   step(g,51,0);assert(g->screen==THINK);
   step(g,1,0);assert(g->screen==ACT&&age(g)==0);
   continue;
  }
  if(g->screen==CHOICE&&(seed&2)){
   for(int s=0;s<8;s++)if(play_session_can_player_item(g->session,s)){g->focus=s+1;break;}
  }
  int key=g->screen==CHOICE||g->screen==AIM||g->screen==GRANT||g->screen==DONOR?ACCEPT:0;
  step(g,41,key);
 }
 assert(0&&"non-terminating turn");
}
int main(void){
 for(unsigned seed=1;seed<=256;seed++)run(seed);
 printf("continuations %u repeated %u switching %u item transitions %u empty %u wrap %u\n",
        continuations,repeats,changes,afterItems,empty,wrap);
 assert(continuations&&repeats&&changes&&afterItems&&empty&&wrap);
 for(int s=0;s<2;s++){
  printf("side %d checks %u releases %u forced %u\n",s,checks[s],releases[s],forced[s]);
  assert(checks[s]&&releases[s]&&forced[s]);
 }
 return 0;
}
