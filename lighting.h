#pragma once
#include "build/lamp_keys.h"
#define LAMP_N(a) (sizeof(a)/sizeof((a)[0]))
#define LAMP_KEY(a,t) (a)[(t)<LAMP_N(a)?(t):LAMP_N(a)-1]

// MainTrackLoad starts the loop at the first sample. BpmLight.hit drops
// linearly for 400 ms, then holds until the next track-specific attack.
static unsigned clubDim(const Game *g,unsigned ms){
 unsigned p=g->entrance.phase;
 if(p==PLAY_ENTRANCE_BATHROOM)return 0;
 if(p==PLAY_ENTRANCE_ENTER&&g->now-g->entrance.origin>=CLUB_HIDE)return 255;
 unsigned track=g->view.major_round;
 unsigned t=ms%lampBeatMs[track<LAMP_N(lampBeatMs)?track:0];
 return t>=LAMP_DECAY_MS?255:(t*255+LAMP_DECAY_MS/2)/LAMP_DECAY_MS;
}
static unsigned basinDim(const Game *g){
 if(g->pillStage==1)return LAMP_KEY(sinkDim,g->now-g->pillTime);
 if(g->pillStage==2)return LAMP_KEY(sinkRestore,g->now-g->pillChosen);
 return 0;
}
static unsigned entryFill(const Game *g){
 if(g->entrance.phase!=PLAY_ENTRANCE_ENTER)return 0;
 return LAMP_KEY(entryWarm,g->now-g->entrance.origin);
}
enum { EXP_ADRENALINE=1, EXP_REVIVAL };
static float sceneExposure(Game *g){
 if(g->screen==RESCUE){
  unsigned t=age(g)-RESCUE_OPEN;
  return t<REVIVAL_LENGTH?1.f+(revivalPeak-1.f)*(1.f-t/(float)REVIVAL_LENGTH):1.f;
 }
 if(g->screen<CLEAR_DECK||g->screen>=DEFEAT){g->exposureKind=0;return 1;}
 // ItemInteraction.AdrenalineHit also affects the subsequent selection.
 if(g->screen==ACT&&g->action.kind==PLAY_ACTION_ADRENALINE_PRELUDE&&g->action.actor==GP_PLAYER){
  unsigned at=takeDelay(g)+ADRENALINE_START;
  if(age(g)>=at){g->exposureKind=EXP_ADRENALINE;g->exposureAt=g->origin+at;}
 }
 if(playerRevival(g)){
  unsigned begin=revivalStart(g);
  if(age(g)>=begin){
   if(age(g)<begin+REV_OPEN)return 0;
   g->exposureKind=EXP_REVIVAL;g->exposureAt=g->origin+begin+REV_OPEN;
  }
 }
 unsigned t=g->now-g->exposureAt;
 if(g->exposureKind==EXP_REVIVAL&&t<REVIVAL_LENGTH)
  return 1.f+(revivalPeak-1.f)*(1.f-t/(float)REVIVAL_LENGTH);
 if(g->exposureKind==EXP_ADRENALINE&&t<ADRENALINE_END){
  float a=t<ADRENALINE_RISE?t/(float)ADRENALINE_RISE:
      t<=ADRENALINE_HOLD?1.f:(ADRENALINE_END-t)/(float)(ADRENALINE_END-ADRENALINE_HOLD);
  return 1.f+(adrenalinePeak-1.f)*a;
 }
 g->exposureKind=0;return 1.f;
}

