#pragma once
#include "build/heaven.h"
#include "stereo.h"
#include "heaven_dust.h"
// Independent stream. The menu bank stays loaded while the authored
// gate, sky, flock and end card play. No scene reads occur during a frame.
static SceneExtra heavenScene;
static unsigned heavenBirdStart;
static void heavenLabels(const Game *g,SceneExtra *scene);

static void freeHeaven(void){
 freeHeavenDust();
 freeExtra(&heavenScene);
}
static bool initHeaven(void){
 if(heavenScene.vbo)return true;
 FILE *f=fopen("romfs:/heaven.bin","rb");
 if(!f)return false;
 bool ok=readExtra(f,&heavenScene);
 fclose(f);
 unsigned count=0;
 bool found=false;
 for(unsigned i=0;ok&&i<heavenScene.count;i++){
  ExtraGroup b=heavenScene.draw[i];
  if(b.role==7){
   heavenBirdStart=count;
   found=b.n==sizeof heavenBirdIndex/sizeof *heavenBirdIndex;
  }
  if(b.role>=10||b.role==6){
   C3D_Tex *tex=heavenScene.tex+b.tex;
   C3D_TexSetWrap(tex,GPU_CLAMP_TO_EDGE,GPU_CLAMP_TO_EDGE);
   C3D_TexSetFilter(tex,GPU_LINEAR,GPU_LINEAR);
  }
  count+=b.n;
 }
 if(!ok||!found||!initHeavenDust()){freeHeaven();return false;}
 return true;
}

// The source files contain 12 Hz native samples, including an exact last
// sample if the authored duration was not a multiple of five game ticks.
static float heavenSample(unsigned t,unsigned duration){
 if(t>=duration)return (duration+4)/5;
 unsigned i=t/5,step=duration-5*i;
 return i+(t-5*i)/(float)(step<5?step:5);
}
static void heavenMatrix(C3D_Mtx *m,const float keys[][12],unsigned t,unsigned end){
 Mtx_Identity(m);
 float pos=heavenSample(t,end);
 unsigned a=(unsigned)pos,b=t>=end?a:a+1;
 for(unsigned r=0;r<3;r++)for(unsigned k=0;k<4;k++){
  unsigned n=r*4+k;
  m->r[r].c[3-k]=keys[a][n]+(keys[b][n]-keys[a][n])*(pos-a);
 }
}
static float heavenValue(const float *a,unsigned stride,unsigned t,unsigned duration){
 float pos=heavenSample(t,duration);
 unsigned k=(unsigned)pos;
 return t>=duration?a[k*stride]:a[k*stride]+(pos-k)*(a[(k+1)*stride]-a[k*stride]);
}
static void heavenWings(unsigned t){
 unsigned tick=t%236;
 float pos=heavenSample(tick,236);
 unsigned a=(unsigned)pos;
 Vertex *v=heavenScene.vbo+heavenBirdStart;
 unsigned n=sizeof heavenBirdIndex/sizeof *heavenBirdIndex;
 for(unsigned i=0;i<n;i++){
  unsigned k=heavenBirdIndex[i];
  for(unsigned j=0;j<3;j++){
   int from=heavenBirdPos[a][k][j],to=heavenBirdPos[a+1][k][j];
   v[i].pos[j]=(s16)(from+(pos-a)*(to-from));
  }
 }
 GSPGPU_FlushDataCache(v,n*sizeof(Vertex));
}

