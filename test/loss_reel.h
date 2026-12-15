#pragma once
#include "loss_setup.h"
// Each camera cut seeks to a real session ticket. Only the skip between
// independent examples and the two heaven inputs are specific to this reel.
static void lossReel(Game *g,unsigned dt){
 static unsigned part;
 bool next=!part||(part<=3&&g->screen==ENTRY&&age(g)>=(part==3?156u:105u))||
           (part==4&&g->screen==CLEAR_DECK&&age(g)>=16);
 if(next){
  static const unsigned clips[][4]={
   {4,0,1,DEALER_END},{1,0,2,DEALER_END},{2,1,0,PLAYER_END},
   {1,0,0,ROUND_WIN},{9,0,2,FINAL_WIN}
  };
  const unsigned *clip=clips[part++];
  unsigned now=g->now;
  if(!seekImpact(g,clip[0],clip[1],clip[2],clip[3])){failure(g,32);return;}
  g->now=now;g->origin=now-impact(g)+104;g->exposureKind=0;
  memset(g->loose,0,sizeof g->loose);
  strcpy(g->name,part==4?"WILLIW":part==5?"AB":"WILL");
  if(part>=4){
   // Start immediately before the two distinct winner readouts.
   g->origin=now-impact(g);actionStep(g);
   g->slowActive=false;
   g->origin=now-impact(g)-(part==4?BATCH_WIN-30:BATCH_FINAL-30);
  }
 }
 int key=0;
 if(g->screen==HEAVEN){
  if(!g->heavenPhase&&age(g)>=HEAVEN_DOOR+62)key=ACCEPT;
  if(g->heavenPhase==1){
   if(age(g)>=HEAVEN_CHOICE+108)key=ACCEPT;
   else if(age(g)>=HEAVEN_CHOICE+76)key=UP;
   else if(age(g)>=HEAVEN_CHOICE+36)key=DOWN;
  }
 }
 update(g,(Input){key,-1,-1},dt,100+part);
 char msg[148];
 int n=snprintf(msg,sizeof msg,"R26LOSS %u %u %d %u %u %d %d %d %u %d %d %d\n",part,g->now,g->screen,
  age(g),g->heavenPhase,g->focus,g->fx,g->counterFx,g->view.major_round,lowerScene(g),g->greeting,g->view.health[GP_PLAYER]);
 if(n>0&&n<(int)sizeof msg)svcOutputDebugString(msg,n);
}
