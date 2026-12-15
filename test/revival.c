#include "game.h"
#include "bridge/director.h"
#include "lighting.h"
#include <assert.h>
static void scenario(int actor,bool pill,bool fatal,unsigned origin){
 Game g={.origin=origin,.screen=ACT,.resolved=true,.previous=CHOICE,.startLens=sockets[S_ENEMY]};
 g.action=(PlayAction){.kind=pill?PLAY_ACTION_ITEM:PLAY_ACTION_SHOT,.actor=actor,.target=GP_PLAYER,
                       .effect=pill?GP_MEDICINE:0,.stolen_slot=-1};
 g.event=(PlayEvent){.shell=GP_LIVE,.health_delta=-1,.killed=fatal};
 g.priorHealth[0]=3;g.view.health[0]=2;
 unsigned hit=impact(&g),first=pill?0:5;
 if(!fatal){
  assert(revivalStart(&g)==hit+first);
  assert(counterAt(&g)==hit+first+135+48);
  assert(actionEnd(&g)>hit+first+135+90);
  if(pill)assert(actionEnd(&g)==takeDelay(&g)+527);
 }
 for(unsigned tick=0;tick<=390;tick++){
  g.now=origin+hit+tick;
  int elapsed=(int)tick-(int)first;
  float gain=sceneExposure(&g);
  if(fatal){
   assert(!playerRevival(&g)&&defibPose(&g)<0&&gain==1);
   continue;
  }
  assert((gain==0)==(elapsed>=0&&elapsed<75));
  if(elapsed==75)assert(gain>3.65f);
  if(elapsed>=75+240)assert(gain==1);
  bool shake=(!pill&&tick<18)||(elapsed>=75&&elapsed<93);
  assert(onImpact(&g)==shake);
  if(elapsed>=75&&elapsed<(pill?135:249)){
   int phase=elapsed-111;
   assert(defibPose(&g)==(phase<0?0:phase>48?48:phase));
  }else assert(defibPose(&g)<0);
  if(elapsed>=0&&elapsed<=135)assert(gameplayLens(&g).cam.roll==0);
  if(elapsed==183)assert(gameplayLens(&g).cam.pitch==sockets[S_HEALTH].cam.pitch);
 }
}
int main(void){
 (void)setup;(void)update;(void)routeCamera;(void)cameraFlags;
 (void)entryFill;(void)basinDim;(void)clubDim;
 for(int i=0;i<2;i++)for(int fatal=0;fatal<2;fatal++){
  unsigned at=i?~215u:70u;
  scenario(GP_PLAYER,true,fatal,at);
  scenario(GP_DEALER,false,fatal,at);
  scenario(GP_PLAYER,false,fatal,at);
 }
 Game g={.screen=ACT,.resolved=true,.action={.kind=PLAY_ACTION_ITEM,.actor=GP_PLAYER,.effect=GP_MEDICINE}};
 g.event.health_delta=2;g.now=impact(&g)+76;
 assert(!playerRevival(&g)&&defibPose(&g)==-1&&counterAt(&g)==impact(&g)+48);
 g.action.kind=PLAY_ACTION_SHOT;g.action.target=GP_DEALER;g.event.shell=GP_LIVE;
 assert(!playerRevival(&g)&&defibPose(&g)==-1&&counterAfterHit(&g)==132);
 g=(Game){.screen=ACT,.resolved=true,.origin=~189u};
 g.action=(PlayAction){.kind=PLAY_ACTION_SHOT,.actor=GP_DEALER,.target=GP_PLAYER};
 g.view.epoch=g.action.ticket.epoch=7;g.action.ticket.id=91;
 g.event=(PlayEvent){.action=g.action,.damage=1,.shell=GP_LIVE};g.event.health[GP_PLAYER]=1;
 unsigned base=impact(&g)+140, end=actionEnd(&g);
 for(unsigned i=0;i<=306;i++){
  g.now=g.origin+base+i;planReaction(&g);
  assert((play_dialogue_visible(&g.message,g.now)>0)==(i>=90&&i<270));
  if(i>=90&&i<270)assert(gameplayLens(&g).cam.pitch==sockets[S_HEALTH].cam.pitch);
  assert(actionEnd(&g)==end+(i>=90?180:0));
 }
 assert(gameplayLens(&g).cam.pitch==sockets[S_ENEMY].cam.pitch);
 puts("PASS revival clock: blackout, camera, paddles, counter, medicine, final loss and wrap");
 return 0;
}
