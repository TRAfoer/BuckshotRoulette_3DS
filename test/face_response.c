#include <assert.h>
#include "game.h"
#include "build/arrival_light.h"
#include "build/recovery_light.h"
typedef struct {int16_t pos[4],uv[2];uint8_t color[4];} Vertex;
#include "face_light.h"
#define COUNT(a) (sizeof(a)/sizeof((a)[0]))
static void validate(bool hurt){
 unsigned n=hurt?RECOVERY_COUNT:COUNT(normalCorners);
 const unsigned short *corner=hurt?damagedCorners:normalCorners;
 const unsigned char *rgb=hurt?recoveryLight[20]:headLight[20];
 static Vertex out[RECOVERY_COUNT];
 unsigned probes=hurt?sizeof(damagedGain[0]):sizeof(normalGain[0]);
 unsigned changes=0,darker=0;
 memset(out,0x65,sizeof out);
 for(unsigned j=0;j<n;j++)assert(corner[j]<probes);
 for(unsigned t=0;t<actor_reach.n*2+4;t++){
  FaceBlend blend=faceAt(poseOf(actor_reach,t));
  FaceResponse key=faceResponse(blend,t%129,hurt);
  poseColors(out,n,corner,rgb,rgb,0,&key);
  for(unsigned j=0;j<n;j++){
   for(unsigned i=0;i<12;i++)assert(((uint8_t*)&out[j])[i]==0x65);
   assert(out[j].color[3]==0x65);
   for(unsigned c=0;c<3;c++){
    unsigned a=out[j].color[c],b=rgb[j*3+c];
    if(!hurt&&j>=692&&j<1288){assert(!a);continue;}
    if(!t)assert(a==b);
    changes+=a>b;darker+=a<b;
   }
  }
 }
 assert(changes>5000&&darker>5000);
 FaceResponse low=faceResponse(faceAt(poseOf(actor_idle,0)),128,hurt);
 FaceResponse tilt=faceResponse(faceAt(poseOf(actor_lookRight,24)),0,hurt);
 unsigned diff=0;
 for(unsigned j=0;j<n;j++)diff+=faceFactor(&low,corner[j])!=faceFactor(&tilt,corner[j]);
 assert(diff>n/5);
 printf("%u vertices, %u lighter, %u darker, %u different\n",n,changes,darker,diff);
}
int main(void){
 (void)update;(void)setup;
 for(unsigned i=0;i<COUNT(faceMotion);i++){
  FaceBlend f=faceMotion[i];
  assert(2u*f.a+1<COUNT(normalGain)&&2u*f.b+1<COUNT(normalGain)&&f.weight<=128);
 }
 validate(false);validate(true);
}
