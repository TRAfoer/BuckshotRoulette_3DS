#pragma once
#include "build/kickoff.h"

// Camera-space units are LCD pixels at the centre of each mesh. Use the
// same touch anchors as the original bracket sprites. The 320-pixel focal
// length gives a little perspective to the side edge, handle and cap.
enum { ENTRY_FOCAL=320 };
typedef struct {
 float view[3][4],fill,gain;
 int x,y;
} EntryControl;

static inline bool entryControl(const Game *g,unsigned role,EntryControl *out){
 bool bath=g->entrance.phase==PLAY_ENTRANCE_BATHROOM;
 if(g->screen!=ENTRY||!lowerScene(g))return false;
 if(role==3){
  if(!pairedEntry(g))return false;
  // Face the centre of the authored paper label towards the player.
  // The cap and body span 0..4.877 in bottle-local Y.
  const float c=.8660254f,s=.5f,a=.99254615f,b=.12186934f,k=17.9f;
  *out=(EntryControl){.view={
    {k*c,0,k*s,0},
    {k*s*b,k*a,-k*c*b,-k*a*2.4385f},
    {-k*s*a,k*b,k*c*a,-ENTRY_FOCAL-k*b*2.4385f}},
    .x=entryPillX(),.y=entryPillY(),.fill=.09f,.gain=1.29f};
  return true;
 }
 if(role!=1)return false;
 // Rotate the actual closed hinge transform 14 degrees towards the
 // handle. Preserve its non-uniform scale, including the slab thickness.
 const float *pose=bath?kickBathDoor[0]:kickBackDoor[0];
 const float c=.97029573f,s=.24192190f,k=7.8f;
 *out=(EntryControl){.x=entryDoorX(g),.y=entryDoorY(g),
                     .fill=bath?.31f:.44f,.gain=bath?1.74f:1.93f};
 for(int col=0;col<3;col++){
  float x=pose[8+col],z=-pose[col];
  out->view[0][col]=k*(c*x+s*z);
  out->view[1][col]=k*pose[4+col];
  out->view[2][col]=k*(-s*x+c*z);
 }
 // Both source door leaves are hinged at Z=0 with the far edge at
 // -967/1024, and X ranges from 0 to 2 excluding the raised handle.
 for(int row=0;row<3;row++)out->view[row][3]=-out->view[row][0]+(967.f/2048)*out->view[row][2];
 out->view[2][3]-=ENTRY_FOCAL;
 return true;
}
