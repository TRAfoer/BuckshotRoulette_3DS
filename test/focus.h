#pragma once
// Render-only stress variation. A different highlighted slot every frame,
// then nine consecutive held poses, five frames each, on the real renderer.
static void focusFrame(Game *g,unsigned frame){
 if(frame>=SHOTS*NFRAMES)return;
 int shot=stressShots[frame/NFRAMES].shot;
 unsigned n=frame%NFRAMES;
 if(shot==36)g->focus=1+n%8;
 if(shot==37)g->focus=(n&1)?2:7;
 if(shot==48){
  g->delivery=HOLDING;g->grant.item=1+n/5;
  g->deliveryStart=g->now-28;g->gridShown=g->gridFlashing=false;
 }
}
