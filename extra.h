#pragma once
#include "extras.h"
#include "console_rig.h"
#include "prize_rig.h"
#include "build/native.h"
#include "build/revival_keys.h"
#include "form.h"
#include "signature.h"
#include "street.h"
#include "backdrop.h"
static void interp(C3D_Mtx*,const float (*)[12],unsigned,float);
#include "build/case_tracks.h"
// Authored keys run at 30 Hz. Time continues during dialogue and intake.
// Clamp to the last key until the separate closing clip starts.
static unsigned caseTime(const Game *g){
 unsigned t=age(g);
 if(g->screen==CASE_CLOSE)return t;
 if(g->screen==GRANT)return 120;
 return g->screen==CASE_OPEN&&t>caseOpenAt(g)?t-caseOpenAt(g):0;
}
static void casePart(C3D_Mtx *m,const Game *g,unsigned part){
 unsigned t=caseTime(g);
 if(g->screen==CASE_CLOSE)interp(m,caseSink[part],53,t/104.f);
 else interp(m,caseRise[part],61,t/120.f);
}
enum { BANK_FORM=5 };
typedef struct {u32 role,tex,n;} ExtraGroup;
typedef struct {
 Vertex *vbo;
 C3D_Tex tex[28];
 ExtraGroup draw[80];
 unsigned maps,count,streetPhase;
 bool cached;
 Counter counter;
 char user[7];
} SceneExtra;
static SceneExtra extras[BANK_FORM+1],*extra;
static void freeExtra(SceneExtra *out){
 if(out==extras+BANK_CAR)freeBackdrop();
 while(out->maps)C3D_TexDelete(&out->tex[--out->maps]);
 if(out->vbo)linearFree(out->vbo);
 out->vbo=NULL;out->count=0;
}
static bool readExtra(FILE *f,SceneExtra *out){
 u32 h[4];
 if(fread(h,4,4,f)!=4||memcmp(h,"EXT5",4)||h[1]>28||h[2]>80||!h[3]||h[3]>180000)return false;
 for(unsigned i=0;i<h[1];i++){
  u16 size[2];C3D_Tex *tex=out->tex+i;
  if(fread(size,2,2,f)!=2||size[0]>512||size[1]>512||!C3D_TexInit(tex,size[0],size[1],GPU_RGBA5551))return false;
  out->maps++;
  if(fread(tex->data,tex->size,1,f)!=1)return false;
  C3D_TexSetFilter(tex,GPU_NEAREST,GPU_NEAREST);
  C3D_TexSetWrap(tex,GPU_REPEAT,GPU_REPEAT);
  C3D_TexFlush(tex);
 }
 if(fread(out->draw,sizeof(ExtraGroup),h[2],f)!=h[2])return false;
 out->count=h[2];out->cached=false;
 for(unsigned j=0;j<out->count;j++)if(out->draw[j].role==8){
  unsigned id=out->draw[j].tex;
  if(id>=out->maps||out->tex[id].width!=256||out->tex[id].height!=64)return false;
  C3D_TexSetWrap(&out->tex[id],GPU_CLAMP_TO_EDGE,GPU_CLAMP_TO_EDGE);
  C3D_TexSetFilter(&out->tex[id],GPU_LINEAR,GPU_LINEAR);
 }
 unsigned total=0;
 for(unsigned j=0;j<out->count;j++){
  ExtraGroup b=out->draw[j];
  if(b.tex>=h[1]||!b.n||b.n%3||b.n>h[3]-total)return false;
  total+=b.n;
 }
 if(total!=h[3])return false;
 out->vbo=linearAlloc(total*sizeof(Vertex));
 if(!out->vbo||fread(out->vbo,sizeof(Vertex),total,f)!=total)return false;
 GSPGPU_FlushDataCache(out->vbo,total*sizeof(Vertex));
 return true;
}
static bool loadExtra(int bank){
 SceneExtra *out=extras+bank;
 FILE *f=fopen(bank==BANK_BATH?"romfs:/bath_fx.bin":bank==BANK_APPROACH?"romfs:/hall_fx.bin":
               bank==BANK_FORM?"romfs:/form.bin":bank==BANK_MENU?"romfs:/title.bin":bank==BANK_CAR?"romfs:/vehicle.bin":"romfs:/closeups.bin","rb");
 if(!f)return false;
 bool ok=readExtra(f,out);fclose(f);
 if(ok&&bank==BANK_CAR){
  unsigned vertices=0;
  for(unsigned i=0;i<out->count;i++){
   if(out->draw[i].role!=2)return false;
   vertices+=out->draw[i].n;
  }
  if(vertices!=STREET_VERTS||!initBackdrop())return false;
  out->streetPhase=STREET_PERIOD;
 }
 return ok;
}
static void propTransform(C3D_Mtx *m,const C3D_Mtx *source){
 C3D_Mtx axis;Mtx_Identity(&axis);
 axis.r[0].x=0;axis.r[0].z=1;axis.r[1].x=1;axis.r[1].y=0;
 axis.r[2].y=1;axis.r[2].z=0;
 Mtx_Multiply(m,source,&axis);
}
static void looseTransform(C3D_Mtx *m,const Loose *p,unsigned now){
 C3D_Mtx source;Mtx_Identity(&source);
 unsigned d=now-p->at;
 if(p->track==TOSS)interp(&source,keyToss,sizeof keyToss/sizeof *keyToss,d/60.f);
 else if(p->track==ASIDE)interp(&source,keyAside,sizeof keyAside/sizeof *keyAside,d/60.f);
 else interp(&source,keyAcross,sizeof keyAcross/sizeof *keyAcross,d/95.f);
 propTransform(m,&source);
}
static void drawLoose(const Game *g,const C3D_Mtx *vp){
 if(g->screen<CLEAR_DECK||g->screen>=PAYOUT)return;
 if(!g->loose[0].track&&!g->loose[1].track)return;
 C3D_BufInfo *bi=C3D_GetBufInfo();BufInfo_Init(bi);BufInfo_Add(bi,extra->vbo,sizeof(Vertex),3,0x210);
 C3D_FVUnifSet(GPU_VERTEX_SHADER,uUnpack,1.f/1024,1.f/2048,casting?0.f:1.f/255,1);
 for(int side=0;side<2;side++){
  const Loose *p=&g->loose[side];
  unsigned alpha=propAlpha(g,p);if(!alpha)continue;
  C3D_Mtx m,clip;looseTransform(&m,p,g->now);
  Mtx_Multiply(&clip,vp,&m);
  C3D_FVUnifMtx4x4(GPU_VERTEX_SHADER,uProj,&clip);
  if(!casting)opacity(alpha);
  else C3D_FVUnifSet(GPU_VERTEX_SHADER,uShadow,0,0,.55f*alpha/255.f,1);
  unsigned off=0;
  for(unsigned j=0;j<extra->count;j++){
   ExtraGroup b=extra->draw[j];
   if(b.role==(p->color==GP_LIVE?6u:7u)){
    if(!casting)C3D_TexBind(0,extra->tex+b.tex);
    C3D_DrawArrays(GPU_TRIANGLES,off,b.n);
   }
   off+=b.n;
  }
 }
 if(!casting)opacity(255);
}
static void drawExtra(const Game *g,const C3D_Mtx *vp,const C3D_Mtx *projection,const C3D_Mtx *poses,bool lower){
 if(!lower&&activeBank==BANK_CAR&&g->screen==ENDING)
  illuminateCar(extra->vbo,&extra->streetPhase,age(g));
 C3D_BufInfo *bi=C3D_GetBufInfo();
 BufInfo_Init(bi);BufInfo_Add(bi,extra->vbo,sizeof(Vertex),3,0x210);
 C3D_FVUnifSet(GPU_VERTEX_SHADER,uUnpack,1.f/1024,1.f/2048,1.f/255,1);
 C3D_DepthTest(true,GPU_GEQUAL,GPU_WRITE_ALL);
 C3D_AlphaTest(true,GPU_GREATER,0);
 C3D_AlphaBlend(GPU_BLEND_ADD,GPU_BLEND_ADD,GPU_ONE,GPU_ZERO,GPU_ONE,GPU_ZERO);
 drawLoose(g,vp);
 unsigned offset=0,t=age(g);
 for(unsigned j=0;j<extra->count;j++){
  ExtraGroup b=extra->draw[j];unsigned start=offset;offset+=b.n;
  if(g->screen==SIGN&&b.role>=SIGN_LED_FIRST&&b.role<SIGN_LED_FIRST+6){
   // The touch camera crops to the keypad. The writer stays on the upper LCD.
   if(lower||!signatureLamp(&g->waiver,b.role-SIGN_LED_FIRST))continue;
   b.role=32; // Original hinge transform.
  }
  C3D_Mtx m,clip;Mtx_Identity(&m);
  // MenuManager hides the title outside the front page and pauses both
  // waterfalls at the start of snap. Keep the two LCDs on the same pose.
  if(b.role==1&&!menuFront(g))continue;
  // The title is upper-only. The lower keyboard is isolated from paper and
  // world motion just like the DS counter-transform in the input view.
  bool prize=b.role==5||b.role==23||b.role==24||(b.role>=26&&b.role<=29);
  if(lower&&g->screen==PRIZE){
   if(!prize||b.role==23||b.role==24)continue;
  }else if(lower&&b.role!=3&&b.role!=4&&b.role!=9&&b.role!=0&&b.role!=30&&b.role!=32)continue;
  if(b.role==0){
   float phase=((u64)menuWaterfallTime(g)*65536%81510482)/81510482.f;
   for(int r=0;r<3;r++)m.r[r].w=period[r]*phase;
  }else if(b.role==40||b.role==41){
   int tick=defibPose(g);
   if(tick<0||lower)continue;
   const float *pose=revivalKeys[b.role-40][tick];
   for(int r=0;r<3;r++)for(int c=0;c<4;c++)m.r[r].c[3-c]=pose[r*4+c];
  }else if(b.role==39){
   if(!prizeEyes(g))continue;
  }else if(b.role==2){
   for(int r=0;r<3;r++)m.r[r].w=carOrigin[r];
  }else if(b.role==3||b.role==4){
   if(g->screen!=GRANT&&g->screen!=CASE_OPEN&&g->screen!=CASE_CLOSE)continue;
   unsigned phase=caseTime(g);
   // The parked cases are outside the cut-out, behind the cabinet sides.
   if(g->screen==CASE_CLOSE?phase>60:phase<42)continue;
   casePart(&m,g,b.role+1);
   C3D_Mtx other;Mtx_Identity(&other);
   casePart(&other,g,b.role-2);
   Mtx_Multiply(&clip,vp,&other);
   C3D_FVUnifMtx4x4(GPU_VERTEX_SHADER,uProj,&clip);
   C3D_TexBind(0,&extra->tex[b.tex]);
   C3D_DrawArrays(GPU_TRIANGLES,start,b.n);
  }else if(prize){
   if(g->screen!=PRIZE&&g->screen!=PRIZE_OPEN)continue;
   if(g->screen==PRIZE&&t<PRIZE_TRAVEL)continue;
   unsigned travel=g->screen==PRIZE?t-PRIZE_TRAVEL:PRIZE_READY-PRIZE_TRAVEL;
   unsigned left=g->latchMask&1?g->now-g->latchAt[0]:0;
   unsigned right=g->latchMask&2?g->now-g->latchAt[1]:0;
   float mat[12];prizePose(mat,b.role,travel,left,right,g->screen==PRIZE_OPEN?t:0);
   for(int r=0;r<3;r++)for(int c=0;c<4;c++)m.r[r].c[3-c]=mat[4*r+c];
  }else if(b.role==6||b.role==7){
   if(itemAction(g,GP_MAGNIFIER)&&g->action.actor==GP_PLAYER&&g->resolved&&
      g->event.shell!=GP_UNKNOWN_SHELL&&t>=takeDelay(g)){
    if((g->event.shell==GP_LIVE)!=(b.role==6))continue;
    C3D_Mtx source;Mtx_Identity(&source);
    if(!propMatrix(&source,PP_INSPECT,(t-takeDelay(g))/2))continue;
    propTransform(&m,&source);Mtx_Multiply(&clip,vp,&m);
    C3D_FVUnifMtx4x4(GPU_VERTEX_SHADER,uProj,&clip);
    C3D_TexBind(0,extra->tex+b.tex);C3D_DrawArrays(GPU_TRIANGLES,start,b.n);continue;
   }
   if(!trayOnScreen(g))continue;
   GpLoadConfig load=g->view.upcoming_load;
   int n=load.live+load.blank;
   for(int a=0;a<n&&a<8;a++){
    if(trayRed(g,a)!=(b.role==6))continue;
    Mtx_Identity(&m);
    for(int r=0;r<3;r++)m.r[r].w=previewPoints[a][r];
    // Positions are sampled in the OPEN pose. Undo its half-turn about
    // the hinge before applying the current plate transform.
    m.r[0].x=-1;m.r[1].y=-1;
    m.r[0].w=2*hinge[0]-m.r[0].w;m.r[1].w=2*hinge[1]-m.r[1].w;
    C3D_Mtx w;Mtx_Multiply(&w,poses+12,&m);Mtx_Multiply(&clip,vp,&w);
    C3D_FVUnifMtx4x4(GPU_VERTEX_SHADER,uProj,&clip);
    C3D_TexBind(0,extra->tex+b.tex);C3D_DrawArrays(GPU_TRIANGLES,start,b.n);
   }
   continue;
  }else if(b.role==9){
   unsigned amount=gridLight(g);
   if(!amount)continue;
   opacity(amount);C3D_DepthTest(true,GPU_GEQUAL,GPU_WRITE_COLOR);
  }else if(b.role>=10&&b.role<=22){
   if(!consoleActive(g))continue;
   unsigned time=g->screen==CONSOLE_SETUP?t:CONSOLE_END;
   if(b.role>=18&&time<consoleLineAt[b.role-18])continue;
   // The text is attached to the player's console, including on the drive back.
   unsigned index=b.role<18?b.role-10:4;
   interp(&m,consoleMotion[index],sizeof consoleMotion[0]/sizeof consoleMotion[0][0],consolePhase(time));
  }else if(b.role==25){
   if(g->screen!=PAYOUT||!g->mode)continue;
   unsigned elapsed=g->now-g->payout.start_tick;
   if(elapsed<309)continue;
   unsigned since=g->now-g->payout.confirm_tick;
   bool hiding=g->payout.confirmed&&since>=24;
   unsigned frame=hiding?since-24:elapsed-309;
   const float *key=offerMachine[hiding][frame<OFFER_TICKS?frame:OFFER_TICKS];
   // The lift shares a texture batch with the tilting face. Split only
   // this draw, keeping the original mesh bank and both keycaps intact.
   if(b.n==OFFER_METAL_VERTS){
    m.r[1].w=key[0];
    Mtx_Multiply(&clip,vp,&m);
    C3D_FVUnifMtx4x4(GPU_VERTEX_SHADER,uProj,&clip);
    C3D_TexBind(0,extra->tex+b.tex);
    C3D_DrawArrays(GPU_TRIANGLES,start,OFFER_BASE_VERTS);
    start+=OFFER_BASE_VERTS;b.n-=OFFER_BASE_VERTS;
   }
   m.r[1].y=m.r[2].z=key[1];
   m.r[1].z=-key[2];m.r[2].y=key[2];
   m.r[1].w=key[3];m.r[2].w=key[4];
  }else if(b.role>=30&&!lower){
   if(g->screen!=SIGN||g->waiver.phase<PLAY_WAIVER_PICKUP)continue;
   bool down=g->waiver.phase==PLAY_WAIVER_RETURN;
   unsigned phase=down?g->now-g->waiver.origin:g->now-g->waiver.pickup_origin;
   if(down&&phase>=104)continue;
   if(b.role==31&&!down&&phase<75)continue;
   #define PUT_FORM(which) interp(&m,which,sizeof which/sizeof *which,phase/(down?104.f:174.f))
   if(b.role==30){if(down)PUT_FORM(downBoard);else PUT_FORM(upBoard);}
   if(b.role==31){if(down)PUT_FORM(downPaper);else PUT_FORM(upPaper);}
   if(b.role==32){if(down)PUT_FORM(downHinge);else PUT_FORM(upHinge);}
   #undef PUT_FORM
  }
  if(b.role==8)C3D_AlphaTest(true,GPU_GREATER,46);
  Mtx_Multiply(&clip,b.role<2?projection:vp,&m);
  C3D_FVUnifMtx4x4(GPU_VERTEX_SHADER,uProj,&clip);
  C3D_TexBind(0,extra->tex+b.tex);
  C3D_DrawArrays(GPU_TRIANGLES,start,b.n);
  if(b.role==8)C3D_AlphaTest(true,GPU_GREATER,0);
  if(b.role==9){opacity(255);C3D_DepthTest(true,GPU_GEQUAL,GPU_WRITE_ALL);}
 }
 if(!lower&&activeBank==BANK_CAR&&g->screen==ENDING)drawBackdrop(vp,t);
}
