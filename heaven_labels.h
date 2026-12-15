#pragma once
// Reuse the five RGBA5551 masks from heaven.py. The material keeps the
// title black and the buttons white, with the existing opacity track.
static void heavenLabel(const Game *g,unsigned role,C3D_Tex *tex,Vertex *quad){
 bool title=role==10,hover=role==12||role==14;
 int w=title?256:128,h=title?64:32;
 if(tex->width!=w||tex->height!=h||tex->size!=(unsigned)(w*h*2))return;
 const char *text=title?TR(g,DEAD):role<=12?TR(g,RETRY):TR(g,EXIT);
 int face=title?2:span(0,text)>80?5:0;
 // ButtonClass.gd adds brackets around the translation on focus. Narrow
 // their internal spacing first so the label itself stays the same size.
 char focus[96];
 int body=span(face,text);
 const char *pattern=body+span(face,"<    >")<=124?"<  %s  >":
                     body+span(face,"<  >")<=124?"< %s >":"<%s>";
 int bytes=snprintf(focus,sizeof focus,pattern,text);
 if(!body||bytes<0||bytes>=(int)sizeof focus||strchr(text,'\n'))return;
 int full=span(face,focus);
 if(hover)text=focus;
 int length=hover?full:body;
 // The button quads are magnified by 1.25 in drawHeaven. Keep their
 // outer edges inside the original 124-pixel wide hit area.
 int px=title?(body*2>360?360:body*2):length*124/(full>100?full:100);
 int half=title?px*64:px*64*4/5;
 u16 *dst=tex->data;
 memset(dst,0,tex->size);
 int at=0;
 while(*text){
  TextGlyph v=nextGlyph(face,&text);
  for(int row=0;row<v.h;row++){
   unsigned bits=v.rows[row];
   while(bits){
    int col=at+__builtin_ctz(bits);bits&=bits-1;
    int left=col*w/length,right=(col+1)*w/length;
    if(right==left)right++;
    for(int y=row*h/v.h;y<(row+1)*h/v.h;y++)for(int x=left;x<right;x++){
     unsigned i=((y>>3)*(w>>3)+(x>>3))*64+morton3(x)+2*morton3(y);
     dst[i]=1;
    }
   }
  }
  at+=v.w;
 }
 for(int i=0;i<6;i++)quad[i].pos[0]=quad[i].pos[0]<0?-half:half;
 C3D_TexFlush(tex);
 GSPGPU_FlushDataCache(quad,6*sizeof(Vertex));
}

static void heavenLabels(const Game *g,SceneExtra *scene){
 if(!scene->vbo||scene->cached||g->language==LANG_EN)return;
 Vertex *quad=scene->vbo;
 for(unsigned i=0;i<scene->count;i++){
  ExtraGroup b=scene->draw[i];
  if(b.role>=10&&b.role<=14&&b.n==6)heavenLabel(g,b.role,scene->tex+b.tex,quad);
  quad+=b.n;
 }
 scene->cached=true;
}
