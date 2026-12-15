#pragma once
#include "showcase.h"
// Each shot lasts 45 submitted frames. All visits use the same pose
// schedule, independent of host speed. Negative IDs select the entry.
static const struct Probe {int shot;unsigned start;} stressShots[]={
 {-4,0},{-3,100},{-2,180},{-1,0},{-5,125},{-6,200},
 {36,120},{37,120},{2,58},{28,30},{50,113},{38,84},{51,240},
 {48,43},{17,362},{53,300},{55,490}
};
enum {NFRAMES=45,SHOTS=sizeof stressShots/sizeof *stressShots};
static void stressFrame(Game *g,unsigned frame){
 (void)rehearsal;
 if(frame>=SHOTS*NFRAMES){g->quit=true;return;}
 const struct Probe *s=stressShots+frame/NFRAMES;
 PlaySession *session=g->session;
 *g=(Game){.session=session,.volume=10,.seed=3421,.fx=-1,.counterFx=-1,.touched=-1,
           .now=900+frame*2,.startLens=sockets[S_ENEMY]};
 unsigned t=s->start+2*(frame%NFRAMES);g->origin=g->now-t;
 if(s->shot>=0){
  segment(g,s->shot,t);
  if(s->shot==36||s->shot==37)g->loose[GP_PLAYER]=(Loose){.track=TOSS,.color=GP_BLANK,.at=g->origin-200};
  updateLoose(g);
 }else if(s->shot==-4){g->screen=MENU;g->vinylTicks=t;}
 else if(s->shot==-6){
  g->screen=SIGN;play_waiver_begin(&g->waiver,g->origin);
  g->waiver.phase=PLAY_WAIVER_READY;
 }else{
  g->screen=ENTRY;g->entrance.origin=g->origin;
  g->entrance.phase=s->shot==-3?PLAY_ENTRANCE_BATHROOM:s->shot==-2?PLAY_ENTRANCE_EXIT:
                    s->shot==-1?PLAY_ENTRANCE_CORRIDOR:PLAY_ENTRANCE_ENTER;
 }
}
static void stressLog(unsigned frame,u64 now,float slider){
 if(frame>=SHOTS*NFRAMES)return;
 char buf[240];
 unsigned long us=(unsigned long)((svcGetSystemTick()-now)*1000000ULL/SYSCLOCK_ARM11);
 int n=snprintf(buf,sizeof buf,"EYESTAT %u %d %u %u %lu %lu %lu %u %u %u %u %u %u %u %u\n",frame,
  stressShots[frame/NFRAMES].shot,(unsigned)(slider*1000+.5f),(unsigned)(C3D_GetCmdBufUsage()*100000+.5f),
  (unsigned long)(stream.budget-sceneBytes),(unsigned long)vramSpaceFree(),us,
  (unsigned)(1000*C3D_GetProcessingTime()),(unsigned)(1000*C3D_GetDrawingTime()),
  stats[0].calls,stats[0].triangles,stats[1].calls,stats[1].triangles,stats[2].calls,stats[2].triangles);
 if(n>0&&n<(int)sizeof buf)svcOutputDebugString(buf,n);
 memset(stats,0,sizeof stats);
}
