#pragma once
#include "build/face_keys.h"
// Two poses, each sampled at both ends of the independent idle bob.
// This table is shared by both eyes and is indexed by the very same
// clip and half-frame as the transform. No per-pixel or per-eye lights.
_Static_assert(sizeof(faceMotion)/sizeof(faceMotion[0])==ART_FRAMES*2,"pose lookup");
_Static_assert(sizeof(damagedCorners)/sizeof(damagedCorners[0])==RECOVERY_COUNT,"head layout");
_Static_assert(sizeof(normalCorners)/sizeof(normalCorners[0])*3==sizeof(headLight[0]),"table layout");
_Static_assert(sizeof(normalGain)/sizeof(normalGain[0])==sizeof(damagedGain)/sizeof(damagedGain[0]),"shared poses");
static inline FaceBlend faceAt(Cue look){
 if(!look.take.n)return faceMotion[0];
 unsigned t=look.t<2*look.take.n?look.t:2*look.take.n-1;
 return faceMotion[2*look.take.first+t];
}
typedef struct {
 const unsigned char *a,*b,*c,*d;
 unsigned x,y,z,w;
} FaceResponse;
static inline FaceResponse faceResponse(FaceBlend blend,unsigned bob,bool alternate){
 unsigned a=blend.a*2u,b=blend.b*2u,w=blend.weight;
 const unsigned char *l=alternate?damagedGain[a]:normalGain[a];
 const unsigned char *r=alternate?damagedGain[b]:normalGain[b];
 const unsigned char *l2=alternate?damagedGain[a+1]:normalGain[a+1];
 const unsigned char *r2=alternate?damagedGain[b+1]:normalGain[b+1];
 return (FaceResponse){l,l2,r,r2,
   (128-w)*(128-bob),(128-w)*bob,w*(128-bob),w*bob};
}
static inline unsigned faceFactor(const FaceResponse *r,unsigned i){
 return (r->a[i]*r->x+r->b[i]*r->y+r->c[i]*r->z+r->d[i]*r->w+8192)>>14;
}
static inline unsigned char faceChannel(unsigned base,unsigned factor){
 unsigned light=(base*factor+64)>>7;
 return light>255?255:light;
}
static inline void poseColors(Vertex *vertices,unsigned count,const unsigned short *corners,
 const unsigned char *a,const unsigned char *b,unsigned t,const FaceResponse *response){
 for(unsigned j=0;j<count;j++){
  unsigned f=faceFactor(response,corners[j]);
  for(unsigned c=0;c<3;c++){
   unsigned k=j*3+c,base=a[k];
   if(t)base=(base*(HEAD_LIGHT_STEP-t)+b[k]*t+HEAD_LIGHT_STEP/2)/HEAD_LIGHT_STEP;
   vertices[j].color[c]=faceChannel(base,f);
  }
 }
}
