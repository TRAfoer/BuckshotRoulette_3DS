#pragma once
// Stop on a real endless session's first selectable inventory.
static bool seekAdrenaline(Game *g,unsigned seed){
 PlaySession *session=g->session;
 *g=(Game){.session=session,.seed=seed,.mode=1,.volume=10,.counterFx=-1,.fx=-1,
           .touched=-1,.readLines=3,.itemsRead=true,.gridShown=true,.drillRead=true};
 strcpy(g->name,"WILL");
 if(!play_session_restart_mode(session,seed,(PlayMode)1))return false;
 refreshView(g);dispatch(g);
 for(int step=0;step<120;step++){
  if(g->screen==ERROR_VIEW)return false;
  if(g->screen==CHOICE){
   for(int i=0;i<8;i++)if(g->view.inventory[GP_PLAYER][i]==GP_ADRENALINE&&play_session_can_player_item(session,i)){
    g->focus=i+1;
    update(g,(Input){0,-1,-1},PAN_TICKS+6,seed);
    return true;
   }
   return false;
  }
  update(g,(Input){g->screen==GRANT?ACCEPT:0,-1,-1},71,seed);
 }
 return false;
}
