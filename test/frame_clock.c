#include <assert.h>
#include <stdio.h>
#include <stdint.h>
#include "game.h"
#include "bridge/director.h"
#define SYSCLOCK_ARM11 (16756991u*16u)
#include "frame_clock.h"

static const uint64_t hz=SYSCLOCK_ARM11;
static void cadence(uint64_t origin){
 FrameClock q=frameClockAt(origin);
 assert(frameAdvance(&q,origin)==0);
 // Thirty minutes of varying sleep overhead, across hardware tick wrap.
 for(unsigned i=1;i<=30*60*30;i++){
  uint64_t due=origin+hz*i/30;
  assert(q.deadline==due);
  assert(frameSleepNs(&q,due)==0&&frameSleepNs(&q,due+1)==0);
  assert(frameSleepNs(&q,due-hz/100)<=10000000);
  assert(frameSleepNs(&q,due-hz/100)>9999990);
  uint64_t jitter=((i*23u)%29u)*hz/10000;
  assert(frameAdvance(&q,due+jitter)==2);
  assert(frameSleepNs(&q,due+jitter)>=30500000);
 }
}

static void stalls(void){
 FrameClock q=frameClockAt(0);
 assert(frameAdvance(&q,0)==0);
 uint64_t elapsed=0;
 unsigned ticks=0;
 // Sustained sub-30 Hz rendering and changing frame durations should
 // not accelerate later updates, even if several deadlines are missed.
 const unsigned times[]={40,76,54,91,44,127,38,68,39,136,113,42};
 for(unsigned i=0;i<600;i++){
  elapsed+=times[i%(sizeof times/sizeof *times)]*hz/1000;
  ticks+=frameAdvance(&q,elapsed);
  assert(ticks==(60*elapsed+hz/2)/hz);
  assert(frameSleepNs(&q,elapsed)>33333320);
 }
 assert(frameAdvance(&q,elapsed+hz/2)==9);
 assert(frameAdvance(&q,q.deadline)==2);
 assert(frameAdvance(&q,q.last+hz*180)==0);
 assert(frameAdvance(&q,q.deadline)==2);
 // Joining a still-loading bank must not eat any gameplay time.
 uint64_t old=q.deadline;
 frameAfterLoad(&q,q.last+hz*7);
 assert(q.deadline==old+hz*7);
 assert(frameAdvance(&q,q.deadline)==2);
}

static void controls(void){
 Game g;
 setup(&g,21);
 g.screen=ENTRY;
 unsigned start=g.now;
 FrameClock q=frameClockAt(0);
 assert(frameAdvance(&q,0)==0);
 Input pending={0,-1,-1},empty=pending;
 latchInput(&pending,(Input){PAUSE|HELD_EXIT|LOOK_HELD,-1,-1});
 latchInput(&pending,empty);
 assert(pending.key==PAUSE);
 CameraLink camera={0};
 int flags=0;
 assert(!routeCamera(&camera,&g,&pending,&flags));
 assert(!(cameraFlags(&camera,&g,flags)&BR_HELD));
 update(&g,pending,frameAdvance(&q,q.deadline),1);
 assert(g.paused&&g.now==start);
 update(&g,(Input){HELD_EXIT,-1,-1},frameAdvance(&q,q.last+1000*hz),2);
 assert(g.paused&&!g.exitTicks&&g.now==start);
 for(int i=0;i<120;i++)update(&g,empty,frameAdvance(&q,q.deadline),3);
 assert(g.paused&&g.now==start);
 pending=empty;
 latchInput(&pending,(Input){0,123,42});
 latchInput(&pending,empty);
 assert(pending.x==123&&pending.y==42);
 update(&g,pending,frameAdvance(&q,q.deadline),4);
 assert(!g.paused&&g.now==start);
 update(&g,(Input){PAUSE|HELD_EXIT,-1,-1},frameAdvance(&q,q.deadline),5);
 assert(g.paused);
 for(unsigned i=1;i<=60;i++){
  update(&g,(Input){HELD_EXIT,-1,-1},frameAdvance(&q,q.deadline),6);
  assert(g.paused==(i<60));
 }
 assert(g.screen==MENU&&g.now==start);
 play_session_destroy(g.session);
}

int main(void){
 cadence(0);cadence(UINT64_MAX-hz/4);
 stalls();controls();
 puts("Frame cadence, interrupt, pause and input checks passed");
 return 0;
}
