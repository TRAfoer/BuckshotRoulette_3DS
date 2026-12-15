#pragma once
// Exercise the four intact prop takes and their handoffs to the open/broken state.
static void stockFrame(Game *g,unsigned frame){
 if(frame>=SHOTS*NFRAMES)return;
 int shot=stressShots[frame/NFRAMES].shot;
 if(shot!=36&&shot!=37&&shot!=48)return;
 unsigned key=shot==36?18:shot==37?3:(frame%NFRAMES<23?20:5);
 unsigned duration=segment(g,key,0);
 // Inspect the complete lens during the first half of each magnifier take.
 unsigned t=frame%NFRAMES;
 if(shot==48&&t>=23)t-=23;
 segment(g,key,t*(duration-1)/(NFRAMES-1));
}
