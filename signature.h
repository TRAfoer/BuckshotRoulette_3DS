#pragma once
#include "play_waiver_flow.h"
#include "build/signkeys.h"

// The raised form covers the table as editing starts. Keep the scene
// behind it in place through stamping and the entire return movement.
static inline bool signatureTableReady(const PlayWaiverFlow *w){
 return w->phase>=PLAY_WAIVER_EDIT&&w->phase<=PLAY_WAIVER_RETURN;
}

// The original writer extinguishes each LED when its character is stamped,
// before the sound of its punch. A backspace also clears the vacated slot.
static inline bool signatureLamp(const PlayWaiverFlow *w,unsigned slot){
 return (w->phase==PLAY_WAIVER_EDIT||w->phase==PLAY_WAIVER_PRINT)&&
        slot>=w->printed&&slot<w->length;
}
static inline bool signatureMarker(const PlayWaiverFlow *w,uint32_t now){
 if(w->phase<PLAY_WAIVER_PICKUP||w->phase>PLAY_WAIVER_RETURN||w->length>=6)return false;
 if(w->phase==PLAY_WAIVER_RETURN&&now-w->origin>=104)return false;
 return (now-w->pickup_origin)%(2*SIGN_BLINK)>=SIGN_BLINK;
}
