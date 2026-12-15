#pragma once
#define TRACK(dst,seq,t) interp((dst),(seq),sizeof(seq)/sizeof(*(seq)),(t))
static void interp(C3D_Mtx *dst,const float (*seq)[12],unsigned n,float t){
 float u=limitf(t,0,1)*(n-1);
 unsigned a=(unsigned)u,b=a+1<n?a+1:a;
 for(int row=0;row<3;row++)for(int k=0;k<4;k++){
  int i=row*4+k;
  dst->r[row].c[3-k]=seq[a][i]+(seq[b][i]-seq[a][i])*(u-a);
 }
}
// Advance native 30 Hz keys at their own rate. Held poses clamp to the final key.
#define PLAY_JOINT(m,seq,ticks) TRACK(m,seq,((float)(ticks)*.5f)/(sizeof(seq)/sizeof(*(seq))-1))
#define PLAY_KEYS(m,seq,ticks) do { PLAY_JOINT(m,seq,ticks); PLAY_JOINT(&model[13],seq##Child,ticks); PLAY_JOINT(&model[14],seq##Detail,ticks); } while(0)

// The supplied dual-screen reference (dealer_hit_policy.center_self_aim)
// frames a point in the original scene at (128,185) on a 256x192 view.
// Keep vertical FOV: this is (200,231.25) on the upper LCD. Translate the
// entire animated model before projection, preserving orientation and depth.
static void framePlayer(C3D_Mtx *model,unsigned t){
 if(t<=54||t>=199)return;
 static const V3 anchor={4.54061766f,-.33731358f,1.93415662f};
 // S_ENEMY.eye + .85*forward - .85*tan(fov/2)*(89/96)*up.
 V3 target={-12.89398528f,6.61944999f,.024f};
 if(t<45+PAN_TICKS){
  Camera cam=pan(S_HOME,S_ENEMY,t-45).cam;
  Basis b=axes(cam);
  target=plus(plus(cam.eye,b.f,.85f),b.up,-.50687203f);
 }
 float weight=1;
 if(t<114){
  float k=(114-t)/60.f;
  weight=1-k*k*k*k*k;
 }else if(t>=183){
  // Fade the final translation over the first eight 30 Hz samples of
  // the following clip. Its own motion starts immediately.
  float k=(t-183)/16.f;
  weight=1-k*k*(3-2*k);
 }
 const float goal[3]={target.x,target.y,target.z};
 for(int r=0;r<3;r++){
  const float *a=&keyCycle[0][r*4];
  const float *v=model[1].r[r].c;
  float current=t>=183?a[0]*anchor.x+a[1]*anchor.y+a[2]*anchor.z+a[3]:
                      v[3]*anchor.x+v[2]*anchor.y+v[1]*anchor.z+v[0];
  float d=(goal[r]-current)*weight;
  model[1].r[r].w+=d;model[13].r[r].w+=d;model[14].r[r].w+=d;
 }
}

// Godot only needed the first-person view. In the fixed overhead view
// the same close-up extends 5.9 units below the desk. Move it towards
// the player's side as the camera rises, keeping size and rotation.
// A 9-unit retreat clears the 45-degree pad frustum even at the far tip.
static float overheadRetreat(const Game *g){
 if(g->screen!=ACT||g->action.kind!=PLAY_ACTION_SHOT||
    g->action.actor!=GP_PLAYER||g->action.target!=GP_PLAYER)return 0;
 unsigned t=age(g);
 if(t<=45||t>=259||(g->resolved&&g->event.shell==GP_LIVE&&t>=impact(g)+5))return 0;
 float k=t<89?(t-45)/44.f:t>207?(259-t)/52.f:1.f;
 return 9*k*k*(3-2*k);
}

static void shiftTableModel(C3D_Mtx *model,float dx){
 model[1].r[0].w+=dx;
 for(int i=13;i<=15;i++)model[i].r[0].w+=dx;
}

static void tableAction(const Game *g,C3D_Mtx model[NUM_MODELS]){
 if(g->screen==THINK&&g->dealerCarry)PLAY_KEYS(&model[1],keySet,age(g));
 if(g->screen!=ACT||g->action.kind!=PLAY_ACTION_SHOT)return;
 const PlayAction *a=&g->action;
 bool other=a->actor!=a->target;
 unsigned t=age(g),moment=impact(g);
 if(a->actor==GP_PLAYER){
  // DeathManager.Kill resets the scene on the first covered frame (.08 s).
  // present() initialized all three groups to their resting transforms.
  if(!other&&g->resolved&&g->event.shell==GP_LIVE&&t>=moment+5)return;
  unsigned lower=other?303:315;
  if(t>=lower)PLAY_KEYS(&model[1],keyPlace,t-lower);
  else if(t>=183){
   if(other)PLAY_KEYS(&model[1],keyLower,t-183);
   else PLAY_KEYS(&model[1],keyCycle,t-183);
  }else if(t<15)PLAY_KEYS(&model[1],keyRaise,42+t);
  else if(other)PLAY_KEYS(&model[1],keyOther,t-15);
  else PLAY_KEYS(&model[1],keyOwn,t-15);
  if(!other)framePlayer(model,t);
 }else{
  unsigned start=other?114:126;
  if(dealerHit(g))PLAY_KEYS(&model[1],keyRecover,t-moment);
  else if(t>=moment+156)PLAY_KEYS(&model[1],keySet,t-moment-156);
  else if(t>=moment+24){
   if(other)PLAY_KEYS(&model[1],keyReply,t-moment-24);
   else PLAY_KEYS(&model[1],keyReturn,t-moment-24);
  }else if(t>=start){
   if(other)PLAY_KEYS(&model[1],keyOppose,t-start);
   else PLAY_KEYS(&model[1],keySelf,t-start);
  }else if(g->dealerCarry)PLAY_KEYS(&model[1],keyReturn,102);
  else if(t>=39)PLAY_KEYS(&model[1],keyLift,t-39);
 }
}
