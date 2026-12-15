#pragma once

// The upper overlay occupies the final 400 rows of a 256x512 texture.
// Its unused prefix holds a strip of glyphs and the VBO immediately below.
// Both eyes read the same data, including on frames with an exit overlay.
enum { SIGN_ATLAS=256*16, SIGN_SLOTS=12 };
_Static_assert(SIGN_ATLAS*4+SIGN_SLOTS*6*sizeof(Vertex)<=256*(512-400)*4,
               "signature must not overlap the upper HUD");

static void signQuad(u32 *atlas,Vertex *out,unsigned slot,unsigned face,char letter){
 static const unsigned char order[6]={0,1,2,0,2,3};
 bool paper=face>=12;
 const unsigned *p=glyph(paper?6:0,letter);
 unsigned start=slot*16,left=start+8-p[0]/2;
 for(unsigned y=0;y<(paper?15u:12u);y++){
  unsigned mask=p[y+1],t=y+(paper?0:2);
  while(mask){
   unsigned x=left+__builtin_ctz(mask);
   mask&=mask-1;
   atlas[((t>>3)*32+(x>>3))*64+morton3(x)+2*morton3(t)]=0xffffffffu;
  }
 }
 for(unsigned i=0;i<6;i++){
  unsigned k=order[i];
  Vertex *v=out+i;
  memcpy(v->pos,signFaces[face][k],3*sizeof(short));
  v->pos[3]=1;
  v->uv[0]=2*(start+((k==1||k==2)?16:0));
  v->uv[1]=512-(k>=2?16:0);
  for(unsigned j=0;j<3;j++)v->color[j]=paper?0:signInk[j];
  v->color[3]=255;
 }
}

static void drawSignature(const Game *g,const C3D_Mtx *vp){
 const PlayWaiverFlow *w=&g->waiver;
 if(w->phase<PLAY_WAIVER_PICKUP||w->phase>PLAY_WAIVER_RETURN)return;
 bool returning=w->phase==PLAY_WAIVER_RETURN;
 unsigned phase=g->now-(returning?w->origin:w->pickup_origin);
 if(returning&&phase>=104)return;
 bool cursor=signatureMarker(w,g->now);
 unsigned board=w->length+cursor,printed=w->printed;
 if(!(board+printed)||board>6||printed>6)return;
 u32 *atlas=(u32*)upperHud.data;
 Vertex *vertices=(Vertex*)(atlas+SIGN_ATLAS);
 static unsigned char cached[8];
 unsigned char key[8]={0};
 memcpy(key,w->name,w->length);
 key[6]=cursor;key[7]=printed;
 if(memcmp(key,cached,sizeof key)){
  memset(atlas,0,SIGN_ATLAS*sizeof *atlas);
  for(unsigned j=0;j<board+printed;j++){
   bool marker=cursor&&j==w->length;
   unsigned i=j<board?j:j-board;
   char ch=marker?SIGN_MARKER_CHAR:(char)(w->name[i]-'a'+'A');
   unsigned face=i+(j>=board?12:marker?6:0);
   signQuad(atlas,vertices+6*j,j,face,ch);
  }
  memcpy(cached,key,sizeof key);
  GSPGPU_FlushDataCache(atlas,SIGN_ATLAS*sizeof *atlas+(board+printed)*6*sizeof(Vertex));
 }
 // Use the very same transforms, projection and depth buffer as the
 // plate and paper. Their motion diverges during the handoff to the table.
 C3D_BufInfo *buf=C3D_GetBufInfo();
 BufInfo_Init(buf);BufInfo_Add(buf,vertices,sizeof(Vertex),3,0x210);
 C3D_FVUnifSet(GPU_VERTEX_SHADER,uUnpack,1.f/2048,1.f/512,1.f/255,1);
 C3D_TexBind(0,&upperHud);
 C3D_DepthTest(true,GPU_GEQUAL,GPU_WRITE_COLOR);
 C3D_AlphaTest(true,GPU_GREATER,0);
 C3D_Mtx m,clip;
 Mtx_Identity(&m);
 if(board){
  if(returning)TRACK(&m,downBoard,phase/104.f);
  else TRACK(&m,upBoard,phase/174.f);
  Mtx_Multiply(&clip,vp,&m);
  C3D_FVUnifMtx4x4(GPU_VERTEX_SHADER,uProj,&clip);
  C3D_DrawArrays(GPU_TRIANGLES,0,6*board);
 }
 if(printed){
  if(returning)TRACK(&m,downPaper,phase/104.f);
  else TRACK(&m,upPaper,phase/174.f);
  Mtx_Multiply(&clip,vp,&m);
  C3D_FVUnifMtx4x4(GPU_VERTEX_SHADER,uProj,&clip);
  C3D_DrawArrays(GPU_TRIANGLES,6*board,6*printed);
 }
}
