#pragma once
static int entryFrame(const Game *g){
 unsigned t=g->now-g->entrance.origin;
 if(g->pillStage==1||g->pillStage==2){
  unsigned k=g->now-g->pillTime;
  return CAM_PILLS+(k<LEN_PILLS?k:LEN_PILLS-1);
 }
 switch(g->entrance.phase){
  case PLAY_ENTRANCE_BATHROOM:return CAM_BATH+t%(LEN_BATH-1);
  case PLAY_ENTRANCE_EXIT:return CAM_EXIT+(t<LEN_EXIT?t:LEN_EXIT-1);
  case PLAY_ENTRANCE_CORRIDOR:return CAM_CORRIDOR;
  default:return CAM_ENTER+(t<LEN_ENTER?t:LEN_ENTER-1);
 }
}
// The overhead sockets differ only along the length of the table. Use
// game ticks so pause and variable frame cadence cannot desync the lift.
static int tableView(const Game *g,Lens *result){
 unsigned t=age(g),duration=PAN_TICKS;
 bool outward=g->screen==DONOR;
 if(!outward){
  if(g->previous!=DONOR||(g->screen!=CHOICE&&g->screen!=ACT)){
   *result=sockets[S_PAD];return CAM_PAD;
  }
  if(g->screen==ACT){
   // Stay with the selected item until it leaves the far slot. Return
   // during the second half of takeDelay, before the item action starts.
   t=t>LIFT_TICKS?t-LIFT_TICKS:0;
   duration=LIFT_TICKS;
  }
 }
 unsigned step=t>=duration?duration:t;
 if(!outward)step=duration-step;
 if(step==duration){*result=sockets[S_DONOR];return CAM_DONOR;}
 *result=sockets[S_PAD];
 if(step){
  float f=(float)step/duration;
  result->cam.eye.x+=(sockets[S_DONOR].cam.eye.x-result->cam.eye.x)*(f*f*(3.f-2.f*f));
 }
 return CAM_PAD;
}
static int viewFor(const Game *g,bool lower,Lens *result){
 if(lower)return tableView(g,result);
 if(g->screen==ENTRY){
  int index=entryFrame(g);
  *result=(Lens){rail[index-bankSpec[activeBank].first].cam,vfov};
  return index;
 }
 *result=gameplayLens(g);
 if((g->screen==CHOICE||g->screen==CLEAR_DECK)&&age(g)<PAN_TICKS)return CAM_FOCUS;
 return g->screen==CHOICE||g->screen==CLEAR_DECK||
        g->screen==SIGN||g->screen==AIM||g->screen==RAISE?CAM_TABLE:CAM_FOCUS;
}
