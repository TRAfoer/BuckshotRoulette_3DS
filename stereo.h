#pragma once
// Calibrated against paired 400x240 captures. Keep the far-field separation
// within three pixels. Continuous distance limits follow the actual lens
// through pans (including interrupted pans), independent of the game clock.
static inline float stereoNear(float current,V3 eye,enum Socket socket,float focus){
 V3 delta=sub(eye,sockets[socket].cam.eye);
 float radius=current-focus;
 if(radius<=0)return current;
 float d2=dot(delta,delta);
 return d2<radius*radius?focus+sqrtf(d2):current;
}
static inline float stereoFocus(const Game *g,const Lens *lens){
 if(g->screen==ENTRY)return 10.f;
 if(g->screen==ENDING)return 1.45f;
 V3 eye=lens->cam.eye;
 float focus=10.f;
 focus=stereoNear(focus,eye,S_HEALTH,2.6f);
 focus=stereoNear(focus,eye,S_TRAY,3.f);
 focus=stereoNear(focus,eye,S_YESNO,3.2f);
 focus=stereoNear(focus,eye,S_CUT,3.5f);
 focus=stereoNear(focus,eye,S_GROW,3.6f);
 if(g->screen==CONSOLE_SETUP){
  focus=stereoNear(focus,eye,S_CONSOLE,1.1f);
  focus=stereoNear(focus,eye,S_RIG,2.6f);
  focus=stereoNear(focus,eye,S_INSERT,2.f);
 }
 if(g->screen==GRANT||g->screen==CASE_OPEN||g->screen==CASE_CLOSE)
  focus=stereoNear(focus,eye,S_CASE,6.5f);
 if(g->screen==PRIZE||g->screen==PRIZE_OPEN)
  focus=stereoNear(focus,eye,S_CASH,5.f);
 return focus;
}
static inline float stereoLevel(float value){
 return !(value>0.f)?0.f:value>=1.f?1.f:value;
}
// The bottle passes close to the camera between ticks 42 and 60.
// Reduce inter-eye separation smoothly, without moving the focus plane or
// changing the centre camera. The view returns to the room under blackout.
static inline float stereoStrength(const Game *g,float slider){
 if(g->screen==ACT&&g->action.kind==PLAY_ACTION_SHOT&&
    g->action.actor==GP_PLAYER&&g->action.target==GP_PLAYER){
  // The first-person close-up reaches depth .85. Ease the eye spacing
  // down before the model crosses the lower edge, then restore it as it
  // recedes. The focus plane and the centre camera never change.
  unsigned t=age(g);
  if(t<=48||t>=240||(g->resolved&&g->event.shell==GP_LIVE&&t>=impact(g)+5))return slider;
  float k=t<68?(t-48)/20.f:t>200?(240-t)/40.f:1.f;
  return slider*(1.f-.78f*k*k*(3.f-2.f*k));
 }
 if(g->screen!=ENTRY||(g->pillStage!=1&&g->pillStage!=2))return slider;
 unsigned tick=g->now-g->pillTime;
 if(tick<=42)return slider;
 if(tick>=60)return slider*.45f;
 float k=(tick-42)/18.f;
 return slider*(1.f-.55f*k*k*(3.f-2.f*k));
}
// The lower LCD stays latched until its next transfer. In CHOICE the
// overhead view contains the player's grid only. No moving camera, hands,
// lamps or contacts are visible here once the transition is finished.
// Reuse only within a single stationary selection. Return to the full
// draw path on focus changes, notices, pause, post effects or scene cuts.
static inline bool reuseTouchView(const Game *g,bool continuous,float exposure,unsigned visibility){
 static bool valid;
 static unsigned origin;
 static int focus;
 static unsigned char previous[2][8];
 bool stable=continuous&&!g->paused&&g->screen==CHOICE&&age(g)>PAN_TICKS&&
             exposure==1.f&&visibility==255&&g->now>=g->noticeUntil;
 bool same=valid&&stable&&g->origin==origin&&g->focus==focus;
 if(stable)for(int side=0;side<2;side++)for(int k=0;k<8;k++){
  int type=g->view.inventory[side][k];
  if(previous[side][k]!=type)same=false;
  previous[side][k]=type;
 }
 valid=stable;origin=g->origin;focus=g->focus;
 return same;
}
#ifdef __3DS__
static C3D_RenderTarget *rightEye;
#ifndef STEREO_TEST
static int eyeSign;
#endif
static float eyeShift,eyeConvergence;
static void stereoTarget(void){
 // The depth-enabled scene buffer is reused. Only the final colour
 // image must survive independently until both LCD transfers are queued.
 rightEye=C3D_RenderTargetCreate(240,400,GPU_RB_RGBA8,-1);
 if(rightEye)C3D_RenderTargetSetOutput(rightEye,GFX_TOP,GFX_RIGHT,TRANSFER);
 gfxSet3D(rightEye!=NULL);
 char msg[96];
 int n=snprintf(msg,sizeof msg,"R24EYES available=%d vram=%lu\n",!!rightEye,(unsigned long)vramSpaceFree());
 if(n>0&&n<(int)sizeof msg)svcOutputDebugString(msg,n);
}
static void stereoProjection(C3D_Mtx *m,const Game *g,const Lens *lens){
 // The LCD orientation is rotated. Row 1 is horizontal. The W term
 // separates the parallel cameras and Z cancels it at the focus plane.
 eyeConvergence=stereoFocus(g,lens);
 m->r[1].w+=eyeConvergence*eyeShift;
 m->r[1].z+=eyeShift;
}
#endif
