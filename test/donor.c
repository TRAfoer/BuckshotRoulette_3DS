#include <stdio.h>
#include <assert.h>
#include "game.h"
#include "donor_reel.h"
int main(void){
 Game g;setup(&g,0);
 for(int dt=1;dt<=5;dt++){
  donorPart=0;
  int cancel=0,grab=0,wait=0;
  for(int i=0;i<1500;i+=dt){
   donorReel(&g,dt);
   assert(g.screen!=ERROR_VIEW);
   if(g.screen==DONOR){
    assert(!visibleStock(&g,GP_PLAYER,1));
    assert(g.view.donor_mask&1);
    if(!donorReady(&g))wait++;
   }
   if(g.screen==CHOICE&&g.previous==DONOR){
    assert(g.view.inventory[GP_PLAYER][1]==GP_ADRENALINE);
    assert(choiceReady(&g)==(age(&g)>=PAN_TICKS));cancel++;
   }
   if(g.screen==ACT&&g.previous==DONOR){
    assert(borrowing(&g)&&g.action.stolen_slot==0&&g.action.effect==GP_PHONE);
    assert(g.action.actor==GP_PLAYER);grab++;
   }
   if(grab&&g.screen==CHOICE)break;
  }
  assert(donorPart==7&&cancel&&grab&&wait);
  printf("dt=%d wait=%d cancel=%d grab=%d\n",dt,wait,cancel,grab);
 }
 play_session_destroy(g.session);
}
