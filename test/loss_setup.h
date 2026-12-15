#pragma once
// Fast-forward real session actions up to a known impact. The recording
// and regression tests then hand control back to the production update.
enum { DEALER_END, PLAYER_END, MEDICINE_END, ROUND_WIN, FINAL_WIN };
static bool seekImpact(Game *g,unsigned seed,int mode,unsigned round,int shot){
 PlaySession *session=g->session;
 *g=(Game){.session=session,.seed=seed,.mode=mode,.volume=10,.counterFx=-1,.fx=-1,
           .touched=-1,.readLines=3,.itemsRead=true,.gridShown=true,.drillRead=true};
 strcpy(g->name,"WILL");
 if(!play_session_restart_mode(session,seed,(PlayMode)mode))return false;
 refreshView(g);dispatch(g);
 for(int limit=0;limit<4000;limit++){
  if(g->screen==ERROR_VIEW||g->screen==DEFEAT||g->screen==PAYOUT||g->view.major_round>round)return false;
  int key=0;
  if(g->screen==ACT&&!g->resolved&&g->view.major_round==round){
   PlayMoviePrediction p;
   if(play_session_movie_prediction(session,g->action.ticket,&p)&&p.killed){
    bool match=(shot==ROUND_WIN||shot==FINAL_WIN)?!p.health[GP_DEALER]:
     !p.health[GP_PLAYER]&&(shot==MEDICINE_END?g->action.kind==PLAY_ACTION_ITEM:
      g->action.kind==PLAY_ACTION_SHOT&&g->action.actor==(shot==PLAYER_END?GP_PLAYER:GP_DEALER));
    if(match)return true;
   }
  }
  if(g->screen==CHOICE){
   g->focus=0;
   for(int i=0;i<8;i++){
    int item=g->view.inventory[GP_PLAYER][i];
    if(!play_session_can_player_item(session,i))continue;
    if((shot==MEDICINE_END&&g->view.major_round==round)?item==GP_MEDICINE:seed%3==0){
     g->focus=i+1;break;
    }
   }
   key=ACCEPT;
  }
  if(g->screen==GRANT||g->screen==DONOR)key=ACCEPT;
  if(g->screen==AIM)key=ACCEPT|((shot==PLAYER_END||shot==MEDICINE_END)&&g->view.major_round==round?DOWN:UP);
  update(g,(Input){key,-1,-1},71,seed);
 }
 return false;
}
