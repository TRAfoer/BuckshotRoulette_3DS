#ifndef PLAY_WAIVER_ASSETS_H
#define PLAY_WAIVER_ASSETS_H
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#include <string.h>
typedef struct {int16_t x,y,z,u,v;} PlayWaiverVertex;
typedef struct {uint16_t v[3];} PlayWaiverTriangle;
typedef struct {uint16_t first,count;uint8_t group,kind,key,led;int16_t press[3];uint16_t reserved;} PlayWaiverPart;
typedef struct {uint8_t group,kind;uint16_t slot;int16_t xyz[4][3];} PlayWaiverLabel;
typedef struct {uint16_t first,count;int16_t x,y;uint8_t neighbor[4];} PlayWaiverKey;
_Static_assert(sizeof(PlayWaiverVertex)==10 && sizeof(PlayWaiverPart)==16 && sizeof(PlayWaiverLabel)==28 && sizeof(PlayWaiverKey)==12,"Waiver ABI");
static inline bool play_waiver_asset_validate(const uint8_t *data,size_t bytes)
{
    if(!data || bytes<128 || bytes>220*1024 || ((uintptr_t)data&3))return false;
    const uint32_t *h=(const void *)data;
    if(memcmp(h,"WAV1",4) || h[1]!=1 || h[2]!=bytes || !h[3] || h[3]>4500 || !h[4] || h[4]>1900 ||
       !h[5] || h[5]>64 || h[6]!=11 || h[7]!=141 || h[22]!=18 || h[23]!=28 || !h[24] || h[24]>1024 || h[25]!=178)return false;
    for(unsigned i=26;i<32;++i)if(h[i])return false;
    const size_t sizes[]={h[3]*10,h[4]*6,h[5]*16,141*11*24,141*24,141,178*52,52,18*28,28*12,h[24]*12,65536,512,16384};
    size_t at=128;
    for(unsigned i=0;i<14;++i){at=(at+3)&~(size_t)3;if(h[8+i]!=at || sizes[i]>bytes-at)return false;at+=sizes[i];}
    if(at!=bytes)return false;
    const PlayWaiverVertex *v=(const void *)(data+h[8]);
    for(unsigned i=0;i<h[3];++i)if(v[i].u<0 || v[i].u>4096 || v[i].v<0 || v[i].v>4096)return false;
    const PlayWaiverTriangle *t=(const void *)(data+h[9]);
    for(unsigned i=0;i<h[4];++i)for(unsigned j=0;j<3;++j)if(t[i].v[j]>=h[3])return false;
    const PlayWaiverPart *p=(const void *)(data+h[10]);unsigned total=0;
    for(unsigned i=0;i<h[5];++i){
        if(p[i].first!=total || !p[i].count || p[i].count>h[4]-total || p[i].group>=11 || p[i].kind>4 ||
           (p[i].key!=255 && p[i].key>=28) || (p[i].kind==4 && p[i].led>=6) || p[i].reserved)return false;
        total+=p[i].count;
    }
    if(total!=h[4])return false;
    for(unsigned i=0;i<141;++i)if(data[h[13]+i]>15)return false;
    const int32_t *c=(const void *)(data+h[14]);
    for(unsigned i=0;i<179;++i){
        for(unsigned j=0;j<12;++j)if(c[i*13+j]<-(1<<24) || c[i*13+j]>(1<<24))return false;
        if(c[i*13+12]< (1<<16) || c[i*13+12]> (120<<16))return false;
    }
    const PlayWaiverLabel *l=(const void *)(data+h[16]);
    for(unsigned i=0;i<18;++i)if(l[i].group>=11 || l[i].kind>2 || l[i].slot>=6)return false;
    const PlayWaiverKey *k=(const void *)(data+h[17]);total=0;
    for(unsigned i=0;i<28;++i){
        if(k[i].first!=total || !k[i].count || k[i].count>h[24]-total)return false;
        for(unsigned j=0;j<4;++j)if(k[i].neighbor[j]>=28)return false;
        total+=k[i].count;
    }
    return total==h[24];
}
static inline bool play_waiver_point_triangle(const int16_t *p,int x,int y)
{
    int64_t a=(int64_t)(p[2]-p[0])*(y-p[1])-(int64_t)(p[3]-p[1])*(x-p[0]);
    int64_t b=(int64_t)(p[4]-p[2])*(y-p[3])-(int64_t)(p[5]-p[3])*(x-p[2]);
    int64_t c=(int64_t)(p[0]-p[4])*(y-p[5])-(int64_t)(p[1]-p[5])*(x-p[4]);
    return ((a>=0 && b>=0 && c>=0) || (a<=0 && b<=0 && c<=0)) && (a || b || c);
}
static inline unsigned play_waiver_touch_key(const uint8_t *data,int x,int y)
{
    const uint32_t *h=(const void *)data;const PlayWaiverKey *k=(const void *)(data+h[17]);
    const int16_t *tri=(const void *)(data+h[18]);
    for(unsigned i=0;i<28;++i)for(unsigned n=0;n<k[i].count;++n)
        if(play_waiver_point_triangle(tri+(k[i].first+n)*6,x*16,y*16))return i;
    return 28;
}
#endif