static void heavenBackground(unsigned level){
 C3D_Mtx m;Mtx_Identity(&m);
 C3D_FVUnifMtx4x4(GPU_VERTEX_SHADER,uProj,&m);
 C3D_FVUnifSet(GPU_VERTEX_SHADER,uUnpack,1,1,1.f/255,0);
 C3D_FVUnifSet(GPU_VERTEX_SHADER,uShadow,0,0,0,0);
 C3D_BufInfo *bi=C3D_GetBufInfo();BufInfo_Init(bi);
 BufInfo_Add(bi,quad,sizeof(Vertex),3,0x210);
 C3D_AlphaTest(false,GPU_ALWAYS,0);
 C3D_DepthTest(false,GPU_ALWAYS,GPU_WRITE_COLOR);
 C3D_AlphaBlend(GPU_BLEND_ADD,GPU_BLEND_ADD,GPU_ONE,GPU_ZERO,GPU_ONE,GPU_ZERO);
 for(int i=0;i<6;i++)C3D_TexEnvInit(C3D_GetTexEnv(i));
 C3D_TexEnv *e=C3D_GetTexEnv(0);
 C3D_TexEnvSrc(e,C3D_Both,GPU_CONSTANT,GPU_CONSTANT,GPU_CONSTANT);
 C3D_TexEnvFunc(e,C3D_Both,GPU_REPLACE);
 C3D_TexEnvColor(e,0xff000000u|0x010101u*level);
 C3D_DrawArrays(GPU_TRIANGLE_STRIP,0,4);
}
static void heavenLayer(bool label,bool lower,unsigned alpha,float gain){
 C3D_TexEnv *e=C3D_GetTexEnv(0);
 C3D_TexEnvSrc(e,C3D_Both,GPU_TEXTURE0,GPU_PRIMARY_COLOR,GPU_CONSTANT);
 C3D_TexEnvFunc(e,C3D_Both,GPU_MODULATE);
 if(lower&&label){
  // The original glyph mask supplies coverage. Use its white vertex
  // colour on the black touch LCD and leave the title ink unchanged.
  C3D_TexEnvSrc(e,C3D_RGB,GPU_PRIMARY_COLOR,GPU_PRIMARY_COLOR,GPU_CONSTANT);
  C3D_TexEnvFunc(e,C3D_RGB,GPU_REPLACE);
 }
 e=C3D_GetTexEnv(1);
 C3D_TexEnvSrc(e,C3D_Both,GPU_PREVIOUS,GPU_CONSTANT,GPU_CONSTANT);
 C3D_TexEnvFunc(e,C3D_Both,GPU_MODULATE);
 C3D_TexEnvScale(e,C3D_RGB,label?GPU_TEVSCALE_1:GPU_TEVSCALE_4);
 unsigned mult=label?255:(unsigned)limitf(gain*255.f/8+.5f,0,255);
 C3D_TexEnvColor(e,alpha<<24|mult*0x010101u);
 e=C3D_GetTexEnv(2);
 C3D_TexEnvScale(e,C3D_RGB,label?GPU_TEVSCALE_1:GPU_TEVSCALE_2);
 C3D_DepthTest(!label,GPU_GEQUAL,label?GPU_WRITE_COLOR:GPU_WRITE_ALL);
 C3D_AlphaBlend(GPU_BLEND_ADD,GPU_BLEND_ADD,label?GPU_SRC_ALPHA:GPU_ONE,
                label?GPU_ONE_MINUS_SRC_ALPHA:GPU_ZERO,GPU_ONE,GPU_ZERO);
}

