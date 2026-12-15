#pragma once
// Only linked by test/showcase.sh. The SD build has no scene selector.
// Compare the two tempos with equal counts and the two authored finishes.
static void startTempo(Game *g,unsigned which){
 PlaySession *session=g->session;unsigned now=g->now;
 *g=(Game){.session=session,.now=now,.origin=now,.volume=10,.seed=127,.counterFx=-1,.fx=-1,
           .touched=-1,.readLines=which==1?1:3,.mode=which==2,.screen=which<=2?LOADING:ACT};
 g->view=(PlayView){.max_health=4,.health={3,3},.upcoming_load={.live=2,.blank=3}};
 g->startLens=sockets[which<=2?S_TRAY:S_ENEMY];
 strcpy(g->name,"AB");
 if(which>=3){
  g->action=(PlayAction){.kind=PLAY_ACTION_SHOT,.actor=which==4?GP_DEALER:GP_PLAYER,
                          .target=GP_DEALER,.stolen_slot=-1};
  g->previous=which==4?THINK:CHOICE;
  g->priorHealth[0]=3;g->view.health[1]=g->priorHealth[1]=1;
 }
}
static bool tempoReel(Game *g,Input in,unsigned dt){
 static unsigned phase;
 if(!phase){
  if(!(in.key&ACCEPT))return false;
  startTempo(g,++phase);
 }else if(phase<=4&&age(g)>=(phase<=2?returnHomeAt(g)+PAN_TICKS:impact(g)+BATCH_DONE+16)){
  startTempo(g,++phase);
 }
 unsigned step=sceneTicks(g,dt);
 g->now+=step;g->fx=g->counterFx=-1;
 if(phase<=2)loadingCues(g,step);
 else if(phase<=4){
  unsigned t=age(g),hit=impact(g);
  if(!g->resolved&&t>=hit){
   g->resolved=g->changedFace=true;
   g->event=(PlayEvent){.shell=GP_LIVE,.killed=true,.health_delta=-1};
   g->view.health[1]=0;
   beginFinish(g);
   g->fx=PA_SFX_TEMP_GUNSHOT_LIVE;
  }
  if(crossed(t,step,hit+24))g->fx=PA_SFX_DEALER_FLY_AWAY_CRASH2;
  finishCues(g,step);
  counterTick(g,step);
  updateLoose(g);
 }else{g->screen=THINK;g->batchQuiet=true;}
 char msg[112];
 int n=snprintf(msg,sizeof msg,"R24TEMPO %u %u %u %u %u %d\n",phase,g->now,age(g),
  (unsigned)g->slowActive,g->slowActive?g->now-g->slowAt:0,g->fx);
 if(n>0&&n<(int)sizeof msg)svcOutputDebugString(msg,n);
 return true;
}
