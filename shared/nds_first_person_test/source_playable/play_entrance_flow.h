#ifndef PLAY_ENTRANCE_FLOW_H
#define PLAY_ENTRANCE_FLOW_H
#include <stdint.h>
#include <stdbool.h>

enum {PLAY_ENTRANCE_OFF,PLAY_ENTRANCE_BATHROOM,PLAY_ENTRANCE_EXIT,
      PLAY_ENTRANCE_CORRIDOR,PLAY_ENTRANCE_ENTER,PLAY_ENTRANCE_DONE};
enum {PLAY_ENTRANCE_LOBBY_SOUND=1,PLAY_ENTRANCE_STOP_AMBIENCE=2,
      PLAY_ENTRANCE_BACKROOM_SOUND=4,PLAY_ENTRANCE_HANDS_SOUND=8};
typedef struct {uint32_t phase,mode,origin,events,bpm_origin,queued,due;} PlayEntranceFlow;
typedef struct {unsigned clip,pose,blend;int brightness;bool waiting,finished;} PlayEntranceView;

static inline void play_entrance_flow_begin(PlayEntranceFlow *s,unsigned mode,uint32_t now)
{*s=(PlayEntranceFlow){.phase=PLAY_ENTRANCE_BATHROOM,.mode=mode,.origin=now,.bpm_origin=now};}
static inline bool play_entrance_flow_active(const PlayEntranceFlow *s)
{return s->phase>=PLAY_ENTRANCE_BATHROOM && s->phase<PLAY_ENTRANCE_DONE;}
static inline bool play_entrance_flow_input(PlayEntranceFlow *s,uint32_t now,unsigned command,bool ready)
{
    if(!ready || s->queued)return false;
    if(s->phase==PLAY_ENTRANCE_BATHROOM && command==1)s->queued=PLAY_ENTRANCE_EXIT;
    else if(s->phase==PLAY_ENTRANCE_CORRIDOR && command==2)s->queued=PLAY_ENTRANCE_ENTER;
    else return false;
    const uint64_t elapsed=now-s->bpm_origin;
    const uint64_t beat=(elapsed*5+122)/123;
    s->due=s->bpm_origin+(uint32_t)((beat*123+4)/5);
    if(s->due==now){s->phase=s->queued;s->queued=0;s->origin=now;}
    return true;
}
static inline PlayEntranceView play_entrance_flow_view(const PlayEntranceFlow *s,uint32_t now)
{
    PlayEntranceView v={0};const uint32_t elapsed=now-s->origin;
    v.finished=s->phase==PLAY_ENTRANCE_DONE;
    v.waiting=!s->queued && (s->phase==PLAY_ENTRANCE_BATHROOM || s->phase==PLAY_ENTRANCE_CORRIDOR);
    v.pose=((now-s->bpm_origin)%246)/2;
    if(s->phase==PLAY_ENTRANCE_EXIT){
        unsigned step=elapsed/2;if(step>149)step=149;
        v.clip=s->mode?1:4;v.pose=step;
    }else if(s->phase==PLAY_ENTRANCE_CORRIDOR)v.clip=s->mode?2:5;
    else if(s->phase==PLAY_ENTRANCE_ENTER){
        unsigned step=elapsed/2;if(step>276)step=276;
        v.clip=s->mode?3:6;v.pose=step;
    }else if(s->phase==PLAY_ENTRANCE_BATHROOM && elapsed<20)v.brightness=-16+(int)(elapsed*16/20);
    return v;
}
static inline unsigned play_entrance_flow_events(PlayEntranceFlow *s,uint32_t now)
{
    unsigned wanted=0;const uint32_t elapsed=now-s->origin;
    if(s->phase==PLAY_ENTRANCE_EXIT){
        wanted|=PLAY_ENTRANCE_LOBBY_SOUND;
        if(elapsed>=104)wanted|=PLAY_ENTRANCE_STOP_AMBIENCE;
    }else if(s->phase==PLAY_ENTRANCE_ENTER){
        wanted|=PLAY_ENTRANCE_BACKROOM_SOUND;
        if(elapsed>=247)wanted|=PLAY_ENTRANCE_HANDS_SOUND;
    }
    const unsigned fresh=wanted&~s->events;s->events|=wanted;return fresh;
}
static inline bool play_entrance_flow_advance(PlayEntranceFlow *s,uint32_t now)
{
    const uint32_t elapsed=now-s->origin;
    if(s->queued && (int32_t)(now-s->due)>=0){s->phase=s->queued;s->queued=0;s->origin=s->due;return true;}
    if(s->phase==PLAY_ENTRANCE_EXIT && elapsed>=300){s->phase=PLAY_ENTRANCE_CORRIDOR;return true;}
    if(s->phase==PLAY_ENTRANCE_ENTER && elapsed>=554){s->phase=PLAY_ENTRANCE_DONE;return true;}
    return false;
}
#endif
