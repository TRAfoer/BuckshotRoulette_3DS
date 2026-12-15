#include "game.h"
#include "bridge/director.h"
#include <assert.h>
static int sendCamera(CameraLink *c,Game *g,Input in,bool handled){
 int flags=0;
 assert(routeCamera(c,g,&in,&flags)==handled);
 assert(!(in.key&(LOOK_HELD|LAB_KEY)));
 return cameraFlags(c,g,flags);
}
int main(void){
 Game g;setup(&g,42);update(&g,(Input){0,-1,-1},1,7);CameraLink c={0};
 // Only Y opens the preview. Ordinary menu buttons remain available.
 const int menuKeys[]={ACCEPT,BACK,ERASE,LEFT,RIGHT,UP,DOWN,START,PAUSE,LOOK_HELD,QUICK};
 for(unsigned i=0;i<sizeof menuKeys/sizeof *menuKeys;i++)
  assert(!sendCamera(&c,&g,(Input){menuKeys[i],-1,-1},false)&&!c.lab);
 // The title and camera preview share no touchscreen commands. In the
 // preview every touch is swallowed, including the old Back strip.
 for(int y=0;y<240;y++)for(int x=0;x<320;x++){
  Input in={0,x,y};
  assert(!sendCamera(&c,&g,in,false)&&!c.lab);
  if(y>=210){
   update(&g,in,1,7);
   assert(g.screen==MENU&&g.page==FRONT&&g.focus==0&&!g.quit);
  }
 }
 assert(!sendCamera(&c,&g,(Input){LAB_KEY,-1,-1},true)&&c.lab);
 for(int y=0;y<240;y++)for(int x=0;x<320;x++)
  assert(!sendCamera(&c,&g,(Input){0,x,y},true)&&c.lab);
 const int keys[]={ACCEPT,BACK,ERASE,LAB_KEY};
 for(int i=0;i<4;i++){
  assert(sendCamera(&c,&g,(Input){keys[i],-1,-1},true)==1<<i);
  assert(sendCamera(&c,&g,(Input){keys[i],160,222},true)==1<<i);
 }
 assert(sendCamera(&c,&g,(Input){LEFT,-1,-1},true)==BR_SWITCH);
 assert(sendCamera(&c,&g,(Input){RIGHT,-1,-1},true)==BR_SWITCH);
 assert(sendCamera(&c,&g,(Input){START,-1,-1},true)==0&&!c.lab);
 assert(!sendCamera(&c,&g,(Input){LAB_KEY,-1,-1},true)&&c.lab);
 assert(!sendCamera(&c,&g,(Input){PAUSE|HELD_EXIT,-1,-1},true)&&!c.lab);
 assert(g.screen==MENU&&g.page==FRONT&&g.focus==0&&!g.quit&&!g.paused);
 g.page=OPTIONS;
 assert(!sendCamera(&c,&g,(Input){LAB_KEY,-1,-1},false)&&!c.lab);
 g.lessons=LESSON_MASK;
 for(int y=176;y<=196;y++)for(int x=74;x<=246;x++){
  update(&g,(Input){0,x,y},1,7);
  assert(g.page==OPTIONS&&g.lessons==LESSON_MASK&&g.volume==10&&!g.muted);
 }
 update(&g,(Input){ERASE,-1,-1},1,7);
 assert(g.page==OPTIONS&&!g.lessons&&g.volume==10&&!g.muted);
 g.page=CREDITS;
 assert(!sendCamera(&c,&g,(Input){LAB_KEY,-1,-1},false)&&!c.lab);
 g.page=FRONT;
 g.screen=ENTRY;g.entrance.phase=PLAY_ENTRANCE_BATHROOM;
 assert(cameraPlace(&g)==BR_BATH);
 assert(sendCamera(&c,&g,(Input){LAB_KEY|LOOK_HELD,-1,-1},false)==(BR_FILTER|BR_HELD));
 g.entrance.phase=PLAY_ENTRANCE_CORRIDOR;assert(cameraPlace(&g)==BR_CORRIDOR);
 g.entrance.queued=1;assert(cameraPlace(&g)==BR_OTHER);
 g.screen=CHOICE;assert(cameraPlace(&g)==BR_TABLE);
 g.paused=true;
 assert(sendCamera(&c,&g,(Input){LOOK_HELD,-1,-1},false)==BR_PAUSE);
 g.paused=false;g.screen=ACT;g.resolved=true;g.action.kind=PLAY_ACTION_SHOT;
 g.event.shell=GP_LIVE;g.now=impact(&g);
 assert(cameraFlags(&c,&g,BR_HELD)==BR_SHAKE);
 ++g.now;assert(cameraFlags(&c,&g,0)==0);
 g.now+=SHAKE_TICKS;assert(!cameraFlags(&c,&g,0)&&!c.shaking);
 g.screen=SIGN;assert(sendCamera(&c,&g,(Input){LAB_KEY|LOOK_HELD,-1,-1},false)==0);
 play_session_destroy(g.session);
 puts("Preview keys, 2 x 76800 inert camera touch points, replay key, gameplay, pause and one-shot camera triggers OK");
}
