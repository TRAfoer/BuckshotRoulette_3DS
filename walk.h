#pragma once
#include <stdint.h>
#include <math.h>
#include <stdbool.h>
#include <string.h>
#define COUNT_LIMIT 650
#define SLOTS 5
#define GROUPS 3
typedef struct {float x,y,z;} V3;
typedef struct {V3 eye;float yaw,pitch,roll;} Camera;
typedef struct {V3 right,up,f;} Basis;
typedef struct {uint32_t tex,flags,room,door,first,count,base;V3 lo,hi;} Draw;
typedef struct {uint32_t magic,nv,ni,nd,nt;float posScale,uvScale,fov,nearZ,farZ;Camera spawn[SLOTS];} Map;
typedef struct {float x,z,half;} Gate;
static const Gate gates[2]={{-137.04f,-2.50f,6.95f},{-36.47f,0.f,6.90f}};
static inline float limitf(float x,float a,float b){return x<a?a:x>b?b:x;}
static inline int zone(float x){return (x>=gates[0].x)+(x>=gates[1].x);}
static inline Basis axes(Camera eye){
    float c=cosf(eye.yaw),s=sinf(eye.yaw),t=cosf(eye.pitch),p=sinf(eye.pitch);
    float a=cosf(eye.roll),b=sinf(eye.roll);
    Basis m={{-a*s-b*c*p, b*t, a*c-b*s*p},{b*s-a*c*p,a*t,-b*c-a*s*p},{c*t,p,s*t}};
    return m;
}
static inline float dot(V3 a,V3 b){return a.x*b.x+a.y*b.y+a.z*b.z;}
static inline V3 sub(V3 a,V3 b){V3 r={a.x-b.x,a.y-b.y,a.z-b.z};return r;}
static inline V3 plus(V3 a,V3 b,float k){V3 r={a.x+k*b.x,a.y+k*b.y,a.z+k*b.z};return r;}
static inline bool outside(V3 n,V3 center,V3 rad,float d){
    float r=fabsf(n.x)*rad.x+fabsf(n.y)*rad.y+fabsf(n.z)*rad.z;
    return dot(center,n)+r < d-.02f;
}
static inline bool frustum(const Draw *d,Camera c,Basis b,float ty){
    V3 r=sub(d->hi,d->lo);r.x*=.5f;r.y*=.5f;r.z*=.5f;
    V3 p=plus(sub(d->lo,c.eye),r,1.f);
    float tx=ty*(400.f/240.f);
    return !outside(b.f,p,r,.05f) && !outside(plus(b.right,b.f,tx),p,r,0) &&
        !outside(plus((V3){b.f.x*tx,b.f.y*tx,b.f.z*tx},b.right,-1),p,r,0) &&
        !outside(plus(b.up,b.f,ty),p,r,0) &&
        !outside(plus((V3){b.f.x*ty,b.f.y*ty,b.f.z*ty},b.up,-1),p,r,0);
}
// A target AABB must overlap the four planes through each intervening doorway.
// The gate distance is positive in the direction of travel across that portal.
static inline bool projectAxis(float lo,float hi,float origin,float left,float right,float nearD,float farD,float dist){
    float a=(left-origin)/dist,b=(right-origin)/dist;
    return hi-origin>=fminf(nearD*a,farD*a)-.15f && lo-origin<=fmaxf(nearD*b,farD*b)+.15f;
}
static inline bool portal(const Draw *d,Camera c,int doors){
    if(d->flags&32)return false;
    if(d->flags&16 || ((d->flags&64) && c.eye.x<gates[0].x))return true;
    int here=zone(c.eye.x),there=(int)d->room;
    for(int k=0;k<2;k++) {
        if((here<=k)==(there<=k))continue;
        Gate g=gates[k];
        float dir=here<=k?1.f:-1.f;
        float dist=(g.x-c.eye.x)*dir;
        if(dist<1.85f)continue;
        float t0=dir>0 ? d->lo.x-c.eye.x : c.eye.x-d->hi.x;
        float t1=dir>0 ? d->hi.x-c.eye.x : c.eye.x-d->lo.x;
        if(t0<dist+1.65f)continue;
        if(!(doors&(1<<k)))return false;
        if(!projectAxis(d->lo.y,d->hi.y,c.eye.y,-9.2f,14.5f,t0,t1,dist) ||
           !projectAxis(d->lo.z,d->hi.z,c.eye.z,g.z-g.half,g.z+g.half,t0,t1,dist))return false;
    }
    return true;
}
static inline int visible(const Map *m,const Draw *ds,Camera eye,int doors,int usePortal,uint32_t *list){
    Basis b=axes(eye);float ty=tanf(m->fov*.00872664626f);
    int n=0,alpha=-1;
    bool gateSeen[2];
    for(int k=0;k<2;k++){
        Gate g=gates[k];Draw frame={0};
        frame.lo=(V3){g.x-2,-9.2f,g.z-g.half};frame.hi=(V3){g.x+2,14.5f,g.z+g.half};
        gateSeen[k]=frustum(&frame,eye,b,ty);
    }
    float depth[COUNT_LIMIT];
    for(unsigned i=0;i<m->nd;i++){
        const Draw *d=ds+i;
        if(d->door && (((doors>>(d->door/2-1))&1)!=(int)(d->door&1)))continue;
        if(!frustum(d,eye,b,ty))continue;
        if(usePortal && !portal(d,eye,doors))continue;
        if(usePortal && !(d->flags&16) && !((d->flags&64) && eye.eye.x<gates[0].x)){
            if(eye.eye.x>gates[1].x+2 && d->room<2 && !gateSeen[1])continue;
            if(eye.eye.x<gates[0].x-2 && d->room>0 && !gateSeen[0])continue;
        }
        int p=n++;
        if(d->flags&1){
            if(alpha<0)alpha=p;
            float z=dot(plus(d->lo,d->hi,1),b.f);
            while(p>alpha && z>depth[p-1]){depth[p]=depth[p-1];list[p]=list[p-1];p--;}
            depth[p]=z;
        }
        list[p]=i;
    }
    return n;
}
static inline void walk(Camera *c,int doors,float forward,float strafe,float yaw,float pitch,float dt){
    dt=limitf(dt,0.f,.075f);
    c->yaw+=yaw*dt*1.8f;
    c->pitch=limitf(c->pitch+pitch*dt*1.2f,-1.32f,1.32f);
    float co=cosf(c->yaw),si=sinf(c->yaw);
    V3 p=c->eye;
    p.x=limitf(p.x+(co*forward-si*strafe)*dt*19.f,-186.f,-13.25f);
    p.z=limitf(p.z+(si*forward+co*strafe)*dt*19.f,-12.f,10.f);
    for(int i=0;i<2;i++) {
        Gate g=gates[i];
        float side=(c->eye.x>=g.x)?1.f:-1.f;
        if(fabsf(p.x-g.x)<2.f || side*(p.x-g.x)<0){
            if(!(doors&(1<<i)) || fabsf(p.z-g.z)>4.85f){
                if(fabsf(c->eye.x-g.x)<2.f && (doors&(1<<i)))p.z=limitf(p.z,g.z-4.85f,g.z+4.85f);
                else p.x=g.x+side*2.f;
            }
        }
    }
    c->eye=p;
}
static inline int toggleDoor(Camera c,int doors){
    float d0=fabsf(c.eye.x-gates[0].x),d1=fabsf(c.eye.x-gates[1].x);
    int k=d0<d1?0:1;
    if(fminf(d0,d1)<2.f || fminf(d0,d1)>38.f)return doors;
    return doors^(1<<k);
}
// TEC stage 1 multiplies the previous RGB by a constant with 2x scale.
// Stage 2 adds a short, decaying highlight. Alpha passes through unchanged.
static inline void tint(float time,int scheme,int flicker,float flash,int room,uint8_t out[6]){
    static const float rgb[3][3]={{1.01f,.93f,1.12f},{.72f,.92f,1.31f},{1.38f,.56f,.48f}};
    float phase=time+room*1.81f;
    float pulse=fmodf(phase,5.4f);
    float dim=(pulse<.075f || (pulse>.155f && pulse<.25f))?.39f:1.f;
    float power=flicker?dim*(.96f+.036f*sinf(phase*12.3f)+.022f*sinf(phase*27.6f)):1.f;
    const float glow[3]={145.f,101.f,65.f};
    for(int k=0;k<3;k++){
        out[k]=(uint8_t)limitf(rgb[scheme][k]*power*127.5f+.5f,0,255);
        out[k+3]=(uint8_t)limitf(glow[k]*flash*flash+.5f,0,255);
    }
}

