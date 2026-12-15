#include "game.h"
#include "lighting.h"
#include <assert.h>
typedef struct {int16_t pos[4],uv[2];uint8_t color[4];} Vertex;
#include "smoker.h"
static void testSmoker(void){
 Vertex vertices[512];
 unsigned changed=0;
 assert(SMOKER_TICKS==690&&SMOKER_STEP==5);
 for(unsigned i=0;i<sizeof smokerSpans/sizeof *smokerSpans;i++){
  const struct SmokerSpan *s=smokerSpans+i;
  assert(s->span<=sizeof vertices/sizeof *vertices);
  memset(vertices,0x55,sizeof vertices);
  for(unsigned t=0;t<SMOKER_TICKS;t++){
   poseSmoker(vertices,s,t);
   for(unsigned j=s->first;j<s->first+s->count;j++){
    const struct SmokerBinding *b=smokerBindings+j;
    assert(b->offset<s->span);
    const Vertex *v=vertices+b->offset;
    for(unsigned d=0;d<3;d++){
     int x=smokerKeys[t/5][b->track][d],y=smokerKeys[t/5+1][b->track][d];
     assert(abs((v->pos[d]-x)*5-(y-x)*(int)(t%5))<=2);
     changed+=x!=y;
     assert(smokerKeys[138][b->track][d]==smokerKeys[0][b->track][d]);
    }
    for(unsigned k=6;k<sizeof *v;k++)assert(((const uint8_t*)v)[k]==0x55);
   }
  }
 }
 assert(changed>10000);
}
int main(void){
 testSmoker();
 (void)setup;(void)update;
 Game g={.screen=ENTRY};
 g.entrance.phase=PLAY_ENTRANCE_CORRIDOR;
 for(unsigned i=0;i<3;i++){
  g.view.major_round=i;
  unsigned ms=(unsigned[]){410,420,470}[i];
  for(unsigned j=0;j<40;j++){
   assert(clubDim(&g,j*ms)==0);
   assert(clubDim(&g,j*ms+200)==128);
   assert(clubDim(&g,(j+1)*ms-1)==255);
  }
 }
 g.entrance.phase=PLAY_ENTRANCE_ENTER;
 g.now=216;assert(clubDim(&g,0)==0&&entryFill(&g)==255);
 g.now=217;assert(clubDim(&g,0)==255);
 unsigned prev=255;
 for(g.now=238;g.now<=330;g.now++){
  unsigned value=entryFill(&g);
  assert(value<=prev);prev=value;
 }
 assert(!prev);
 g.entrance.phase=PLAY_ENTRANCE_BATHROOM;
 g.pillStage=1;g.pillTime=100;
 g.now=136;assert(!basinDim(&g));
 g.now=154;assert(basinDim(&g)==255);
 g.pillStage=2;g.pillChosen=210;
 g.now=270;assert(basinDim(&g)==128||basinDim(&g)==127);
 g.now=330;assert(!basinDim(&g));
 g=(Game){.screen=ACT,.origin=50,.previous=CHOICE};
 g.action.actor=GP_PLAYER;g.action.kind=PLAY_ACTION_ADRENALINE_PRELUDE;
 g.now=g.origin+24+205;
 assert(sceneExposure(&g)==1);
 g.now+=24;assert(sceneExposure(&g)>2.34f);
 g.screen=DONOR;g.now=g.exposureAt+163;assert(sceneExposure(&g)>2.30f);
 g.now=g.exposureAt+480;assert(sceneExposure(&g)==1);
 g.screen=ACT;g.origin=g.now;g.resolved=true;g.action.kind=PLAY_ACTION_ITEM;
 g.action.effect=GP_MEDICINE;g.event.health_delta=-1;
 g.now+=impact(&g);assert(sceneExposure(&g)==0);
 g.now+=75;assert(sceneExposure(&g)>3.65f);
 g.now+=240;assert(sceneExposure(&g)==1);
 g=(Game){.screen=PRIZE,.origin=100};
 for(unsigned t=0;t<450;t++){g.now=g.origin+t;assert(prizeEyes(&g)==(t>=25&&t<102));}
 g.screen=PRIZE_OPEN;g.now=154;assert(!prizeEyes(&g));
 puts("Three music periods, door cutoff, entry fill, basin, adrenaline and recovery exposure OK");
}
