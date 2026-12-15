#pragma once
#include "build/kickoff.h"

// Each track stores just its changing interval. Clamp independently before
// and after it so the door keeps its final angle as the camera passes through.
static inline void kickMatrix(C3D_Mtx *m,const KickSequence *seq,unsigned tick){
 unsigned i=tick>seq->first?tick-seq->first:0;
 const float *key=seq->rows[i<seq->count?i:seq->count-1];
 Mtx_Identity(m);
 for(unsigned r=0;r<3;r++)for(unsigned c=0;c<4;c++)m->r[r].c[3-c]=key[4*r+c];
}

static void poseKick(C3D_Mtx *mDoor,C3D_Mtx *mLeg,bool bathroom,unsigned tick){
 const KickClip *clip=bathroom?&kickBath:&kickBack;
 kickMatrix(mDoor,&clip->door,tick);
 kickMatrix(mLeg,&clip->leg,tick);
}

static bool legVisible(bool bathroom,unsigned tick){
 return tick>=(bathroom?kickBath.visible:kickBack.visible);
}
