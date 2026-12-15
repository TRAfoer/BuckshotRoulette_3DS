// Test-only schedule. It drives the same draw, lens, cue and clock code as the SD build.
#pragma once
static unsigned segment(Game *g,int k,unsigned t){
 g->deckOpen=true;g->exitingCar=false;g->mode=0;g->readLines=3;g->itemsRead=true;g->drillRead=false;g->gridShown=g->gridFlashing=g->consoleReady=false;g->lessons=0;
 g->screen=ACT;g->previous=THINK;g->origin=g->now-t;
 g->startLens=sockets[S_ENEMY];g->cuffSide=GP_DEALER;
 g->event=(PlayEvent){0};g->action=(PlayAction){.actor=GP_DEALER,.stolen_slot=-1};
 g->sawnShot=g->emitted=g->resolved=g->returning=g->badMedicine=g->changedFace=false;
 g->view=(PlayView){.max_health=4,.health={3,3},.major_round=1,.upcoming_load={.live=4,.blank=4}};
 g->priorHealth[0]=g->priorHealth[1]=3;
 strcpy(g->name,"AB");
 if(k==0){g->screen=REVEAL;g->startLens=sockets[S_TRAY];return 125;}
 if(k==1){g->screen=CLOSE_FLAP;g->startLens=sockets[S_TRAY];return 12;}
 if(k==2){g->screen=LOADING;g->startLens=sockets[S_TRAY];return returnHomeAt(g)+PAN_TICKS;}
 if(k==13||k==14){
  g->screen=CHECK_CUFF;g->view.cuffed[GP_DEALER]=k==13;
  return 2*(k==13?actor_check.n:actor_release.n);
 }
 if(k==15||k==16||k==17){
  g->action.kind=PLAY_ACTION_SHOT;
  g->action.actor=k==17?GP_PLAYER:GP_DEALER;
  g->action.target=k==15?GP_PLAYER:GP_DEALER;
  g->view.cuffed[GP_DEALER]=k==17;
  g->resolved=t>=impact(g);
  g->event.shell=k==17?GP_LIVE:GP_BLANK;
  g->changedFace=dealerHit(g);
  if(g->changedFace)g->view.health[GP_DEALER]=2;
  if(k==17)return impact(g)+246+2*actor_arriveCuffed.n-30;
  return actionEnd(g);
 }
 if(k==28){
  g->screen=LOAD;g->returning=true;g->changedFace=true;
  return actor_arrive.n*2-30+PAN_TICKS;
 }
 if(k==29||k==30){
  g->screen=CHECK_CUFF;g->cuffSide=GP_PLAYER;g->view.cuffed[GP_PLAYER]=k==29;
  return 84;
 }
 if(k==31&&t<293){
  g->action=(PlayAction){.kind=PLAY_ACTION_ITEM,.actor=GP_PLAYER,.effect=GP_HANDSAW,.item=GP_HANDSAW,.slot=1,.stolen_slot=-1};
  g->previous=CHOICE;g->resolved=t>=impact(g);g->view.sawed=g->resolved;
  if(!g->resolved)g->view.inventory[GP_PLAYER][1]=GP_HANDSAW;
  return 419;
 }
 if(k==31||k==33){
  g->screen=CHOICE;g->view.sawed=k==31;
  g->startLens=k==31?sockets[S_HOME]:sockets[S_ENEMY];if(k==31)g->origin+=293;return k==31?419:126;
 }
 if(k==32){
  g->sawnShot=true;g->action.kind=PLAY_ACTION_SHOT;g->action.actor=GP_PLAYER;
  g->action.target=GP_DEALER;g->event.shell=GP_BLANK;
  g->resolved=t>=impact(g);g->view.sawed=!g->resolved;
  return baseEnd(g)+180;
 }
 if(k==34||k==35){
  g->action=(PlayAction){.kind=PLAY_ACTION_ITEM,.actor=GP_DEALER,.slot=k==34?0:6,.item=GP_PHONE,.effect=GP_PHONE,.stolen_slot=-1};
  g->view.inventory[GP_DEALER][g->action.slot]=GP_PHONE;
  return useTicks(g);
 }
 if(k==36||k==37){
  g->screen=CHOICE;g->view.sawed=k==37;g->focus=0;
  for(int side=0;side<2;side++)for(int i=0;i<8;i++)
   if(k==36||i==1||i==6)g->view.inventory[side][i]=1+(i+side)%9;
  return 240;
 }
 if(k>=38&&k<=40){
  g->screen=COUNTER;g->startLens=sockets[S_HOME];
  g->view.major_round=k==39?2:0;
  g->view.max_health=k==38?4:k==39?3:2;
  g->view.health[0]=k==38?4:k==39?3:1;
  g->view.health[1]=g->view.max_health;
  g->flickerAt[0]=g->origin+LCD_CHARGE;
  return k==40?210:172;
 }
 if(k>=41&&k<=44){
  g->screen=INDICATOR;g->view.major_round=k==44?0:k-41;
  g->mode=k==44;g->startLens=sockets[S_HOME];return ROUND_END;
 }
 if(k==45||k==46){
  g->screen=REVEAL;g->startLens=sockets[S_TRAY];g->view.major_round=2;
  g->view.load_index=k==46;
  g->drillRead=k==46;g->view.upcoming_load.shuffle_display=k==46;
  if(k==46){unsigned original=g->seed;g->seed=3288;arrangeTray(g);g->seed=original;}
  return trayLength(g);
 }
 if(k==47){
  g->screen=CASE_OPEN;g->startLens=sockets[S_HEALTH];g->itemsRead=false;
  g->view.grants_each=2;return caseEnd(g);
 }
 if(k==48){
  g->screen=GRANT;g->grant.item=GP_PHONE;g->view.grants_each=2;
  g->delivery=t<36?WAIT_INTAKE:t<63?TAKING:t<110?HOLDING:PLACING;
  g->deliveryStart=g->origin+(t<110?36:110);g->gridShown=g->gridFlashing=t>=51;
  g->gridStart=g->origin+51;g->focus=1;return 138;
 }
 if(k==49){
  g->screen=SHOWDOWN;g->view.major_round=2;g->startLens=sockets[S_HEALTH];return 804;
 }
 if(k==50){
  g->screen=LOADING;g->view.major_round=0;g->view.load_index=1;g->readLines=2;
  g->view.upcoming_load=(GpLoadConfig){.live=3,.blank=2};
  return returnHomeAt(g)+PAN_TICKS;
 }
 if(k==51){
  g->screen=CONSOLE_SETUP;g->view.major_round=2;g->startLens=sockets[S_ENEMY];return CONSOLE_END;
 }
 if(k==52){
  g->screen=SHOWDOWN;g->view.major_round=2;g->startLens=sockets[S_HEALTH];g->lessons=READ_SHOWDOWN;return showdownEnd(g);
 }
 g->latchMask=0;
 if(k==53){
  g->screen=PRIZE;g->view.major_round=2;
  g->latchAt[0]=g->origin+510;g->latchAt[1]=g->origin+555;
  g->latchMask=t<510?0:t<555?1:3;g->focus=g->latchMask==1;
  return 620;
 }
 if(k==54){
  g->screen=PRIZE_OPEN;g->view.major_round=2;g->latchMask=3;
  g->latchAt[0]=g->origin-110;g->latchAt[1]=g->origin-65;
  return T_PRIZE;
 }
 if(k==55){
  g->screen=ENDING;g->view.shots_fired=17;
  g->view.stats=(PlaySessionStats){.shells_ejected=6,.doors_kicked=2,.cigarettes_smoked=3,.beer_ml=660};
  g->payout=(PlayPayout){.amount=68350,.start_tick=g->origin,.active=true};
  g->exitingCar=t>=CAR_LABELS+640;
  g->endingExitAt=g->origin+CAR_LABELS+640;
  return CAR_LABELS+640+CAR_EXIT;
 }
 if(k==57){
  g->resolved=true;g->event=(PlayEvent){.killed=true,.shell=GP_LIVE};
  g->action=(PlayAction){.kind=PLAY_ACTION_SHOT,.actor=GP_PLAYER,.target=GP_DEALER};
  g->origin-=impact(g)+BATCH_WIN;
  return 114;
 }
 if(k==56){
  g->screen=PAYOUT;g->mode=1;g->focus=t>=468;
  g->payout=(PlayPayout){.before=51000,.amount=102000,.start_tick=g->origin,.active=true,.endless=g->mode};
  return 540;
 }
 if(k>=58){g->screen=THINK;return 0;}
 int item=k==27?GP_MAGNIFIER:k==12?GP_MEDICINE:k<12?k-2:k-17;
 int side=k<=12?GP_DEALER:GP_PLAYER;
 int slot=(item*3)%8,stolen=(k==10)?3:-1;
 g->badMedicine=k==12;
 g->previous=side==GP_DEALER?THINK:CHOICE;
 g->action=(PlayAction){.kind=item==GP_ADRENALINE?PLAY_ACTION_ADRENALINE_PRELUDE:PLAY_ACTION_ITEM,
     .actor=side,.effect=item,.item=item,.slot=slot,.stolen_slot=stolen};
 g->view.inventory[stolen<0?side:GP_PLAYER][stolen<0?slot:stolen]=item;
 g->resolved=t>=impact(g);
 if(g->resolved){
  g->view.inventory[stolen<0?side:GP_PLAYER][stolen<0?slot:stolen]=0;
  if(item==GP_HANDSAW)g->view.sawed=true;
  if(item==GP_BEER||item==GP_MAGNIFIER)g->event.shell=k==27?GP_LIVE:GP_BLANK;
  if(item==GP_MEDICINE||item==GP_CIGARETTES){
   g->event.health_delta=g->badMedicine?-1:1;
   g->view.health[side]+=g->event.health_delta;
  }
  if(item==GP_HANDCUFFS)g->view.cuffed[1-side]=true;
 }
 return useTicks(g);
}
#ifdef __3DS__
#include "tempo_reel.h"
#ifdef DONOR_REEL
#include "donor_reel.h"
#endif
#ifdef REVIVAL_REEL
#include "revival_reel.h"
#endif
#ifdef LOSS_REEL
#include "loss_reel.h"
#endif
#endif
static void rehearsal(Game *g,Input in,unsigned dt){
 if(in.key&(PAUSE|BACK|START)){g->quit=true;return;}
#ifdef __3DS__
#ifdef REVIVAL_REEL
 revivalReel(g,dt);return;
#endif
#ifdef LOSS_REEL
 lossReel(g,dt);return;
#endif
#ifdef DONOR_REEL
 donorReel(g,dt);return;
#endif
 if(tempoReel(g,in,dt))return;
#endif
 g->now+=dt;
 unsigned t=g->now;
 for(int k=0;;k++){
  unsigned n=segment(g,k,t);
  if(n==0||t<n){
   // Rehearsal is composed of independent clips, plus a linked recovery example.
   memset(g->loose,0,sizeof g->loose);
   if(k>=33&&k<=37)g->loose[GP_PLAYER]=(Loose){.track=TOSS,.color=GP_BLANK,.at=g->origin-200};
#ifdef CONTACT_QA
   omitContacts=k>=36&&k<=37&&t<120;
#endif
   g->fx=g->screen==CONSOLE_SETUP?consoleCue(t,dt):-1;
   if(g->screen==PRIZE){
    if(t<dt)g->fx=PA_SFX_BRIEFCASE_MACHINE_FULL_1_71S_MACHINE_MOVE_START;
    if(crossed(t,dt,510))g->fx=PA_SFX_BRIEFCASE_LATCH1;
    if(crossed(t,dt,555))g->fx=PA_SFX_BRIEFCASE_LATCH2;
   }
   if(g->screen==PRIZE_OPEN&&t<dt)g->fx=PA_SFX_OPEN_BRIEFCASE;
   updateLoose(g);
   break;
  }
  t-=n;
 }
}

