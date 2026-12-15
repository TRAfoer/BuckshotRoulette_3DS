#pragma once
#ifdef __cplusplus
extern "C" {
#endif
enum { BR_BATH, BR_CORRIDOR, BR_TABLE, BR_OTHER, BR_LAB };
enum { BR_SWITCH=1, BR_ZOOM=2, BR_SHAKE=4, BR_FILTER=8, BR_HELD=16, BR_PAUSE=32 };
typedef struct { float zoom,dx,dy; int linear,room,frames,motion; } BrView;
int br_game(void);
int br_camera(int place, int flags, int ticks, BrView *out);
#ifdef __cplusplus
}
#endif
