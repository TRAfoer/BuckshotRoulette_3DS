#ifndef PLAY_AUDIO_DSP_H
#define PLAY_AUDIO_DSP_H
#include <stdbool.h>
#include <stdint.h>

typedef struct { int32_t predictor; unsigned index; } PlayImaState;
static inline bool play_ima_begin(PlayImaState *s,const uint8_t header[4])
{
    if(!s||!header||header[2]>88||header[3]) return false;
    s->predictor=(int16_t)((unsigned)header[0]|(unsigned)header[1]<<8);
    s->index=header[2];return true;
}
static inline int16_t play_ima_decode(PlayImaState *s,unsigned nibble)
{
    static const int steps[89]={7,8,9,10,11,12,13,14,16,17,19,21,23,25,28,31,34,37,41,45,50,55,60,66,73,
        80,88,97,107,118,130,143,157,173,190,209,230,253,279,307,337,371,408,449,494,544,598,658,724,
        796,876,963,1060,1166,1282,1411,1552,1707,1878,2066,2272,2499,2749,3024,3327,3660,4026,
        4428,4871,5358,5894,6484,7132,7845,8630,9493,10442,11487,12635,13899,15289,16818,18500,
        20350,22385,24623,27086,29794,32767};
    static const int adjustments[8]={-1,-1,-1,-1,2,4,6,8};
    nibble&=15;const int step=steps[s->index];int difference=step>>3;
    if(nibble&1)difference+=step>>2;
    if(nibble&2)difference+=step>>1;
    if(nibble&4)difference+=step;
    int sample=s->predictor+((nibble&8)?-difference:difference);
    if(sample>32767)sample=32767;
    if(sample< -32768)sample=-32768;
    int index=(int)s->index+adjustments[nibble&7];
    if(index<0)index=0;
    if(index>88)index=88;
    s->predictor=sample;s->index=(unsigned)index;return (int16_t)sample;
}

typedef struct {
    int16_t *data;
    uint32_t capacity,channels,read,write,fraction_q16;
} PlayPcmRing;
static inline uint32_t play_pcm_available(const PlayPcmRing *r) { return r->write-r->read; }
static inline bool play_pcm_sample(PlayPcmRing *r,uint32_t step_q16,int32_t *left,int32_t *right)
{
    if(!step_q16||step_q16>(4u<<16)||!r->capacity||!r->data||r->channels<1||r->channels>2)return false;
    const uint32_t next=r->fraction_q16+step_q16,advance=next>>16;
    if(play_pcm_available(r)<advance+1||play_pcm_available(r)<2)return false;
    const unsigned a=(r->read&(r->capacity-1))*r->channels;
    if(step_q16==65536 && !r->fraction_q16){
        *left=r->data[a];*right=r->channels==1?*left:r->data[a+1];
        ++r->read;return true;
    }
    const unsigned b=((r->read+1)&(r->capacity-1))*r->channels;
    const int32_t first=r->data[a],second=r->data[b];
    *left=first+(int32_t)((int64_t)(second-first)*r->fraction_q16/65536);
    if(r->channels==1)*right=*left;
    else{const int32_t x=r->data[a+1],y=r->data[b+1];*right=x+(int32_t)((int64_t)(y-x)*r->fraction_q16/65536);}
    r->read+=advance;r->fraction_q16=next&65535;return true;
}

/* Godot4.1's default low-pass uses one RBJ biquad at Q=.5. At fixed cutoff
 * this factors into two identical bilinear one-poles: a=t/(1+t), t=tan(pi*f/fs).
 * Each stage uses y += a*(x+xprev-2*y), one 64-bit multiply. Q12 histories
 * retain quiet tails; history pairs are xprev/yprev. This fixed-point port
 * and its 22.05kHz/Nyquist bypass are not bit-exact Godot output. */
typedef struct { int32_t history[4]; } PlayLowpass;
_Static_assert(sizeof(PlayLowpass)==16,"Lowpass history ABI");
static inline int32_t play_lowpass(PlayLowpass *s,int32_t sample,uint32_t coefficient_q16)
{
    if(coefficient_q16>=65536){
        for(unsigned i=0;i<4;++i)s->history[i]=sample*4096;
        return sample;
    }
    int32_t value=sample*4096;
    for(unsigned i=0;i<4;i+=2){
        const int32_t previous=s->history[i+1];
        const int32_t delta=value+s->history[i]-2*previous;
        const int32_t filtered=previous+(int32_t)(((int64_t)delta*coefficient_q16)>>16);
        s->history[i]=value;s->history[i+1]=filtered;value=filtered;
    }
    return value/4096;
}
static inline int16_t play_audio_clip(int64_t value)
{
    return (int16_t)(value>32767?32767:value< -32768?-32768:value);
}
#endif
