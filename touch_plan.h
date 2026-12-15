#pragma once
#include "signature.h"

// The touch framebuffer retains its last transfer. Only hold images whose
// entire contents are accounted for here. The live table still animates
// during every automatic action, including ordinary loss of one charge.
typedef enum {
 PAD_LIVE,PAD_DARK,PAD_ROOM,PAD_ROOM_PAIR,PAD_HALL,PAD_FORM,PAD_KEYS,
 PAD_GATE,PAD_RETRY,PAD_CASE,PAD_OFFER
} PadContent;
typedef struct {
 PadContent kind;
 int focus;
 unsigned origin,detail;
 char letters[7];
} PadImage;
typedef struct {
 PadImage previous;
 unsigned began;
 bool ready;
} PadMemory;
typedef struct {unsigned opacity;bool reuse;} PadPlan;
enum { PAD_FADE=10 };
static inline float lowerExposure(const Game *g,float exposure,bool recoveringLight){
 if(g->screen==ACT&&playerRevival(g)&&exposure==0)return 1.f;
 return recoveringLight&&exposure>1.f?1.f+.10f*(exposure-1.f):exposure;
}
static inline PadContent padContent(const Game *g,bool scene,bool ui){
 if(!scene&&!ui)return PAD_DARK;
 switch(g->screen){
 case ENTRY:
  if(g->pillStage)return PAD_LIVE; // The choice texture has its own opacity.
  if(g->entrance.phase==PLAY_ENTRANCE_CORRIDOR)return PAD_HALL;
  return pairedEntry(g)?PAD_ROOM_PAIR:PAD_ROOM;
 case SIGN:return g->waiver.phase==PLAY_WAIVER_READY?PAD_FORM:PAD_KEYS;
 case HEAVEN:return g->heavenPhase==0?PAD_GATE:PAD_RETRY;
 case PRIZE:return PAD_CASE;
 case PAYOUT:return PAD_OFFER;
 default:return PAD_LIVE;
 }
}
static inline PadPlan planPad(PadMemory *memory,const Game *g,PadContent kind,bool continuous){
 PadImage next={.kind=kind,.focus=g->focus,.origin=g->origin};
 bool moving=kind==PAD_LIVE||g->noticeUntil>g->now;
 if(kind==PAD_KEYS){
  const PlayWaiverFlow *w=&g->waiver;
  next.focus=w->focus;
  next.detail=2*w->length+signatureMarker(w,g->now);
  memcpy(next.letters,w->name,w->length);
 }else if(kind==PAD_CASE){
  next.detail=g->latchMask;
  for(int i=0;i<2;i++)if((g->latchMask&(1u<<i))&&g->now-g->latchAt[i]<=PRIZE_UNLOCK) moving=true;
 }
 const PadImage *last=&memory->previous;
 bool changed=kind!=last->kind||next.origin!=last->origin;
 if(changed)memory->began=g->now;
 unsigned t=g->now-memory->began;
 bool fading=kind!=PAD_LIVE&&kind!=PAD_DARK&&kind!=PAD_OFFER&&t<PAD_FADE;
 unsigned alpha=fading?(t+1)*255/(PAD_FADE+1):255;
 bool stable=continuous&&!moving&&!fading;
 bool same=stable&&memory->ready&&!changed&&next.focus==last->focus&&
           next.detail==last->detail&&!memcmp(next.letters,last->letters,sizeof next.letters);
 memory->previous=next;
 memory->ready=stable;
 return (PadPlan){alpha,same};
}
