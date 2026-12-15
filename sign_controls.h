#pragma once

// The lower target is already black. Submit only the selectable sheet or
// the keypad in its calibrated touch pose. Both upper eyes keep scenePass.
static void drawSignControls(const Game *g){
 bool edit=g->waiver.phase==PLAY_WAIVER_EDIT;
 if(!edit&&g->waiver.phase!=PLAY_WAIVER_READY)return;
 C3D_Mtx projection,view,vp;
 Mtx_Identity(&view);
 Lens lens=sockets[S_HOME];
 Mtx_PerspTilt(&projection,(edit?KEY_FOV:lens.fov)*((float)M_PI/180.f),320.f/240.f,nearClip,farClip,false);
 if(edit){
  for(int i=0;i<3;i++)for(int j=0;j<4;j++)
   view.r[i].c[3-j]=keyCamera[i*4+j];
 }else{
  // Fit the original paper into the existing 138 x 142 selection brackets.
  // The tilted LCD swaps the projection axes.
  const float v[3]=CROP_FORM;
  C3D_Mtx shift,cropped;Mtx_Identity(&shift);
  // The paper corners must clear the two focus strokes on both sides.
  const float scale=.73f;
  shift.r[0].x=shift.r[1].y=scale*v[0];
  shift.r[0].w=scale*v[2]+.054f;
  shift.r[1].w=scale*v[1]+.038f;
  Mtx_Multiply(&cropped,&shift,&projection);
  projection=cropped;
  Basis basis=axes(lens.cam);
  V3 dir[3]={basis.right,basis.up,{-basis.f.x,-basis.f.y,-basis.f.z}};
  for(int i=0;i<3;i++){
   view.r[i].x=dir[i].x;view.r[i].y=dir[i].y;view.r[i].z=dir[i].z;
   view.r[i].w=-dot(dir[i],lens.cam.eye);
  }
 }
 Mtx_Multiply(&vp,&projection,&view);
 C3D_FVUnifSet(GPU_VERTEX_SHADER,uShadow,.5f,.5f,0,0);
 for(int i=0;i<6;i++)C3D_TexEnvInit(C3D_GetTexEnv(i));
 C3D_TexEnv *env=C3D_GetTexEnv(0);
 C3D_TexEnvSrc(env,C3D_Both,GPU_TEXTURE0,GPU_PRIMARY_COLOR,GPU_PRIMARY_COLOR);
 C3D_TexEnvFunc(env,C3D_Both,GPU_MODULATE);
 env=C3D_GetTexEnv(1);
 C3D_TexEnvSrc(env,C3D_Both,GPU_PREVIOUS,GPU_CONSTANT,GPU_PREVIOUS);
 C3D_TexEnvFunc(env,C3D_Both,GPU_MODULATE);
 C3D_TexEnvScale(env,C3D_RGB,GPU_TEVSCALE_2);
 C3D_TexEnvColor(env,0xffffffff);
 C3D_DepthTest(true,GPU_GEQUAL,GPU_WRITE_ALL);
 C3D_AlphaTest(true,GPU_GREATER,0);
 C3D_AlphaBlend(GPU_BLEND_ADD,GPU_BLEND_ADD,GPU_ONE,GPU_ZERO,GPU_ONE,GPU_ZERO);
 C3D_BufInfo *bi=C3D_GetBufInfo();BufInfo_Init(bi);
 if(edit){
  // form.bin: board casing, recessed display, 28 keys. Never submit the
  // paper, hinge, printer lamps or side controls to this LCD.
  BufInfo_Add(bi,extra->vbo,sizeof(Vertex),3,0x210);
  C3D_FVUnifSet(GPU_VERTEX_SHADER,uUnpack,1.f/1024,1.f/2048,1.f/255,1);
  C3D_FVUnifMtx4x4(GPU_VERTEX_SHADER,uProj,&vp);
  C3D_SetScissor(GPU_SCISSOR_NORMAL,40,320-211,240,320-121);
  unsigned offset=0;
  for(unsigned j=0;j<extra->count;j++){
   ExtraGroup b=extra->draw[j];unsigned start=offset;offset+=b.n;
   if(b.role!=30||(b.tex!=0&&b.tex!=1&&b.tex!=3))continue;
   C3D_TexBind(0,extra->tex+b.tex);
   C3D_DrawArrays(GPU_TRIANGLES,start,b.n);
  }
  C3D_SetScissor(GPU_SCISSOR_DISABLE,0,0,240,320);
 }else{
  C3D_Mtx clip;
  Mtx_Multiply(&clip,&vp,&framePose.model[2]);
  BufInfo_Add(bi,vtx,sizeof(Vertex),3,0x210);
  C3D_FVUnifSet(GPU_VERTEX_SHADER,uUnpack,posScale,uvScale,1.f/255.f,DESK_SCALE*.5f);
  C3D_FVUnifMtx4x4(GPU_VERTEX_SHADER,uProj,&clip);
  Pose pose=rail[CAM_TABLE-bankSpec[activeBank].first];
  for(u32 i=pose.first;i<pose.first+pose.count;i++){
   Batch b=batch[i];
   if(b.actor!=2||(b.flags&(8|16)))continue;
   C3D_Tex *im=images+b.tex;
   GPU_TEXTURE_WRAP_PARAM wrap=(b.flags&2)?GPU_CLAMP_TO_EDGE:GPU_REPEAT;
   C3D_TexSetWrap(im,wrap,wrap);
   C3D_TexSetFilter(im,GPU_NEAREST,GPU_NEAREST);
   C3D_TexBind(0,im);
   C3D_DrawElements(GPU_TRIANGLES,b.count,C3D_UNSIGNED_SHORT,idx+b.start);
  }
 }
}
