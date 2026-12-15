#include "stereo.h"
static void drawSignature(const Game *g,const C3D_Mtx *vp);
#include "table_pose.h"
static float angleAt(const float *values,unsigned n,unsigned ticks){
 float t=limitf(ticks*.5f,0,n-1);
 unsigned i=(unsigned)t;
 return i+1<n?values[i]+(t-i)*(values[i+1]-values[i]):values[i];
}
static void updateDeck(const Game *g,C3D_Mtx m[NUM_MODELS]){
 if(g->screen<CLEAR_DECK||g->screen==ERROR_VIEW)return;
 unsigned end=sizeof openDeck/sizeof openDeck[0]-1;
 float phase=deckTime(g)/(float)SHOW_TICKS;
 float pos=phase*end;
 unsigned i=(unsigned)pos,j=i==end?i:i+1;
 for(int p=0;p<8;p++)for(int r=0;r<3;r++){
  float offset=openDeck[i][p][r]+(pos-i)*(openDeck[j][p][r]-openDeck[i][p][r]);
  if(p<4&&g->screen==CLEAR_DECK)offset+=sink[clearFrame(g)][p][r]/4096.f;
  m[4+p].r[r].w=offset;
 }
 if(g->screen==CASE_OPEN||g->screen==GRANT||g->screen==CASE_CLOSE){
  casePart(&m[16],g,0);
  casePart(&m[17],g,3);
 }
 if(trayOnScreen(g)){
  float a=g->screen==REVEAL?angleAt(showAngle,sizeof showAngle/sizeof(float),age(g)):
    angleAt(hideAngle,sizeof hideAngle/sizeof(float),closeAt(g));
  C3D_Mtx *plate=m+12;
  float c=cosf(a),s=sinf(a);
  plate->r[0].x=c;plate->r[0].y=-s;plate->r[0].w=(1-c)*hinge[0]+s*hinge[1];
  plate->r[1].x=s;plate->r[1].y=c;plate->r[1].w=(1-c)*hinge[1]-s*hinge[0];
 }
}
#include "view.h"
#include "entrance_draw.h"
static void present(const Game *g,C3D_Mtx model[NUM_MODELS],float *gain,float *pulse,bool *paper){
 unsigned t=age(g);
 for(int i=0;i<NUM_MODELS;i++)Mtx_Identity(&model[i]);
 updateDeck(g,model);
 *paper=g->greeting==FIRST_VISIT&&(g->screen==SIGN||(g->screen==ENTRY&&g->entrance.phase==PLAY_ENTRANCE_ENTER));*gain=1;*pulse=0;
 if(g->screen==FADE)*gain=menuLamps(g);
 // The floor-to-standing transition already faded up over two seconds.
 // Do not flash black again when the door becomes interactive.
 if(g->screen==ENTRY&&!(g->greeting==WELCOME_BACK&&g->entrance.phase==PLAY_ENTRANCE_BATHROOM))
  *gain=1+play_entrance_flow_view(&g->entrance,g->now).brightness/16.f;
 if(g->screen==ENTRY&&g->pillChosen)*gain=pillGain(g);
 // SignatureManager.SetupWaiver has already placed the sheet before
 // the door opens. Keep its first transform across the camera cut.
 if(g->screen==ENTRY&&*paper)TRACK(&model[2],contract,0);
 if(g->screen==SIGN){
  const PlayWaiverFlow *w=&g->waiver;
  float f=w->phase<=PLAY_WAIVER_READY?0:w->phase==PLAY_WAIVER_PICKUP?(g->now-w->pickup_origin)/(float)T_WAIVER:
   w->phase==PLAY_WAIVER_RETURN?1-(g->now-w->origin)/140.f:1;
  TRACK(&model[2],contract,f);
 }
 if(g->screen==RAISE||g->screen==AIM)PLAY_KEYS(&model[1],keyRaise,g->screen==AIM?42+t:t);
 if(g->screen==LOADING){
  unsigned begin=loadLead(g)+39;
  unsigned setDown=returnHomeAt(g);
  if(t>=setDown)PLAY_KEYS(&model[1],keySet,t-setDown);
  else if(t>=setDown-48)PLAY_KEYS(&model[1],keyReady,t-(setDown-48));
  else if(t>=begin)PLAY_KEYS(&model[1],keyLift,t-begin);
 }
 if(g->screen==PAYOUT)model[3].r[1].w=-22;
 tableAction(g,model);
 if(g->screen==ACT){
  const PlayAction *a=&g->action;
  if(a->kind==PLAY_ACTION_ITEM&&a->actor==GP_PLAYER&&t>=takeDelay(g)){
   unsigned f=t-takeDelay(g);
   if(a->effect==GP_BEER)PLAY_KEYS(&model[1],keyDrink,f);
   if(a->effect==GP_MAGNIFIER)PLAY_KEYS(&model[1],keyInspect,f);
   if(a->effect==GP_HANDSAW)PLAY_KEYS(&model[1],keyCut,f);
  }
  if(a->kind==PLAY_ACTION_SHOT){
   unsigned moment=impact(g);
   if(g->resolved&&g->event.shell==GP_LIVE){
    float d=(float)t-moment;
    *pulse=limitf(1-d/12,0,1);
   }
  }
 }
}
#include "contact.h"
static C3D_Tex floorTex,hud,upperHud;
static C3D_RenderTarget *floorScene,*touchTarget;
static bool floorAllocated,hudAllocated,upperAllocated;
// Evaluate the time-dependent transforms once. The lower camera used
// the unmodified head transform in R20, so retain it for that view.
typedef struct {
 C3D_Mtx model[NUM_MODELS],lowerHead;
 float gain,pulse,retreat;
 bool paper;
 Acting acting;
 Performance perf;
 unsigned alpha;
} FramePose;
static FramePose framePose;
static void updateFaceLight(const Game *g,Acting acting,Cue look,float bob);
static void preparePose(const Game *g){
 C3D_Mtx *model=framePose.model;
 float gain,pulse;bool paper;
 present(g,model,&gain,&pulse,&paper);
 Acting acting=actingAt(g);
 Cue look={0};float bob=bobAt(g->now);
 const Arrival *arrival=arrivalAt(g);
 if(arrival){
  arrivalPose(&model[3],arrival->m[0]);
  model[3].r[1].w+=bob;
 }
 Performance perf=perform(acting);
 prepareStock(g);
 framePose.lowerHead=model[3];
 if(!acting.hidden&&activeBank==BANK_TABLE){
  const float *target=NULL;
  if(lookingForItem(g)){
   bool stolen=borrowing(g);
   int slot=stolen?g->action.stolen_slot:g->action.slot;
   if(slot>=0&&slot<8)target=slots3d[stolen?GP_PLAYER:GP_DEALER][actingItem(g)-1][slot]+9;
  }
  look=headAt(g,acting,target);
  ArtPose head=sampleTake(look.take,look.t);
  if(head.a.n&&!art.cmd[head.a.first].mesh){
   sampleTransform(&model[3],head,0);
   model[3].r[1].w+=bob;
  }
 }
 updateFaceLight(g,acting,look,bob);
 unsigned alpha=segmentDraw(g,model);
 framePose.gain=gain;framePose.pulse=pulse;framePose.paper=paper;
 framePose.acting=acting;framePose.perf=perf;framePose.alpha=alpha;
 // The table shadow and the overhead pass use the same physical position.
 // The authored first-person view remains untouched for both eyes.
 framePose.retreat=overheadRetreat(g);
 if(contactEnabled(g)){
  if(framePose.retreat)shiftTableModel(model,-framePose.retreat);
  drawContact(g,model,&perf,alpha);
  if(framePose.retreat)shiftTableModel(model,framePose.retreat);
 }else contacts.valid=false;
}
// Apply room attenuation to reflected light before the existing seven
// thresholds. Keep emitting surfaces and individually calibrated meshes
// (paper, faces, recessed motor well) on their own authored light tracks.
static inline float roomGain(const Batch *b){
 if(b->flags&4)return 1.f;
 if(b->actor==2||b->actor==3)return 1.f;
 if(b->tex==0&&activeBank!=BANK_BATH)return 1.f;
 if(activeBank==BANK_BATH)return .81f;
 if(activeBank==BANK_APPROACH&&b->tex!=0)return .86f;
 if(b->actor>=4&&b->actor<=12)return .80f;
 return b->actor==0?.80f:.89f;
}
#include "rescue.h"
#include "heaven.h"
#include "sign_controls.h"
// Focus changes use the two original 3D bracket pivots (main.scn 376/378).
// Reproject through the live view, including zoom, instead of copying the
// touch layout to the upper display. The overlay is shared by both eyes.
static int focusUpperX,focusUpperY;
static bool showEntryMarker(const Game *g){
 return g->screen==ENTRY&&g->showEntryFocus&&g->now-g->focusSince<36&&
        pairedEntry(g)&&lowerScene(g);
}
static void locateEntryMarker(const Game *g,const C3D_Mtx *vp){
 static const float targets[][3]={{-138.6430054f,4.4053702f,-2.3918500f},
                                  {-157.1580048f,2.0103500f,-12.1008997f}};
 const float *p=targets[g->focus!=0];
 float v[4];
 for(int k=0;k<4;k++){
  const C3D_FVec *r=vp->r+k;
  v[k]=r->x*p[0]+r->y*p[1]+r->z*p[2]+r->w;
 }
 focusUpperX=v[3]>.01f?(int)(200.5f-200.f*v[1]/v[3]):-100;
 focusUpperY=v[3]>.01f?(int)(120.5f-120.f*v[0]/v[3]):-100;
}
// The overhead camera is 16 units above the table. At that distance
// the room's 0.05 near plane puts ~0.078 units in one D16 step, enough
// to merge the two sides of thin props or expose their internal faces.
// 3.2 gives ~0.0012 per step while retaining the existing depth buffer.
static const float tableNear=3.2f;
static void scenePass(const Game *g,bool lower){
 C3D_RenderTarget *dest=lower?floorScene:scene;
 C3D_RenderTargetClear(dest,C3D_CLEAR_ALL,lower?0x000000ff:0x080506ff,0);
 C3D_FrameDrawOn(dest);
 C3D_SetViewport(0,0,240,lower?320:400);
 if(lower&&g->screen==ENTRY){drawEntryControls(g);return;}
 if(lower&&g->screen==SIGN){drawSignControls(g);return;}
 if(g->screen==HEAVEN){drawHeaven(g,lower);return;}
 if(g->screen==RESCUE){drawRescue(age(g)-RESCUE_OPEN);return;}
 C3D_Mtx *model=framePose.model;
 if(lower){
  model[3]=framePose.lowerHead;
  if(framePose.retreat)shiftTableModel(model,-framePose.retreat);
 }
 float gain=framePose.gain,pulse=framePose.pulse;
 bool paper=framePose.paper;
 Acting acting=framePose.acting;
 Performance perf=framePose.perf;
 unsigned alpha=framePose.alpha;
 bool useShadow=contactEnabled(g);
 C3D_FVUnifSet(GPU_VERTEX_SHADER,uShadow,.5f,.5f,0,0);
 if(useShadow)C3D_TexBind(1,&contactMap);
 Lens lens;
 bool prizeTouch=lower&&g->screen==PRIZE;
 bool title=activeBank==BANK_MENU;
 int current=viewFor(g,lower&&!title&&!prizeTouch,&lens);
 if(title)lens.fov=54;
 if(activeBank==BANK_CAR){lens.fov=60;gain*=.88f;} // EndingManager.SetupEnding
 Camera cam=lens.cam;
 bool overhead=lower&&activeBank==BANK_TABLE&&(current==CAM_PAD||current==CAM_DONOR);
 Mtx_PerspTilt(&proj,lens.fov*((float)M_PI/180.f),(lower?320.f:400.f)/240.f,overhead?tableNear:nearClip,farClip,false);
 // The tilted LCD projection maps camera Y to X. Apply effects only to
 // the top 3D layer, never to the touch plane, signature or HUD.
 if(!lower&&!title){
  const BrView *v=&cameraLink.view;
  proj.r[0].y*=v->zoom;proj.r[1].x*=v->zoom;
  proj.r[0].z+=v->dy;proj.r[1].z-=v->dx;
  if(eyeSign)stereoProjection(&proj,g,&lens);
 }
 if(title&&lower){
  // Contiguous 240-line frusta with a narrower lower LCD. Tilt maps Y to X.
  C3D_Mtx shift,offset;Mtx_Identity(&shift);shift.r[0].w=2;
  Mtx_Multiply(&offset,&shift,&proj);proj=offset;
 }
 Basis basis=axes(cam);
 V3 dir[3]={basis.right,basis.up,{-basis.f.x,-basis.f.y,-basis.f.z}};
 C3D_Mtx view,combined,full[NUM_MODELS];Mtx_Identity(&view);
 for(int i=0;i<3;i++){
  view.r[i].x=dir[i].x;view.r[i].y=dir[i].y;view.r[i].z=dir[i].z;
  view.r[i].w=-dot(dir[i],cam.eye);
 }
 Mtx_Multiply(&combined,&proj,&view);
 for(int i=0;i<NUM_MODELS;i++)Mtx_Multiply(&full[i],&combined,&model[i]);

 for(int i=0;i<6;i++)C3D_TexEnvInit(C3D_GetTexEnv(i));
 C3D_TexEnv *env=C3D_GetTexEnv(0);
 C3D_TexEnvSrc(env,C3D_Both,GPU_TEXTURE0,GPU_PRIMARY_COLOR,GPU_PRIMARY_COLOR);
 C3D_TexEnvFunc(env,C3D_Both,GPU_MODULATE);
 env=C3D_GetTexEnv(1);
 C3D_TexEnvSrc(env,C3D_RGB,GPU_PREVIOUS,GPU_CONSTANT,GPU_PREVIOUS);
 C3D_TexEnvFunc(env,C3D_RGB,GPU_MODULATE);
 C3D_TexEnvScale(env,C3D_RGB,activeBank==BANK_CAR?GPU_TEVSCALE_4:GPU_TEVSCALE_2);
 C3D_TexEnvSrc(env,C3D_Alpha,GPU_PREVIOUS,GPU_CONSTANT,GPU_PREVIOUS);
 C3D_TexEnvFunc(env,C3D_Alpha,GPU_MODULATE);
 C3D_TexEnvColor(env,0xff000000|0x010101*(u32)(gain*255+.5f));
 env=C3D_GetTexEnv(2);
 C3D_TexEnvSrc(env,C3D_RGB,GPU_PREVIOUS,GPU_CONSTANT,GPU_PREVIOUS);
 C3D_TexEnvFunc(env,C3D_RGB,GPU_ADD);
 C3D_TexEnvColor(env,0xff000000|((u32)(pulse*85)<<16)|((u32)(pulse*162)<<8)|(u32)(pulse*245));
 if(title||prizeTouch||activeBank==BANK_CAR){
  drawExtra(g,&combined,&proj,model,lower);
  return;
 }
 Pose pose=rail[current-bankSpec[activeBank].first];
 // The two packed endpoints see different static halves of the desk.
 // Extend the traversal only during a pan, keeping one set of moving
 // models, one shadow texture and one lower-screen render pass.
 u32 primaryEnd=pose.first+pose.count;
 bool sliding=lower&&current==CAM_PAD&&lens.cam.eye.x!=sockets[S_PAD].cam.eye.x;
 if(sliding){
  const Pose *other=&rail[CAM_DONOR-bankSpec[activeBank].first];
  pose.count+=other->count;
 }
 u32 packedEnd=pose.first+pose.count;
 u32 drawEnd=packedEnd+(sliding?sizeof panBatches/sizeof *panBatches:0);
 C3D_FVUnifSet(GPU_VERTEX_SHADER,uUnpack,posScale,uvScale,1.f/255.f,DESK_SCALE*.5f);
 C3D_BufInfo *bi=C3D_GetBufInfo();
 BufInfo_Init(bi);BufInfo_Add(bi,vtx,16,3,0x210);
 bool liftMoving=(g->screen==CASE_OPEN&&caseTime(g)>0&&caseTime(g)<100)||
                 (g->screen==CASE_CLOSE&&age(g)<104);
 unsigned deck=deckTime(g);
 bool moving=liftMoving||(deck>0&&deck<SHOW_TICKS)||(g->screen==CLEAR_DECK&&clearFrame(g)>CLEAR_START&&clearFrame(g)<72);
 // The flip exposes a narrow view into the well even with both outer lids shut.
 bool flip=trayOnScreen(g)&&age(g)<20;
 // The paper keeps its own depth-tested motion. Only the upper scene
 // behind it becomes ready early, without advancing any deck tracks.
 bool hideTableProp=paper&&(lower||!signingTable(g));
 bool receiving=false;
 bool hideFace=acting.hidden||acting.alternate||
      (activeBank==BANK_TABLE&&!boxVisible(&full[3],faceBounds));
 // Fixed lenses admit a conservative subrange of the already packed stream.
 // During pans, shakes outside the known envelope, or independent crops,
 // use the original untrimmed batches. Both eyes use the same ranges.
 const struct DrawRange *ranges=NULL;
 if(activeBank==BANK_TABLE&&!lower&&cameraLink.view.zoom>=.999f&&
    fabsf(cameraLink.view.dx)<=.051f&&fabsf(cameraLink.view.dy)<=.051f){
  for(unsigned k=0;k<S_PAD;k++){
   if(!memcmp(sockets+k,&lens,sizeof lens)){ranges=fixedRanges[k];break;}
  }
 }
 float previousGain=-1.f;
 u32 last=NUM_MODELS;
 for(u32 i=pose.first;i<drawEnd;i++){
  // Only the moving view needs the narrow side faces outside both
  // endpoints. They use the original vertex format and table material.
  bool edge=i>=packedEnd;
  Batch b=edge?panBatches[i-packedEnd]:batch[i];
  if(i>=primaryEnd&&b.actor)continue;
  if(edge&&i==packedEnd){
   bi=C3D_GetBufInfo();BufInfo_Init(bi);BufInfo_Add(bi,quad+8,sizeof(Vertex),3,0x210);
  }
  if(b.flags&(8|16))continue;
  if(hideSmoker(g,b.tex))continue;
  if(b.actor==18&&consoleActive(g))continue;
  if(b.actor==3&&hideFace)continue;
  // Both views use the same world transform. Only the frustum or an
  // actual occluder should remove a moving prop from the table view.
  if((b.actor==2&&!paper)||(b.actor==1&&hideTableProp))continue;
  if(b.actor==2&&paper&&g->waiver.phase>=PLAY_WAIVER_PICKUP&&g->now-g->waiver.pickup_origin>=75)continue;
  // Render machinery only while the hole above it is open.
  if((b.flags&4)&&!moving&&!flip)continue;
  if(!moving&&((!deck&&b.actor>=4&&b.actor<8)||(deck==SHOW_TICKS&&b.actor>=8&&b.actor<12)))continue;
  if(ranges){
   struct DrawRange range=ranges[i];
   if(!range.n)continue;
   b.start+=range.skip;b.count=range.n;
  }
  // Coalesce consecutive, identically lit pieces (notably the 32 indicator
  // quads) only when there is no padding or intervening transform.
  if(!b.actor&&!(b.flags&~3u))while(i+1<packedEnd){
   Batch q=batch[i+1];
   if(q.actor||q.flags!=b.flags||q.tex!=b.tex)break;
   if(ranges){q.start+=ranges[i+1].skip;q.count=ranges[i+1].n;}
   if(!q.count||q.start!=b.start+b.count||q.count>65535-b.count)break;
   b.count+=q.count;i++;
  }
  if(b.flags&128){
   if(!alpha)continue;
   b.actor=15;
  }
  bool receive=useShadow&&(b.flags&0x80000000u)&&!(b.actor==12&&trayOnScreen(g));
  // Each lid has a different rest transform. Sample the same world-space
  // point on either side of a seam, including during the deck animation.
  if(receive&&(!receiving||last!=b.actor)){
   const C3D_Mtx *m=&model[b.actor];
   C3D_FVUnifSet(GPU_VERTEX_SHADER,uShadow,.5f+m->r[0].w*(DESK_SCALE*.5f),
                  .5f+m->r[2].w*(DESK_SCALE*.5f),0,0);
  }
  if(receive!=receiving){contactReceiver(receive);receiving=receive;}
  if(b.flags&32)b.actor=13;
  float base=roomGain(&b);
  if(last!=b.actor||base!=previousGain){
   previousGain=base;
   float light=gain*base;
   if(b.actor>=4&&b.actor<12){
    int k=b.actor-4;
    float drop=model[b.actor].r[1].w;
    if(k<4)drop-=openDeck[sizeof openDeck/sizeof openDeck[0]-1][k][1];
    light*=limitf(1.f+drop*.165f,.29f,1.f);
   }
   C3D_TexEnvColor(C3D_GetTexEnv(1),((b.actor==15?alpha:255u)<<24)|0x010101*(u32)(light*255+.5f));
   C3D_FVUnifMtx4x4(GPU_VERTEX_SHADER,uProj,&full[b.actor]);
   C3D_TexEnvColor(C3D_GetTexEnv(2),0xff000000|((u32)(pulse*85)<<16)|
     ((u32)(pulse*162)<<8)|(u32)(pulse*245));
   last=b.actor;
  }
  C3D_Tex *im=&images[b.tex];
  GPU_TEXTURE_WRAP_PARAM wrap=(b.flags&2)?GPU_CLAMP_TO_EDGE:GPU_REPEAT;
  C3D_TexSetWrap(im,wrap,wrap);
  GPU_TEXTURE_FILTER_PARAM filter=(!lower&&cameraLink.view.linear)?GPU_LINEAR:GPU_NEAREST;
  C3D_TexSetFilter(im,filter,filter);
  C3D_TexBind(0,im);
  // The detachable section uses an opaque RGB565 material. The source
  // blend flag is needed only during its fade. Otherwise distant faces
  // and later hand meshes must fail depth testing behind its surface.
  bool blend=b.actor==15 ? alpha<255 : (b.flags&1)!=0;
  C3D_DepthTest(true,GPU_GEQUAL,blend?GPU_WRITE_COLOR:GPU_WRITE_ALL);
  C3D_AlphaTest(blend,GPU_GREATER,0);
  C3D_AlphaBlend(GPU_BLEND_ADD,GPU_BLEND_ADD,blend?GPU_SRC_ALPHA:GPU_ONE,
            blend?GPU_ONE_MINUS_SRC_ALPHA:GPU_ZERO,GPU_ONE,GPU_ZERO);
  if(edge)C3D_DrawArrays(GPU_TRIANGLES,b.start,b.count);
  else if(b.flags&64){
   unsigned cut=b.flags>>8;
   C3D_DrawElements(GPU_TRIANGLES,cut,C3D_UNSIGNED_SHORT,idx+b.start);
   C3D_FVUnifMtx4x4(GPU_VERTEX_SHADER,uProj,&full[14]);
   C3D_DrawElements(GPU_TRIANGLES,b.count-cut,C3D_UNSIGNED_SHORT,idx+b.start+cut);
   last=14;
  }else C3D_DrawElements(GPU_TRIANGLES,b.count,C3D_UNSIGNED_SHORT,idx+b.start);
 }
 if(receiving)contactReceiver(false);
 C3D_TexEnvColor(C3D_GetTexEnv(2),0xff000000);
 C3D_TexEnvColor(C3D_GetTexEnv(1),0xffffffff);
 if(g->screen==ENTRY){
  if(eyeSign<=0&&showEntryMarker(g))locateEntryMarker(g,&combined);
  drawEntrance(g,&combined,gain,false);
  return;
 }
 drawStock(&combined);
 if(activeBank==BANK_TABLE){
  drawPerformance(&perf,&combined,gain);
  if(!lower&&acting.alternate&&!acting.hidden){
   Performance altered={.prop=sampleTake(actor_damaged,0)};
   drawPerformance(&altered,&full[3],gain);
  }
  C3D_TexEnvColor(C3D_GetTexEnv(1),0xffffffff);
  drawExtra(g,&combined,&proj,model,lower);
  if(!lower&&g->screen==SIGN)drawSignature(g,&combined);
 }
}
// Each pass adds one RGB step. Four TEV stages turn a 1/255 input
// difference into a saturated mask. This also quantizes moving 3D meshes.
static void gradePass(bool lower,float exposure,unsigned visibility,unsigned slide){
 if(slide)C3D_RenderTargetClear(touchTarget,C3D_CLEAR_ALL,0x000000ff,0);
 C3D_FrameDrawOn(lower?touchTarget:eyeSign>0?rightEye:display);
 C3D_SetViewport(0,0,240,lower?320:400);
 C3D_Mtx identity;Mtx_Identity(&identity);
 // LCD Y runs along the tilted target's reversed X axis. Move the
 // seven existing grading passes together, with no extra texture copy.
 if(slide){
  identity.r[0].w=-(float)slide/120.f;
  visibility=(visibility*(240-slide)+120)/240;
 }
 C3D_FVUnifMtx4x4(GPU_VERTEX_SHADER,uProj,&identity);
 C3D_FVUnifSet(GPU_VERTEX_SHADER,uUnpack,1,1.f/512.f,1.f/255.f,1);
 C3D_BufInfo *bi=C3D_GetBufInfo();
 BufInfo_Init(bi);BufInfo_Add(bi,quad+(lower?4:0),sizeof(Vertex),3,0x210);
 C3D_TexBind(0,lower?&floorTex:&surface);
 C3D_DepthTest(false,GPU_ALWAYS,GPU_WRITE_COLOR);
 C3D_AlphaTest(false,GPU_ALWAYS,0);
 for(int i=0;i<6;i++){
  C3D_TexEnv *e=C3D_GetTexEnv(i);
  C3D_TexEnvInit(e);
  if(i<4)C3D_TexEnvScale(e,C3D_RGB,GPU_TEVSCALE_4);
  if(i==0||i==4){
   C3D_TexEnvSrc(e,C3D_RGB,i?GPU_PREVIOUS:GPU_TEXTURE0,GPU_CONSTANT,GPU_PREVIOUS);
   C3D_TexEnvFunc(e,C3D_RGB,i?GPU_MODULATE:GPU_SUBTRACT);
  }
  if(i==0)C3D_TexEnvSrc(e,C3D_Alpha,GPU_PRIMARY_COLOR,GPU_PRIMARY_COLOR,GPU_PRIMARY_COLOR);
 }
 for(int i=1;i<=7;i++){
  u32 threshold=(255*i-1)/7;
  // Apply exposure to the completed scene, before quantisation. UI glyphs
  // and selectors are submitted later and never receive these gains.
  if(exposure!=1.f)threshold=exposure>0.f?(u32)limitf((threshold+1)/exposure-.5f,0,255):255;
  // The ending view blocker is applied after posterization. Keep all
  // thresholds intact and scale the seven accumulated output levels.
  u32 level=(visibility*i+3)/7-(visibility*(i-1)+3)/7;
  C3D_TexEnvColor(C3D_GetTexEnv(0),0xff000000|0x010101*threshold);
  C3D_TexEnvColor(C3D_GetTexEnv(4),0xff000000|0x010101*level);
  C3D_AlphaBlend(GPU_BLEND_ADD,GPU_BLEND_ADD,GPU_ONE,i==1?GPU_ZERO:GPU_ONE,GPU_ONE,GPU_ZERO);
  C3D_DrawArrays(GPU_TRIANGLE_STRIP,0,4);
 }
}
static bool targets(void){
 display=C3D_RenderTargetCreate(240,400,GPU_RB_RGBA8,GPU_RB_DEPTH16);
 if(!display||!C3D_TexInitVRAM(&surface,256,512,GPU_RGBA8))return false;
 initializedSurface=true;
 C3D_TexSetFilter(&surface,GPU_NEAREST,GPU_NEAREST);
 C3D_TexSetWrap(&surface,GPU_CLAMP_TO_EDGE,GPU_CLAMP_TO_EDGE);
 scene=C3D_RenderTargetCreateFromTex(&surface,GPU_TEXFACE_2D,0,GPU_RB_DEPTH24_STENCIL8);
 if(!scene)return false;
 C3D_RenderTargetSetOutput(display,GFX_TOP,GFX_LEFT,TRANSFER);
 touchTarget=C3D_RenderTargetCreate(240,320,GPU_RB_RGBA8,GPU_RB_DEPTH16);
 if(!touchTarget||!C3D_TexInitVRAM(&floorTex,256,512,GPU_RGBA8))return false;
 floorAllocated=true;
 C3D_TexSetFilter(&floorTex,GPU_NEAREST,GPU_NEAREST);
 floorScene=C3D_RenderTargetCreateFromTex(&floorTex,GPU_TEXFACE_2D,0,GPU_RB_DEPTH16);
 if(!floorScene||!C3D_TexInit(&hud,256,512,GPU_RGBA8))return false;
 hudAllocated=true;
 if(!C3D_TexInit(&upperHud,256,512,GPU_RGBA8))return false;
 upperAllocated=true;
 C3D_TexSetFilter(&upperHud,GPU_NEAREST,GPU_NEAREST);
 C3D_TexSetFilter(&hud,GPU_NEAREST,GPU_NEAREST);
 C3D_RenderTargetSetOutput(touchTarget,GFX_BOTTOM,GFX_LEFT,TRANSFER);
 if(!C3D_TexInitVRAM(&contactMap,CONTACT_RES,CONTACT_RES,GPU_RGBA8))return false;
 contactAllocated=true;
 C3D_TexSetFilter(&contactMap,GPU_LINEAR,GPU_LINEAR);
 C3D_TexSetWrap(&contactMap,GPU_CLAMP_TO_EDGE,GPU_CLAMP_TO_EDGE);
 contactTarget=C3D_RenderTargetCreateFromTex(&contactMap,GPU_TEXFACE_2D,0,-1);
 if(!contactTarget)return false;
 stereoTarget();
 C3D_AttrInfo *a=C3D_GetAttrInfo();
 AttrInfo_Init(a);
 AttrInfo_AddLoader(a,0,GPU_SHORT,4);
 AttrInfo_AddLoader(a,1,GPU_SHORT,2);
 AttrInfo_AddLoader(a,2,GPU_UNSIGNED_BYTE,4);
 C3D_CullFace(GPU_CULL_NONE);
 return true;
}