#ifdef __3DS__
// FrameBegin has drained the last list. Relight static receiver vertices
// once for both eyes/cameras. Never compound changes from the previous key.
static void illuminate(const LampVertex *data,unsigned n,unsigned key,bool add){
 unsigned lo=data[0].v,hi=data[n-1].v;
 if(hi>=bankSpec[activeBank].vertices)return;
 for(unsigned i=0;i<n;i++){
  const LampVertex *v=data+i;
  for(unsigned c=0;c<3;c++){
   unsigned d=(v->delta[c]*key+127)/255;
   vtx[v->v].color[c]=add?v->base[c]+d:v->base[c]-d;
  }
 }
 // One vertex of the distant wall shares the entry fill receiver set.
 if(add&&activeBank==BANK_APPROACH)shadeBackWall(vtx,false);
 GSPGPU_FlushDataCache(vtx+lo,(hi-lo+1)*sizeof(Vertex));
}
#define ILLUMINATE(a,k,fill) illuminate(a,LAMP_N(a),k,fill)
static void entryLighting(const Game *g,unsigned ms){
 static unsigned lastClub,lastLocal;
 static int lastBank=-1;
 unsigned club=clubDim(g,ms);
 bool bath=activeBank==BANK_BATH;
 unsigned local=bath?basinDim(g):entryFill(g);
 // Reused VBOs can still hold the previous visit's color, including
 // a nonzero dim when the new key is zero. Repaint both sets on entry.
 if(activeBank!=lastBank){lastClub=lastLocal=256;lastBank=activeBank;}
 if(club!=lastClub){
  if(bath)ILLUMINATE(club_bath,club,false);
  else ILLUMINATE(club_approach,club,false);
  lastClub=club;
 }
 if(local!=lastLocal){
  if(bath)ILLUMINATE(sink_bath,local,false);
  else ILLUMINATE(arrival_approach,local,true);
  lastLocal=local;
 }
}
#undef ILLUMINATE

#include "build/recovery_light.h"
#include "blink.h"
_Static_assert(RECOVERY_START+RECOVERY_COUNT<=ART_VERTS,"performance VBO");
_Static_assert(LAMP_N(headLight)==LAMP_N(recoveryLight),"matched arrival curves");
#include "face_light.h"
// Geometry can be replaced between rooms. Never reuse a pose across a
// room or visibility cut. During entry the room fill can touch this VBO.
static void updateFaceLight(const Game *g,Acting acting,Cue look,float bob){
 static bool valid;
 static unsigned previous;
 bool hall=activeBank==BANK_APPROACH;
 if(acting.hidden||(!hall&&activeBank!=BANK_TABLE)){
  valid=false;return;
 }
 bool alternate=!hall&&acting.alternate;
 unsigned tick;
 if(hall){
  if(g->screen!=ENTRY||g->entrance.phase!=PLAY_ENTRANCE_ENTER)return;
  unsigned ageInRoom=g->now-g->entrance.origin;
  if(ageInRoom<ARRIVAL_FIRST)return;
  tick=ageInRoom-ARRIVAL_FIRST;
 }else tick=returnLightTick(acting);
 if(tick>HEAD_LIGHT_DURATION)tick=HEAD_LIGHT_DURATION;
 unsigned i=tick/HEAD_LIGHT_STEP,w=tick%HEAD_LIGHT_STEP,next=i+(w!=0);
 FaceBlend f=faceAt(look);
 if(f.weight==128){f.a=f.b;f.weight=0;}
 unsigned level=(unsigned)(limitf(bob/bobBottom,0.f,1.f)*128+.5f);
 // Reuse only fixed endpoint lighting. Animated transitions always refresh.
 unsigned key=f.a|(f.b<<8)|(f.weight<<16)|(level<<23)|((unsigned)alternate<<31);
 if(valid&&!hall&&tick==HEAD_LIGHT_DURATION&&key==previous)return;
 valid=!hall&&tick==HEAD_LIGHT_DURATION;
 previous=key;
 FaceResponse light=faceResponse(f,level,alternate);
 if(alternate){
  Vertex *p=art.vbo+RECOVERY_START;
  poseColors(p,RECOVERY_COUNT,damagedCorners,recoveryLight[i],recoveryLight[next],w,&light);
  GSPGPU_FlushDataCache(p,RECOVERY_COUNT*sizeof(Vertex));
  return;
 }
 unsigned offset=0;
 for(unsigned j=0;j<LAMP_N(headRanges);j++){
  const struct HeadRange *r=headRanges+j;
  unsigned start=hall?r->approach:r->table;
  if(start+r->count>bankSpec[activeBank].vertices)return;
  poseColors(vtx+start,r->count,normalCorners+offset,headLight[i]+3*offset,headLight[next]+3*offset,w,&light);
  GSPGPU_FlushDataCache(vtx+start,r->count*sizeof(Vertex));
  offset+=r->count;
 }
}
#endif
#undef LAMP_KEY
#undef LAMP_N
