#pragma once
#include "donor_setup.h"
// Inputs after the initial seek all go through the production game update.
static unsigned donorPart;
static void donorReel(Game *g,unsigned dt){
 if(!donorPart){
  if(!seekAdrenaline(g,1)){failure(g,40);return;}
  donorPart=1;
 }
 Input in={0,-1,-1};
 unsigned t=age(g);
 if(donorPart==1&&g->screen==CHOICE&&t>=90){in.key=ACCEPT;donorPart++;}
 else if(donorPart==2&&g->screen==DONOR&&t>=90){in.key=BACK;donorPart++;}
 else if(donorPart==3&&g->screen==CHOICE&&t>=66){in.key=RIGHT;donorPart++;}
 else if(donorPart==4&&g->screen==CHOICE&&t>=80){in.key=RIGHT;donorPart++;}
 else if(donorPart==5&&g->screen==CHOICE&&t>=104){in.key=ACCEPT;donorPart++;}
 else if(donorPart==6&&g->screen==DONOR&&t>=90){
  in.x=slotCenter[1][0][0];in.y=slotCenter[1][0][1];donorPart++;
 }
 update(g,in,dt,1);
#ifdef __3DS__
 Lens l;tableView(g,&l);
 char buf[144];
 int n=snprintf(buf,sizeof buf,"R34PAD %u %d %d %u %d %d %d %d %d\n",donorPart,g->screen,g->previous,age(g),
   (int)(l.cam.eye.x*10000),hasControls(g),g->focus,g->action.stolen_slot,g->action.effect);
 if(n>0&&n<(int)sizeof buf)svcOutputDebugString(buf,n);
#endif
}
