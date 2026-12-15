#pragma once
// Test-only poses. Hold one item for five submitted frames to decouple LCD
// presentation from the emulated GPU. The first two poses differ in camera,
// owner, selection and detail level. The third visits the delivery pose.
static void stockFrame(Game *g,unsigned frame){
 if(frame>=SHOTS*NFRAMES)return;
 int shot=stressShots[frame/NFRAMES].shot;
 unsigned item=1+(frame%NFRAMES)/5;
#ifdef STOCK_MOTION
 // Sample the authored take / place / lift tracks, including in-between keys.
 unsigned phase=frame%5;
 if(shot==36||shot==37){
  segment(g,48,88);
  g->delivery=shot==36?TAKING:PLACING;g->focus=1;
  g->grant.item=item;g->deliveryStart=g->now-(phase*6+3);
  g->gridShown=g->gridFlashing=false;
 }else if(shot==48){
  segment(g,17+item,phase*5+1);
 }
#else
 if(shot==36||shot==37){
  g->screen=shot==36?CHOICE:DONOR;
  g->focus=shot==36?0:1;
  for(int side=0;side<2;side++)
   for(int i=0;i<8;i++)g->view.inventory[side][i]=1+(i+side)%9;
  g->view.inventory[shot==36?GP_PLAYER:GP_DEALER][1]=item;
 }else if(shot==48){
  g->delivery=HOLDING;g->grant.item=item;
  g->deliveryStart=g->now-28;g->gridShown=g->gridFlashing=false;
 }
#endif
}
