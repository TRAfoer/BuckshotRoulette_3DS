#ifndef PLAY_MENU_START_H
#define PLAY_MENU_START_H
#include <stdint.h>
#include <stdbool.h>
typedef struct {uint32_t start,mode;int initial_brightness;bool active;} PlayMenuStart;
typedef struct {uint32_t elapsed,music_q12;int brightness;bool ready;} PlayMenuStartView;
static inline bool play_menu_start_begin(PlayMenuStart *s,unsigned mode,uint32_t now,int brightness)
{
    if(!s || s->active || mode>1 || brightness>0 || brightness< -16)return false;
    *s=(PlayMenuStart){now,mode,brightness,true};return true;
}
static inline PlayMenuStartView play_menu_start_view(const PlayMenuStart *s,uint32_t now)
{
    unsigned t=now-s->start;if(t>60)t=60;
    return (PlayMenuStartView){t,(60-t)*4096/60,
        s->initial_brightness-(int)((16+s->initial_brightness)*t/60),t==60};
}
static inline bool play_menu_start_finish(PlayMenuStart *s,uint32_t now)
{
    if(!s || !s->active || !play_menu_start_view(s,now).ready)return false;
    s->active=false;return true;
}
#endif
