#ifndef PLAY_START_MENU_H
#define PLAY_START_MENU_H

#include <stdbool.h>
#include <stdint.h>

enum { PLAY_MENU_NORMAL=0, PLAY_MENU_DOUBLE=1 };
#define PLAY_MENU_NO_CHOICE UINT32_MAX
typedef struct { int x,y,w,h; } PlayMenuRect;
typedef struct {
    bool active;
    unsigned focus;
    uint32_t confirmed_mode,confirm_count;
} PlayStartMenu;
typedef enum { PLAY_MENU_IGNORED,PLAY_MENU_FOCUSED,PLAY_MENU_CONFIRMED } PlayMenuInput;

static inline PlayStartMenu play_start_menu(void)
{
    return (PlayStartMenu){.active=true,.confirmed_mode=PLAY_MENU_NO_CHOICE};
}

static inline PlayMenuRect play_menu_button(unsigned choice)
{
    return (PlayMenuRect){20,choice==PLAY_MENU_DOUBLE?110:70,216,28};
}

static inline unsigned play_menu_touch(int x,int y)
{
    for(unsigned choice=0;choice<2;++choice){
        const PlayMenuRect r=play_menu_button(choice);
        if(x>=r.x && x<r.x+r.w && y>=r.y && y<r.y+r.h)return choice;
    }
    return PLAY_MENU_NO_CHOICE;
}

/* Caller supplies key-down edges. A menu event is consumed as a whole and
 * never re-dispatched to a gun, item, or grant button in the same input pass. */
static inline PlayMenuInput play_menu_input(PlayStartMenu *menu,bool up,bool down,bool confirm,unsigned touched)
{
    if(!menu || !menu->active)return PLAY_MENU_IGNORED;
    bool changed=false;
    if(touched<2){menu->focus=touched;confirm=true;}
    else if(up!=down){menu->focus^=1u;changed=true;}
    if(confirm){
        menu->active=false;menu->confirmed_mode=menu->focus;++menu->confirm_count;
        return PLAY_MENU_CONFIRMED;
    }
    return changed?PLAY_MENU_FOCUSED:PLAY_MENU_IGNORED;
}

#endif