static void drawHeaven(const Game *g,bool lower){
 unsigned t=age(g),phase=g->heavenPhase;
 // readExtra resets cached on every load. Prepare both LCDs once, before
 // either eye can reference the end card, including after a menu change.
 heavenLabels(g,&heavenScene);
 if(!heavenScene.vbo||(!phase&&t<60)||(lower&&!heavenReady(g))){
  heavenBackground(0);return;
 }
 if(phase>=2){
  float fade=heavenValue(heavenFade,1,t,186);
  heavenBackground((unsigned)(255*(1-fade)+.5f));return;
 }
 heavenBackground(lower?0:255);
 C3D_Mtx view,projection,vp,ortho;
 unsigned time=phase?t:0;
 if(phase)heavenMatrix(&view,heavenFly,time,HEAVEN_FLY_TICKS);
 else if(lower){
  // The touch LCD isolates the same original door, centred on node 72.
  const float *p=heavenPan[0];
  float eye[3];
  for(unsigned k=0;k<3;k++)eye[k]=-p[k]*p[3]-p[4+k]*p[7]-p[8+k]*p[11];
  Mtx_LookAt(&view,FVec3_New(eye[0],eye[1],eye[2]),
             FVec3_New(heavenCenter[0],heavenCenter[1],heavenCenter[2]),
             FVec3_New(0,1,0),false);
 }else if(t<60+HEAVEN_PAN_TICKS)heavenMatrix(&view,heavenPan,t-60,HEAVEN_PAN_TICKS);
 else heavenMatrix(&view,heavenIdle,(t-60-HEAVEN_PAN_TICKS)%HEAVEN_IDLE_TICKS,HEAVEN_IDLE_TICKS);
 Mtx_PerspTilt(&projection,(lower?32.f:65.5f)*((float)M_PI/180.f),
               (lower?320.f:400.f)/240.f,.05f,4000.f,false);
 // A focus distance of 6.25 keeps the near gate within five pixels.
 // The last spire passes only .66 units away. Reduce separation during
 // the authored rise in brightness until both eyes reach the end card.
 // Labels use their own orthographic projection throughout.
 if(!lower&&eyeSign){
  float k=limitf(((float)time-708)/(HEAVEN_CHOICE-708),0,1);
  float shift=eyeShift*(1-k*k*(3-2*k));
  projection.r[1].w+=6.25f*shift;
  projection.r[1].z+=shift;
 }
 Mtx_Multiply(&vp,&projection,&view);
 float width=lower?160:200;
 Mtx_OrthoTilt(&ortho,-width,width,-120,120,-1,1,false);
 float exposure=heavenValue(&heavenGrade[0][0],3,time,HEAVEN_FLY_TICKS);
 float title=heavenValue(&heavenGrade[0][1],3,time,HEAVEN_FLY_TICKS);
 bool birds=!phase&&t<330;
 if(birds&&eyeSign<=0)heavenWings(t);
 C3D_BufInfo *bi=C3D_GetBufInfo();BufInfo_Init(bi);
 BufInfo_Add(bi,heavenScene.vbo,sizeof(Vertex),3,0x210);
 unsigned start=0;
 for(unsigned i=0;i<heavenScene.count;i++){
  ExtraGroup b=heavenScene.draw[i];
  unsigned base=start;start+=b.n;
  unsigned role=b.role;
  bool label=role>=10;
  bool gate=role==2||role==3;
  // The gate itself is scenery above. The source focus square and the
  // two actionable labels belong exclusively to the touch LCD.
  if(lower){
   if(phase?role<11:(!gate&&role!=6))continue;
  }else if(role==6||role>10||(role==10&&title<=0))continue;
  if(role==7&&!birds)continue;
  if(role>=11&&((role-11)%2)!=(unsigned)(g->focus==(int)((role-11)/2)))continue;
  C3D_TexBind(0,heavenScene.tex+b.tex);
  float factor=label?8.f:role==1?16.f:role==4?8.f:role==0||role==6?2.f:1.f;
  C3D_FVUnifSet(GPU_VERTEX_SHADER,uUnpack,factor/1024.f,1.f/2048.f,1.f/255.f,0);
  unsigned alpha=role==10?(unsigned)(title*255+.5f):255;
  C3D_AlphaTest(role==6,GPU_GREATER,127);
  if(role==6){
   // Project the same cut-out twice. In tilted clip space the negative
   // X and Y axes run down and right respectively. Translate by w so
   // the offset is exactly two LCD pixels at either edge of the frame.
   C3D_Mtx shadow=vp;
   for(int j=0;j<4;j++){
    shadow.r[0].c[j]-=vp.r[3].c[j]*(2.f/120);
    shadow.r[1].c[j]-=vp.r[3].c[j]*(2.f/160);
   }
   heavenLayer(false,true,255,0);
   C3D_FVUnifMtx4x4(GPU_VERTEX_SHADER,uProj,&shadow);
   C3D_DrawArrays(GPU_TRIANGLES,base,b.n);
  }
  // Retain the original baked highlights and rust texture. The isolated
  // leaves need more light to separate from black at seven display levels.
  heavenLayer(label,lower,alpha,lower&&gate?7.25f:exposure);
  if(role==6)C3D_DepthTest(true,GPU_ALWAYS,GPU_WRITE_ALL);
  if(role==7){
   for(unsigned j=0;j<9;j++){
    C3D_Mtx m,world;Mtx_Identity(&m);
    for(unsigned k=0;k<3;k++)m.r[k].w=heavenBirdOffset[j][k]+heavenValue(&heavenFlock[0][k],3,t,335);
    Mtx_Multiply(&world,&vp,&m);
    C3D_FVUnifMtx4x4(GPU_VERTEX_SHADER,uProj,&world);
    C3D_DrawArrays(GPU_TRIANGLES,base,b.n);
   }
   continue;
  }
  C3D_Mtx world;
  const C3D_Mtx *clip=label?&ortho:&vp;
  if(lower&&label){
   // The original title stays on the upper LCD. The lower LCD keeps
   // the two actionable labels at their source centres, fully legible
   // from the first input tick. Use the glyph bounds in this batch.
   const Vertex *glyph=heavenScene.vbo+base;
   float center=(glyph[0].pos[1]+glyph[2].pos[1])*(4.f/1024.f);
   C3D_Mtx scale;Mtx_Identity(&scale);
   scale.r[0].x=scale.r[1].y=1.25f;
   scale.r[1].w=-.25f*center;
   Mtx_Multiply(&world,&ortho,&scale);
   clip=&world;
  }
  if(gate){
   C3D_Mtx m;
   heavenMatrix(&m,heavenDoor[role-2],time,140);
   Mtx_Multiply(&world,&vp,&m);
   clip=&world;
  }
  C3D_FVUnifMtx4x4(GPU_VERTEX_SHADER,uProj,clip);
  C3D_DrawArrays(GPU_TRIANGLES,base,b.n);
 }
 if(!lower)drawHeavenDust(g,&view,&projection);
}
