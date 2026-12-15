#ifndef PLAY_WAIVER_FLOW_H
#define PLAY_WAIVER_FLOW_H
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
enum {PLAY_WAIVER_OFF,PLAY_WAIVER_INTRO,PLAY_WAIVER_READY,PLAY_WAIVER_PICKUP,
      PLAY_WAIVER_EDIT,PLAY_WAIVER_PRINT,PLAY_WAIVER_RETURN,PLAY_WAIVER_DONE};
enum {PLAY_WAIVER_BOOT=1,PLAY_WAIVER_KEY_SOUND=2,PLAY_WAIVER_SHUTDOWN=4};
typedef struct {
    uint32_t phase,origin,entry_origin,pickup_origin,pressed[28],pressed_mask,events,punches;
    unsigned length,printed,focus;bool signed_once;char name[7];
} PlayWaiverFlow;
/* A confirmed signature belongs to the game, including retries and DON chains.
 * A new menu start clears this flow before accepting another signature. */
static inline void play_waiver_display_name(const PlayWaiverFlow *s,char out[7])
{
    unsigned n=0;
    if(s->signed_once)for(;n<s->length && n<6;++n) {
        const unsigned char c=(unsigned char)s->name[n];
        if(c<'a' || c>'z')break;
        out[n]=(char)(c-'a'+'A');
    }
    out[n]=0;
    if(!n)memcpy(out,"YOU",4);
}
static inline void play_waiver_begin(PlayWaiverFlow *s,uint32_t now)
{*s=(PlayWaiverFlow){.phase=PLAY_WAIVER_INTRO,.origin=now,.entry_origin=now,.focus=2};}
static inline void play_waiver_advance(PlayWaiverFlow *s,uint32_t now)
{
    if(s->phase==PLAY_WAIVER_INTRO && (uint32_t)(now-s->entry_origin)>=541)s->phase=PLAY_WAIVER_READY;
    if(s->phase==PLAY_WAIVER_PICKUP && (uint32_t)(now-s->pickup_origin)>=167)s->phase=PLAY_WAIVER_EDIT;
    if(s->phase==PLAY_WAIVER_PRINT){
        const uint32_t elapsed=now-s->origin;
        s->printed=elapsed<15?0:1+(elapsed-15)*5/51;
        s->punches=elapsed<15?0:(elapsed-15)*5/51;
        if(s->printed>s->length)s->printed=s->length;
        if(s->punches>s->length)s->punches=s->length;
        const uint32_t duration=15+((s->length+1)*51+4)/5;
        if(elapsed>=duration){s->origin+=duration;s->phase=PLAY_WAIVER_RETURN;
            s->signed_once=true;s->events|=PLAY_WAIVER_SHUTDOWN;}
    }
    if(s->phase==PLAY_WAIVER_RETURN && (uint32_t)(now-s->origin)>=140)s->phase=PLAY_WAIVER_DONE;
}
static inline bool play_waiver_pickup(PlayWaiverFlow *s,uint32_t now)
{
    if(s->phase!=PLAY_WAIVER_READY)return false;
    s->origin=s->pickup_origin=now;s->phase=PLAY_WAIVER_PICKUP;s->events|=PLAY_WAIVER_BOOT;return true;
}
static inline bool play_waiver_key(PlayWaiverFlow *s,unsigned key,uint32_t now)
{
    if(s->phase!=PLAY_WAIVER_EDIT || key>=28 ||
       ((s->pressed_mask&(1u<<key)) && (uint32_t)(now-s->pressed[key])<8))return false;
    s->focus=key;s->pressed[key]=now;s->pressed_mask|=1u<<key;s->events|=PLAY_WAIVER_KEY_SOUND;
    if(key==0){
        if(!s->length || !strcmp(s->name,"dealer") || !strcmp(s->name,"god"))return false;
        s->phase=PLAY_WAIVER_PRINT;s->origin=now;return true;
    }
    if(key==1){if(s->length)s->name[--s->length]=0;return true;}
    if(s->length<6){s->name[s->length++]=(char)('a'+key-2);s->name[s->length]=0;}
    return true;
}
#endif
