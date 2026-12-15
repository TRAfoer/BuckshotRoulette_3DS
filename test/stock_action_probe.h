#pragma once
// Check the actual player and dealer animation meshes, independent of the
// closed models. Sample the lead-in and the entire item action on both LCDs.
static void stockFrame(Game *g,unsigned frame){
 if(frame>=SHOTS*NFRAMES)return;
 int shot=stressShots[frame/NFRAMES].shot;
 if(shot!=36&&shot!=37&&shot!=48)return;
 unsigned key=shot==36?26:shot==37?11:19;
 unsigned duration=segment(g,key,0);
 segment(g,key,(frame%NFRAMES)*(duration-1)/(NFRAMES-1));
}
