#pragma once
// One overhead GPU pass shared by the two LCD cameras. The clip volume spans
// just above the playing surface. The nearest contacts win, even where faces
// overlap. Neither screen needs a depth copy or a CPU rasterization step.
enum {CONTACT_RES=128};
#define DESK_SCALE (1.f/14.f)
#ifdef CONTACT_QA
static bool omitContacts;
#endif
static bool signingTable(const Game *g){
 return g->screen==SIGN&&g->greeting==FIRST_VISIT&&signatureTableReady(&g->waiver);
}
static bool contactEnabled(const Game *g){
#ifdef CONTACT_QA
 if(omitContacts)return false;
#endif
 return activeBank==BANK_TABLE&&((g->screen>=CLEAR_DECK&&g->screen<DEFEAT)||signingTable(g));
}
static unsigned segmentDraw(const Game *g,C3D_Mtx *model){
 if(itemAction(g,GP_HANDSAW)&&age(g)>=cutAt(g)){
  unsigned u=age(g)-cutAt(g);
  if(g->action.actor==GP_PLAYER)PLAY_JOINT(&model[15],keyLooseUser,u);
  else PLAY_JOINT(&model[15],keyLooseDealer,u);
  return 255;
 }
 model[15]=model[1];
 return segmentAlpha(g);
}
// The contact texture has a fixed light and no view-dependent inputs.
// Reuse only static hand poses and compare the complete caster transforms,
// including focus lifts. Any moving or fading loose object forces a redraw.
static struct {
 bool valid;
 unsigned alpha,count;
 C3D_Mtx main,parts[3];
 StockPose stock[17];
 Loose loose[2];
 Performance perf;
} contacts;
static bool sameCasters(ArtSpan a,ArtSpan b){
 return a.n==b.n&&(a.first==b.first||!memcmp(art.cmd+a.first,art.cmd+b.first,a.n*sizeof(ArtCommand)));
}
static bool reuseContacts(const Game *g,const C3D_Mtx *model,const Performance *perf,unsigned alpha){
 if(g->screen!=CHOICE&&g->screen!=GRANT&&g->screen!=CASE_OPEN&&g->screen!=CASE_CLOSE&&
    g->screen!=COUNTER&&g->screen!=PREVIEW&&g->screen!=REVEAL&&g->screen!=THINK){
  contacts.valid=false;return false;
 }
 for(int i=0;i<2;i++){
  const Loose *p=&g->loose[i];
  if(p->track&&(p->fading||g->now-p->at<95)){contacts.valid=false;return false;}
 }
 if(contacts.valid&&contacts.alpha==alpha&&contacts.count==stockCount&&
    !memcmp(&contacts.main,model+1,sizeof contacts.main)&&
    !memcmp(contacts.parts,model+13,sizeof contacts.parts)&&
    !memcmp(contacts.loose,g->loose,sizeof contacts.loose)&&
    !memcmp(contacts.stock,stock,stockCount*sizeof *stock)&&
    sameCasters(contacts.perf.dealer.a,perf->dealer.a)&&sameCasters(contacts.perf.dealer.b,perf->dealer.b)&&
    sameCasters(contacts.perf.prop.a,perf->prop.a)&&sameCasters(contacts.perf.prop.b,perf->prop.b))return true;
 contacts.valid=true;contacts.alpha=alpha;contacts.count=stockCount;
 contacts.main=model[1];contacts.perf=*perf;
 memcpy(contacts.parts,model+13,sizeof contacts.parts);
 memcpy(contacts.loose,g->loose,sizeof contacts.loose);
 memcpy(contacts.stock,stock,stockCount*sizeof *stock);
 return false;
}
static void drawContact(const Game *g,const C3D_Mtx *model,const Performance *perf,unsigned alpha){
 if(reuseContacts(g,model,perf,alpha))return;
 casting=true;
 // This Citro3D build reads tex->param even for an unused nonzero unit.
 // Park unit 1 on a live 2D texture while contactMap is the render target.
 // The shadow pass uses vertex color only. scenePass restores contactMap
 // before drawing into surface, so neither pass samples its own target.
 C3D_TexBind(1,&surface);
 C3D_RenderTargetClear(contactTarget,C3D_CLEAR_COLOR,0xffffffff,0);
 C3D_FrameDrawOn(contactTarget);
 C3D_SetViewport(0,0,CONTACT_RES,CONTACT_RES);
 C3D_DepthTest(false,GPU_ALWAYS,GPU_WRITE_COLOR);
 C3D_AlphaTest(false,GPU_ALWAYS,0);
 C3D_AlphaBlend(GPU_BLEND_MIN,GPU_BLEND_MIN,GPU_ONE,GPU_ONE,GPU_ONE,GPU_ONE);
 for(int i=0;i<6;i++)C3D_TexEnvInit(C3D_GetTexEnv(i));
 C3D_TexEnvSrc(C3D_GetTexEnv(0),C3D_Both,GPU_PRIMARY_COLOR,GPU_PRIMARY_COLOR,GPU_PRIMARY_COLOR);
 C3D_FVUnifSet(GPU_VERTEX_SHADER,uShadow,0,0,.55f,1);
 // Slightly oblique downward light. Project only the first 1.35 world units.
 C3D_Mtx light;Mtx_Zeros(&light);
 light.r[0].x=DESK_SCALE;light.r[0].y=.16f*DESK_SCALE;light.r[0].w=.09136f*DESK_SCALE;
 light.r[1].z=DESK_SCALE;light.r[1].y=-.21f*DESK_SCALE;light.r[1].w=-.11991f*DESK_SCALE;
 light.r[2].y=1.f/1.35f;light.r[2].w=-.65f/1.35f;light.r[3].w=1.f;
 Pose pose=rail[CAM_FOCUS-bankSpec[activeBank].first];
 C3D_BufInfo *bi=C3D_GetBufInfo();BufInfo_Init(bi);BufInfo_Add(bi,vtx,16,3,0x210);
 C3D_FVUnifSet(GPU_VERTEX_SHADER,uUnpack,posScale,uvScale,0.f,1.f);
 for(u32 i=pose.first;i<pose.first+pose.count;i++){
  Batch b=batch[i];
  if(b.actor!=1||(b.flags&16))continue;
  if((b.flags&128)&&!alpha)continue;
  unsigned which=b.flags&128?15:b.flags&32?13:1;
  C3D_Mtx clip;Mtx_Multiply(&clip,&light,&model[which]);
  if(which==15)C3D_FVUnifSet(GPU_VERTEX_SHADER,uShadow,0,0,.55f*alpha/255.f,1);
  C3D_FVUnifMtx4x4(GPU_VERTEX_SHADER,uProj,&clip);
  unsigned count=b.flags&64?b.flags>>8:b.count;
  C3D_DrawElements(GPU_TRIANGLES,count,C3D_UNSIGNED_SHORT,idx+b.start);
  if(count<b.count){
   Mtx_Multiply(&clip,&light,&model[14]);
   C3D_FVUnifMtx4x4(GPU_VERTEX_SHADER,uProj,&clip);
   C3D_DrawElements(GPU_TRIANGLES,b.count-count,C3D_UNSIGNED_SHORT,idx+b.start+count);
  }
  if(which==15)C3D_FVUnifSet(GPU_VERTEX_SHADER,uShadow,0,0,.55f,1);
 }
 drawStock(&light);
 drawPerformance(perf,&light,1.f);
 drawLoose(g,&light);
 casting=false;
}
static void contactReceiver(bool on){
 C3D_TexEnv *e=C3D_GetTexEnv(3);
 C3D_TexEnvInit(e);
 if(on){
  C3D_TexEnvSrc(e,C3D_RGB,GPU_PREVIOUS,GPU_TEXTURE1,GPU_PREVIOUS);
  C3D_TexEnvFunc(e,C3D_RGB,GPU_MODULATE);
 }
}

