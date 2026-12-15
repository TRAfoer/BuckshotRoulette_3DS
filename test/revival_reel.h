// Scripted camera and audio QA only. Production uses actionStep and the session.
#pragma once
static void revivalReel(Game *g,unsigned dt){
 static unsigned part;
 if(!part||age(g)>=actionEnd(g)){
  PlaySession *s=g->session;unsigned now=g->now;
  unsigned next=++part;
  *g=(Game){.session=s,.now=now,.origin=now,.volume=10,.seed=127,.counterFx=-1,.fx=-1,
            .touched=-1,.deckOpen=true,.readLines=3,.screen=ACT,.previous=THINK};
  g->view=(PlayView){.max_health=4,.health={3,3},.upcoming_load={.live=2,.blank=3}};
  g->startLens=sockets[S_ENEMY];g->priorHealth[0]=g->priorHealth[1]=3;
  strcpy(g->name,"AB");
  g->action=(PlayAction){.kind=PLAY_ACTION_SHOT,.actor=next==1?GP_DEALER:GP_PLAYER,
                         .target=GP_PLAYER,.stolen_slot=-1};
  if(next==2){
   g->previous=AIM;g->startLens=sockets[S_HOME];
   g->priorHealth[0]=g->view.health[0]=2;
   g->action.ticket.epoch=g->view.epoch=1;g->action.ticket.id=1;
  }
  if(next==5||next==6){
   g->action.actor=GP_DEALER;
   g->action.target=next==5?GP_DEALER:GP_PLAYER;
   g->view.ammo_remaining=next==5?3:2;
   if(next==6){
    g->origin-=DEALER_REJOIN;g->dealerCarry=true;
   }
  }
  if(next==3||next==4){
   int kind=next==3?GP_MEDICINE:GP_HANDCUFFS;
   int who=next==3?GP_PLAYER:GP_DEALER;
   g->action=(PlayAction){.kind=PLAY_ACTION_ITEM,.actor=who,.item=kind,.effect=kind,.slot=0,.stolen_slot=-1};
   if(next==3){g->previous=CHOICE;g->startLens=sockets[S_HOME];}
   g->view.inventory[who][0]=kind;
  }
 }
 g->now+=dt;g->fx=g->counterFx=-1;
 if(part>6){g->screen=THINK;return;}
 if(!g->resolved&&age(g)>=impact(g)){
  g->resolved=true;
  if(part>=5){g->event.shell=GP_BLANK;g->fx=PA_SFX_TEMP_GUNSHOT_BLANK;}
  else if(part<=2){g->event.shell=GP_LIVE;g->fx=PA_SFX_TEMP_GUNSHOT_LIVE;}
  else g->view.inventory[g->action.actor][0]=0;
  if(part<=3){
   g->event.health_delta=-1;g->view.health[GP_PLAYER]--;
   g->event.action=g->action;g->event.damage=1;g->event.health[GP_PLAYER]=g->view.health[GP_PLAYER];
  }
  else if(part==4)g->view.cuffed[GP_PLAYER]=true;
 }
 counterTick(g,dt);updateLoose(g);planReaction(g);
 char msg[108];
 int n=snprintf(msg,sizeof msg,"R25REV %u %u %u %u %d %d\n",part,g->now,age(g),impact(g),defibPose(g),g->counterFx);
 if(n>0&&n<(int)sizeof msg)svcOutputDebugString(msg,n);
}
