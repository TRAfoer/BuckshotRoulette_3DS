#pragma once
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include "play_session.h"
#include "build/decks.h"
#include "build/lines.h"
enum { LANG_COUNT=17 };
#include "build/lang_text.h"
#include "build/slots.h"
#include "build/lenses.h"
#include "build/takes.h"
enum Delivery { WAIT_INTAKE,TAKING,HOLDING,PLACING };
enum { DELIVERY_TICKS=27, LIFT_TICKS=24, DONOR_READY=42 };
#include "build/segment.h"
// IntroManager calls BeginGame at 3.61s. The .5 + 2s waits straddle
// the 5.5s entry cut. The original greeting lasts a further 2.3 seconds.
enum {NUM_MODELS=19, EXIT_HOLD_TICKS=120, WAIVER_TALK=37, WAIVER_MOVE=WAIVER_TALK+138};
enum LooseTrack {NO_PROP,TOSS,ASIDE,ACROSS};
typedef struct {enum LooseTrack track;GpShell color;unsigned at,fade;bool fading;} Loose;
#include "play_seed.h"
#include "play_start_menu.h"
#include "play_menu_start.h"
#include "play_entrance_flow.h"
#include "play_waiver_flow.h"
#include "play_payout.h"
#include "../NDS/nds_first_person_test/source_playable/play_audio_assets.h"
#include "../NDS/nds_first_person_test/build/local_text.h"
#include "play_dialogue_policy.h"
// Persist normal-mode lessons independently from Double or Nothing's implicit skips.
enum { READ_FIRST=1,READ_SECOND=2,READ_ITEMS=4,READ_GRID=8,READ_DRILL=16,
       READ_SHOWDOWN=32,READ_FINAL_ITEMS=64,LESSON_MASK=127 };
enum { UP=1,DOWN=2,LEFT=4,RIGHT=8,ACCEPT=16,BACK=32,START=64,ERASE=128,PAUSE=256,QUICK=512,HELD_EXIT=1024 };
typedef struct {int key,x,y;} Input;
enum Greeting { FIRST_VISIT, WELCOME_BACK, FINAL_RETURN };
typedef enum {MENU,FADE,ENTRY,SIGN,CLEAR_DECK,LOAD,INDICATOR,SHOWDOWN,CONSOLE_SETUP,CASE_OPEN,GRANT,CASE_CLOSE,COUNTER,PREVIEW,REVEAL,CLOSE_FLAP,LOADING,CHOICE,RAISE,AIM,THINK,ACT,CHECK_CUFF,DONOR,DEFEAT,PAYOUT,PRIZE,PRIZE_OPEN,ENDING,RESCUE,HEAVEN,ERROR_VIEW} Screen;
typedef struct {
 PlaySession *session;
 int page,volume,pillStage,language;
 unsigned pillTime,pillChosen,exitTicks,exitFade,focusSince;
 bool showEntryFocus;
 bool muted,resumeOnRelease,choiceStarted;
 unsigned lessons,latchAt[2],latchMask;
 PlayMenuStart fade;
 PlayEntranceFlow entrance;
 enum Greeting greeting;
 PlayWaiverFlow waiver;
 PlayPayout payout;
 PlayAction action;
 PlayEvent event;
 PlayDialogue message;
 PlayDialoguePolicy policy;
 PlayView view;
 uint8_t oldStock[2][GP_ITEM_SLOTS];
 PlayGrant grant;
 enum Delivery delivery;
 unsigned deliveryStart;
 unsigned now,origin,seed,noticeUntil;
 unsigned exposureAt,exposureKind;
 unsigned slowAt,slowWall,nextTrackAt;
 bool slowActive,batchQuiet;
 unsigned endingExitAt,heavenPhase;
 bool exitingCar;
 int focus,mode,aim,fx,err,touched,cuffSide;
 bool resolved,paused,quit,pendingClear,deckOpen,queuedForm;
 bool changedFace,away,returning,badMedicine,sawnShot,emitted;
 bool dealerCarry,clearingCuffs;
 Loose loose[2];
 uint8_t priorHealth[2];
 unsigned flickerAt[2];int counterFx;
 Lens startLens;
 Screen screen,previous;
 unsigned readLines,gridStart,menuSince,vinylTicks;
 bool itemsRead,gridShown,drillRead,hasCase,consoleReady,gridFlashing;
 uint8_t tray[8];
 char name[7];
} Game;
static inline unsigned age(const Game *g){return g->now-g->origin;}
// Scene-local clocks in 60 Hz ticks. IntroManager waits .5s before
// RevivalBathroomStart. HeavenManager waits for explicit input twice.
enum { LOSS_BLACK=30, RESCUE_SOUND=90, RESCUE_OPEN=141, RESCUE_SPEAK=171,
       RESCUE_NAME=411, RESCUE_FADE=651, RESCUE_STAND=774, RESCUE_READY=954,
       HEAVEN_DOOR=726, HEAVEN_CHOICE=936, HEAVEN_DONE=187 };
static inline bool heavenReady(const Game *g){
 return (g->heavenPhase==0&&age(g)>=HEAVEN_DOOR)||(g->heavenPhase==1&&age(g)>=HEAVEN_CHOICE);
}
static inline unsigned lossVisibility(const Game *g){
 if(g->screen==DEFEAT)return 0;
 if(g->screen!=RESCUE)return 255;
 unsigned t=age(g);
 if(t<RESCUE_OPEN)return 0;
 if(t<RESCUE_FADE)return 255;
 unsigned phase=t<RESCUE_STAND?(t<RESCUE_FADE+120?RESCUE_FADE+120-t:0):t-RESCUE_STAND;
 return phase>=120?255:(phase*255+60)/120;
}
static inline bool pillsAvailable(const Game *g){
 return !g->mode&&g->greeting==FIRST_VISIT;
}
// Both walking banks contain the smoker. The texture maps are exclusive
// to the body and its prop, checked against the original node hierarchy.
static inline bool hideSmoker(const Game *g,unsigned tex){
 return g->screen==ENTRY&&g->mode&&(tex==18||tex==47);
}
// EndingManager.BeginEnding / ExitGame; main.scn animations 72–74.
enum {CAR_BLACK=72,CAR_REVEAL=360,CAR_LABELS=CAR_BLACK+CAR_REVEAL,CAR_CLOSE=180,CAR_EXIT=240};
static inline unsigned endingVisibility(const Game *g){
 if(g->screen!=ENDING)return 255;
 unsigned t=(g->exitingCar?g->endingExitAt:g->now)-g->origin;
 if(t<=CAR_BLACK)return 0;
 unsigned value=t>=CAR_LABELS?255:((t-CAR_BLACK)*255+CAR_REVEAL/2)/CAR_REVEAL;
 if(!g->exitingCar)return value;
 unsigned dt=g->now-g->endingExitAt;
 return dt>=CAR_CLOSE?0:(value*(CAR_CLOSE-dt)+CAR_CLOSE/2)/CAR_CLOSE;
}
static unsigned impact(const Game *g);
static unsigned baseEnd(const Game *g);
static inline bool recovering(const Game *g);
#include "rounds.h"
#include "prize.h"
#include "revival.h"
static inline int actingItem(const Game *g){
 return g->action.kind==PLAY_ACTION_ADRENALINE_PRELUDE?GP_ADRENALINE:g->action.effect;
}
static inline bool borrowing(const Game *g){
 return g->action.kind==PLAY_ACTION_ITEM&&g->action.stolen_slot>=0;
}
static unsigned takeDelay(const Game *g){
 if(g->previous==DONOR)return 2*LIFT_TICKS;
 return g->previous==CHOICE?LIFT_TICKS:0;
}
static unsigned dealerPickup(const Game *g){
 return 2*pickupTakes[actingItem(g)-1][0].n;
}
enum {FRONT,OPTIONS,CREDITS,LANGUAGES};
#include "menu_light.h"
#include "stage.h"
#include "tempo.h"
#include "director.h"
static void jump(Game *g,Screen stage){
 if(stage==MENU||stage==ERROR_VIEW||stage==ENTRY||stage==DEFEAT){
  g->slowActive=g->batchQuiet=false;g->slowWall=g->nextTrackAt=0;
 }
 g->showEntryFocus=false;
 g->startLens=gameplayLens(g);
 g->dealerCarry=g->clearingCuffs=false;
 if(stage==SIGN)g->queuedForm=false;
 if(stage==ENDING)g->exitingCar=false;
 g->returning=stage==INDICATOR&&g->away;
 if(g->returning)g->away=false;
 g->previous=g->screen;g->screen=stage;g->origin=g->now;g->focus=0;g->touched=-1;g->noticeUntil=0;
}
static void failure(Game *g,int code){jump(g,ERROR_VIEW);g->err=code;}
static void rejected(Game *g){
 g->fx=PA_SFX_BUTTON_HOVER;
 g->noticeUntil=g->now+26;
}
static void setup(Game *g,unsigned seed){
 *g=(Game){.session=play_session_create(seed),.volume=10,.seed=seed,.counterFx=-1,.fx=-1,.touched=-1};
 if(!g->session)failure(g,1);
}
static void enter(Game *g,unsigned entropy){
 // DeathManager saves the ordinary run's signed name. In Double or Nothing
 // it reloads main directly, with the bottle available again.
 bool retry=g->screen==RESCUE||g->screen==HEAVEN;
 g->greeting=!retry?FIRST_VISIT:g->screen==HEAVEN?FINAL_RETURN:WELCOME_BACK;
 if(g->screen==DEFEAT||retry)g->mode=0;
 g->seed=play_seed_confirm(g->seed,g->now,entropy,entropy>>16);
 if(!(retry?play_session_retry_classic(g->session,g->seed):
            play_session_restart_mode(g->session,g->seed,(PlayMode)g->mode))){failure(g,2);return;}
 g->resolved=false;g->event=(PlayEvent){0};g->heavenPhase=0;
 memset(g->oldStock,0,sizeof g->oldStock);
 g->exposureKind=0;
 g->waiver=(PlayWaiverFlow){0};g->payout=(PlayPayout){0};g->action=(PlayAction){0};
 g->message=(PlayDialogue){0};g->policy=(PlayDialoguePolicy){0};
 if(g->greeting==FIRST_VISIT)g->name[0]=0;
 g->pillStage=0;g->pillTime=g->pillChosen=0;
 // The serialized PlayerData starts with numberOfDialogueRead=1.
 g->readLines=g->mode||(g->lessons&READ_SECOND)?3:(g->lessons&READ_FIRST)?2:1;
 g->itemsRead=g->mode||(g->lessons&READ_ITEMS);
 g->gridShown=g->mode||(g->lessons&READ_GRID);
 g->drillRead=g->mode||(g->lessons&READ_DRILL);
 g->pendingClear=g->deckOpen=g->hasCase=g->consoleReady=g->gridFlashing=false;
 memset(g->flickerAt,0,sizeof g->flickerAt);
 g->changedFace=g->away=g->returning=g->badMedicine=g->sawnShot=g->emitted=false;
 memset(g->loose,0,sizeof g->loose);
 play_entrance_flow_begin(&g->entrance,g->mode,g->now);jump(g,ENTRY);
}
static unsigned clearFrame(const Game *g){
 unsigned frame=age(g)/2;
 return frame<CLEAR_FRAMES?frame:CLEAR_FRAMES-1;
}
static inline int visibleStock(const Game *g,int side,int slot){
 // begin_load stages the dealer's entire deal before the round intro.
 // Keep the prior table through the case opening. Only placed player
 // items can join it until the player chooses the last slot.
 if(g->clearingCuffs||(g->screen>=INDICATOR&&g->screen<=CASE_OPEN)||
    (g->screen==GRANT&&side==GP_DEALER&&!(g->delivery==PLACING&&g->view.grants_pending==1)))return g->oldStock[side][slot];
 if(g->screen==CLEAR_DECK)return clearFrame(g)<CLEAR_COMMIT?g->oldStock[side][slot]:0;
 if((g->screen==DONOR||(g->screen==ACT&&borrowing(g)))&&
    side==(int)g->action.actor&&slot==g->action.slot)return 0;
 return g->view.inventory[side][slot];
}
// MainBatchSetup starts the indicator and dealer return together. The
// outgoing stock stays in place until BeginItemGrabbing, after the intro.
static void beginBatch(Game *g,bool carryTable){
 if(carryTable)memcpy(g->oldStock,g->view.inventory,sizeof g->oldStock);
 else memset(g->oldStock,0,sizeof g->oldStock);
 g->pendingClear=false;
 for(int side=0;side<2;side++)for(int j=0;j<GP_ITEM_SLOTS;j++)
  if(g->oldStock[side][j])g->pendingClear=true;
 if(!play_session_begin_load(g->session,&g->action)){failure(g,11);return;}
 g->hasCase=play_session_peek_grant(g->session,&g->grant);
 jump(g,INDICATOR);
}
static void activate(Game *g){
 jump(g,ACT);g->resolved=false;g->emitted=false;
 g->sawnShot=g->action.kind==PLAY_ACTION_SHOT&&g->view.sawed;
 g->event=(PlayEvent){0};
 memcpy(g->priorHealth,g->view.health,sizeof g->priorHealth);
 g->badMedicine=false;
 if(g->action.kind==PLAY_ACTION_ITEM&&g->action.actor==GP_DEALER&&g->action.effect==GP_MEDICINE){
  PlayMoviePrediction branch;
  if(!play_session_movie_prediction(g->session,g->action.ticket,&branch)){failure(g,18);return;}
  g->badMedicine=branch.health_delta<0;
 }
 g->fx=g->action.kind==PLAY_ACTION_SHOT?PA_SFX_GUN_FOLEY1:PA_SFX_CHECK_ITEM_PICKUP;
}
// EndDealerTurn restarts the same turn after .4 + 1.7 s. There is no
// EndTurnMain, camera return or second reach between these two clips.
enum { DEALER_REPEAT_AT=24+102, DEALER_REJOIN=114-60, DEALER_DROP=27 };
static bool dealerRepeat(const Game *g){
 return g->screen==ACT&&g->resolved&&g->action.kind==PLAY_ACTION_SHOT&&
        g->action.actor==GP_DEALER&&g->action.target==GP_DEALER&&
        g->event.shell==GP_BLANK&&g->view.ammo_remaining&&
        !g->view.cuffed[GP_DEALER]&&!g->sawnShot;
}
static void startDealer(Game *g,bool carry){
 if(!play_session_begin_dealer(g->session,&g->action)){failure(g,14);return;}
 if(carry&&g->action.kind!=PLAY_ACTION_SHOT){
  // DealerChoice already selected the next item. Keep its ticket through
  // the .45 s transition, without deciding or consuming a second time.
  g->resolved=g->emitted=false;
  g->event=(PlayEvent){0};
  g->dealerCarry=true;
  return;
 }
 activate(g);
 if(carry){
  g->dealerCarry=true;
  g->origin-=DEALER_REJOIN;
  g->fx=-1;
 }
}
static void beginLoss(Game *g){
 // DeathManager blocks both views on the same tick that health reaches zero.
 g->fx=g->action.kind==PLAY_ACTION_SHOT?PA_SFX_TEMP_GUNSHOT_LIVE:PA_SFX_PLAYER_DEATH_MEDICINE;
 g->counterFx=-1;g->exposureKind=0;g->heavenPhase=0;
 jump(g,DEFEAT);
}
static void dispatch(Game *g){
 PlayView v=play_session_view(g->session);
 switch(v.phase){
 case GP_NEED_LOAD:jump(g,LOAD);break;
 case GP_PLAYER_TURN:jump(g,CHOICE);break;
 case GP_DEALER_TURN:{
  bool carry=dealerRepeat(g);
  bool afterItem=g->screen==ACT&&g->action.actor==GP_DEALER&&g->action.kind==PLAY_ACTION_ITEM;
  jump(g,THINK);
  // DealerChoice recurses immediately once the item's own cues finish.
  if(carry||afterItem)startDealer(g,carry);
  break;}
 case GP_LOST:beginLoss(g);break;
 case GP_WON:
  jump(g,PAYOUT);g->payout=(PlayPayout){0};
  if(!play_payout_begin(&g->payout,g->mode,g->now,v.previous_score,v.score))failure(g,3);
  g->fx=g->mode?PA_SFX_DOUBLE_OR_NOTHING_BOOTUP:-1;break;
 default:failure(g,4);break;
 }
}
static inline bool onTable(const Game *g){
 return !g->paused && g->screen>=CLEAR_DECK && g->screen<DEFEAT;
}
// Input can be locked while the top camera pans. The table stays visible
// for the entire hand, including delivery, loading and the dealer's turn.
static inline bool donorReady(const Game *g){
 return age(g)>=DONOR_READY;
}
static inline bool choiceReady(const Game *g){
 if(g->previous==DONOR)return age(g)>=PAN_TICKS;
 return age(g)>=PAN_TICKS||!memcmp(&g->startLens,&sockets[S_ENEMY],sizeof(Lens));
}
static inline bool lowerScene(const Game *g){
 if(g->paused)return false;
 if(g->screen==ENTRY)return !g->pillStage&&!g->entrance.queued&&(
   (g->entrance.phase==PLAY_ENTRANCE_BATHROOM&&(g->greeting==WELCOME_BACK||g->now-g->entrance.origin>=20))||
    g->entrance.phase==PLAY_ENTRANCE_CORRIDOR);
 if(g->screen==HEAVEN)return heavenReady(g);
 if(g->screen==PRIZE)return age(g)>=PRIZE_READY;
 if(g->screen==FADE||g->screen==MENU)return g->page==FRONT||(g->page==CREDITS&&menuVisibility(g));
 if(g->screen==SIGN){
  const PlayWaiverFlow *w=&g->waiver;
  return w->phase==PLAY_WAIVER_READY||w->phase==PLAY_WAIVER_EDIT;
 }
 // A release during the round introduction is still part of the cutscene.
 if(g->clearingCuffs&&!g->view.load_index)return false;
 if(g->screen==LOAD)return !g->returning&&g->view.load_index!=0;
 return g->screen>=CASE_OPEN&&g->screen<=DONOR;
}
// Only the two automatic shots immediately following a round introduction
// can slide. Both finish well before input, even at the fastest pace.
enum { TABLE_SLIDE_TICKS=30 };
static inline unsigned tableSlide(const Game *g){
 if((g->screen!=CASE_OPEN&&g->screen!=COUNTER)||
    (g->previous!=INDICATOR&&g->previous!=CONSOLE_SETUP&&g->previous!=CLEAR_DECK&&
     !(g->previous==CHECK_CUFF&&!g->view.load_index)))return 0;
 unsigned t=age(g),n=TABLE_SLIDE_TICKS;
 if(t>=n)return 0;
 unsigned left=n-t;
 return (240*left*left*(n+2*t)+n*n*n/2)/(n*n*n);
}
static void startPreview(Game *g){
 jump(g,!g->view.load_index?COUNTER:PREVIEW);
}
static void beginDistribution(Game *g){
 if(g->pendingClear)jump(g,CLEAR_DECK);
 else if(g->hasCase)jump(g,CASE_OPEN);else startPreview(g);
}
// RemoveAllCuffsRoutine runs before any new items appear. The session
// commits its prepared load only at the end of the presentation, so apply
// the visual release here without advancing the session or its RNG.
static void refreshView(Game *g){
 g->view=play_session_view(g->session);
 if(g->view.pending!=PLAY_ACTION_LOAD||g->screen==INDICATOR)return;
 for(int side=0;side<2;side++){
  if(g->clearingCuffs){
   if(g->cuffSide==GP_DEALER&&side==GP_PLAYER)continue;
   if(g->cuffSide==side&&age(g)<(side==GP_DEALER?18u:36u))continue;
  }
  g->view.cuffed[side]=g->view.cuff_skipped[side]=false;
 }
}
static void startRound(Game *g){
 if(g->view.cuffed[GP_DEALER]||g->view.cuffed[GP_PLAYER]){
  int side=g->view.cuffed[GP_DEALER]?GP_DEALER:GP_PLAYER;
  jump(g,CHECK_CUFF);
  g->cuffSide=side;
  g->clearingCuffs=true;
 }else if(finalIntro(g))jump(g,SHOWDOWN);
 else beginDistribution(g);
}
static void chooseGrant(Game *g){
 PlayView v=play_session_view(g->session);
 if(!play_session_peek_grant(g->session,&g->grant)){if(g->screen==GRANT){jump(g,CASE_CLOSE);g->fx=PA_SFX_BRIEFCASE_COMPARTMENT_HIDE;}else startPreview(g);return;}
 jump(g,GRANT);g->delivery=WAIT_INTAKE;g->deliveryStart=g->now;
 while(g->focus<8 && v.inventory[GP_PLAYER][g->focus])g->focus++;
 if(g->focus==8)failure(g,5);
}
static int slotAt(Input i,int side){
 if(i.x<0||i.y<0)return -1;
 int best=-1,dist=9999;
 for(int j=0;j<8;j++){
  int x=abs(i.x-slotCenter[side][j][0]),y=abs(i.y-slotCenter[side][j][1]);
  if(x<=23&&y<=33&&x*x+y*y<dist){best=j;dist=x*x+y*y;}
 }
 return best;
}
static int dealerGrid(int s,int key){
 static const int order[8]={0,1,4,5,2,3,6,7};
 int j=0;while(order[j]!=s)j++;
 if(key&LEFT)j=(j+7)%8;
 if(key&RIGHT)j=(j+1)%8;
 if(key&(UP|DOWN))j^=4;
 return order[j];
}
static int moveGrid(int slot,int key){
 if(key&LEFT)return (slot+7)%8;
 if(key&RIGHT)return (slot+1)%8;
 if(key&(UP|DOWN))return slot^4;
 return slot;
}
static void tableInput(Game *g,Input in){
 const int k=in.key;int slot=slotAt(in,g->screen==DONOR);
 bool press=k&ACCEPT;
 if(k||in.x>=0)g->noticeUntil=0;
 if(g->screen==GRANT){
  unsigned elapsed=g->now-g->deliveryStart;
  if(g->delivery==WAIT_INTAKE){
   if(press||(abs(in.x-160)<=44&&abs(in.y-120)<=29)){
    g->delivery=TAKING;g->deliveryStart=g->now;g->fx=PA_SFX_CHECK_ITEM_PICKUP;
   }
   return;
  }
  if(g->delivery==TAKING){
   if(elapsed>=DELIVERY_TICKS)g->delivery=HOLDING;
   else return;
  }
  if(g->delivery==PLACING){
   if(elapsed>=DELIVERY_TICKS){
    if(!play_session_place_grant(g->session,g->grant.load_ticket,g->grant.ordinal,g->focus)){failure(g,17);return;}
    g->fx=PA_SFX_ITEM_GRID_INDICATOR_BLIP;chooseGrant(g);
   }
   return;
  }
 }
 if(g->screen==GRANT||g->screen==DONOR){
  g->focus=g->screen==DONOR?dealerGrid(g->focus,k):moveGrid(g->focus,k);
  if(slot>=0){g->focus=slot;press=true;}
  if(g->screen==GRANT && press){
   if(g->view.inventory[GP_PLAYER][g->focus]){rejected(g);return;}
   g->delivery=PLACING;g->deliveryStart=g->now;
  }else if(g->screen==DONOR){
   if(k&BACK){
    if(!play_session_cancel_donor(g->session,g->action.ticket))failure(g,6);
    else dispatch(g);
   }else if(press){
    if(play_session_choose_donor(g->session,g->action.ticket,g->focus,&g->action))activate(g);
    else rejected(g);
   }
  }
  return;
 }
 if(k&UP)g->focus=g->focus==0?5:g->focus<=4?0:g->focus-4;
 if(k&DOWN)g->focus=g->focus==0?1:g->focus>4?0:g->focus+4;
 if(k&LEFT)g->focus=(g->focus+8)%9;
 if(k&RIGHT)g->focus=(g->focus+1)%9;
 if(in.y>=0&&in.y<170&&in.x>=118&&in.x<204)slot=-2;
 if((k&(UP|DOWN|RIGHT|LEFT|BACK))||(in.x>=0&&slot==-1))g->touched=-1;
 if(slot!=-1){
  int selected=slot==-2?0:slot+1;
  press=selected==g->touched&&selected==g->focus;
  g->touched=selected;g->focus=selected;

 }
 if(!press)return;
 if(!g->focus){jump(g,RAISE);g->aim=GP_DEALER;g->fx=PA_SFX_GUN_FOLEY1;return;}
 if(play_session_begin_player_item(g->session,g->focus-1,&g->action))activate(g);
 else rejected(g);
}
#include "input_ui.h"
static void signInput(Game *g,Input in){
 PlayWaiverFlow *w=&g->waiver;
 int k=in.key;bool tap=entryHit(in,SIGN_X,SIGN_Y,66);
 if(w->phase==PLAY_WAIVER_INTRO){
  // A request may skip the greeting hold, but never cuts through the pan.
  if((k&ACCEPT)||tap){
   g->queuedForm=true;
   if(age(g)<WAIVER_MOVE)g->origin=g->now-WAIVER_MOVE;
  }
  if(age(g)<WAIVER_MOVE+PAN_TICKS)return;
  // RoundManager.MainBatchSetup resumes directly after greeting a player
  // who has already signed. Do not create a second keyboard or lose the name.
  if(g->greeting==FIRST_VISIT)w->phase=PLAY_WAIVER_READY;
  else {w->phase=PLAY_WAIVER_DONE;w->signed_once=true;}
 }
 unsigned punches=w->punches;
 if(w->phase!=PLAY_WAIVER_PICKUP||g->now-w->pickup_origin>=T_WAIVER)play_waiver_advance(w,g->now);
 if(w->punches>punches)g->fx=PA_SFX_SIGNATURE_MACHINE_LETTER_PUNCH;
 if(w->events&PLAY_WAIVER_SHUTDOWN){
  w->events&=~PLAY_WAIVER_SHUTDOWN;
  g->fx=PA_SFX_SIGNATURE_MACHINE_SHUTDOWN1;
 }
 if(w->phase==PLAY_WAIVER_READY && (g->queuedForm||(k&ACCEPT)||tap)){
  play_waiver_pickup(w,g->now);g->fx=PA_SFX_SIGNATURE_MACHINE_BOOTUP_HIGH_PASS;return;
 }
 if(w->phase==PLAY_WAIVER_DONE){
  if(g->greeting==FIRST_VISIT)play_waiver_display_name(w,g->name);
  beginBatch(g,false);return;
 }
 if(w->phase!=PLAY_WAIVER_EDIT)return;
 w->focus=machineMove(w->focus,k);
 int key=machineKey(in.x,in.y);
 if(key>=0){w->focus=key;k|=ACCEPT;}
 if(k&(START|BACK|ERASE|ACCEPT)){
  unsigned letter=k&START?0:k&(BACK|ERASE)?1:w->focus;
  w->focus=letter;
  if((letter>=2&&w->length>=6)||(letter==1&&!w->length)){rejected(g);return;}
  if(play_waiver_key(w,letter,g->now)){g->fx=PA_SFX_SIGNATURE_MACHINE_KEY_PRESS;g->noticeUntil=0;}
  else if(!letter)rejected(g);
 }
}
static inline unsigned useTicks(const Game *g){
 int item=actingItem(g);
 if(medicineLoss(g)&&!g->event.killed)return takeDelay(g)+REV_PILL_END;
 if(g->badMedicine)return reactionAt(g)+211;
 if(g->action.actor==GP_DEALER)return dealerPickup(g)+2*dealerTakes[item].n;
 static const unsigned length[]={0,336,300,T_INSPECT+12,269,252,408,192,474,330};
 return takeDelay(g)+length[item];
}
static unsigned impact(const Game *g){
 if(g->action.kind==PLAY_ACTION_SHOT)
  return g->action.actor==GP_PLAYER?165:114+(g->action.target==GP_DEALER?132:120);
 int item=actingItem(g);
 if(item==GP_HANDSAW)return g->action.actor==GP_PLAYER?takeDelay(g)+CUT_USER_TICK:dealerPickup(g)+CUT_DEALER_TICK;
 if(g->action.actor==GP_DEALER){
  if(item==GP_MEDICINE||item==GP_CIGARETTES)return dealerHealthAt(g)+48;
  return dealerPickup(g)+dealerTakes[item].impact;
 }
 // ItemInteraction effect cues in 60 Hz ticks, including the counter beat.
 static const unsigned cue[]={0,251,222,4,0,138,REV_PILL_RESULT,0,192,330};
 return takeDelay(g)+cue[item];
}
static unsigned baseEnd(const Game *g){
 const PlayAction *a=&g->action;
 if(a->kind!=PLAY_ACTION_SHOT)return useTicks(g);
 if(g->resolved&&g->event.shell==GP_LIVE){
  if(!g->event.killed&&a->target==GP_DEALER)
   return impact(g)+246+2*(g->view.cuffed[GP_DEALER]?actor_arriveCuffed.n:actor_arrive.n)-30;
  if(g->event.killed&&a->target==GP_PLAYER)return impact(g);
  if(a->target==GP_DEALER&&g->event.killed)
   return impact(g)+(g->view.major_round<2?BATCH_DONE:BATCH_FINAL);
  return impact(g)+counterAfterHit(g)+126+revivalHold(g);
 }
 if(a->actor==GP_PLAYER)return a->target==GP_PLAYER?351:339;
 if(dealerRepeat(g))return impact(g)+DEALER_REPEAT_AT;
 return impact(g)+192;
}
#include "table_cues.h"
#include "counter.h"
#include "speech.h"
static int effectSound(GpItem item){
 static const int snd[]={PA_SFX_BUTTON_PRESS3,PA_SFX_PLAYER_USE,115,119,117,116,120,118,114,113};
 return snd[item];
}
static void actionStep(Game *g){
 PlayAction a=g->action;
 unsigned elapsed=age(g);
 if(a.kind==PLAY_ACTION_ADRENALINE_PRELUDE){
  if(elapsed<useTicks(g))return;
  if(!play_session_finish_prelude(g->session,a.ticket,&g->action)){failure(g,7);return;}
  if(g->action.kind==PLAY_ACTION_ITEM){activate(g);return;}
  jump(g,DONOR);
  unsigned mask=play_session_view(g->session).donor_mask;
  if(!mask){failure(g,8);return;}
  while(!(mask&(1u<<g->focus)))g->focus++;
  return;
 }
 if(!g->resolved && elapsed>=impact(g)){
  if(!play_session_resolve_shown(g->session,a.ticket,&g->event)){failure(g,9);return;}
  g->resolved=true;
  if(g->event.killed&&!g->event.health[GP_PLAYER]){
   if(!play_session_finish_shown(g->session,a.ticket)){failure(g,10);return;}
   dispatch(g);
   return;
  }
  if(dealerHit(g)){g->changedFace=true;beginFinish(g);}
  g->fx=a.kind==PLAY_ACTION_SHOT?(g->event.shell==GP_LIVE?PA_SFX_TEMP_GUNSHOT_LIVE:PA_SFX_TEMP_GUNSHOT_BLANK):effectSound(a.effect);
  if(a.kind!=PLAY_ACTION_SHOT&&(a.actor==GP_DEALER||a.effect==GP_HANDSAW))g->fx=-1;
  return;
 }
 if(g->resolved && elapsed>=actionEnd(g)){
  if(dealerHit(g)&&g->event.killed)g->away=true;
  if(!play_session_finish_shown(g->session,a.ticket)){failure(g,10);return;}
  PlayView next=play_session_view(g->session);
  if(a.kind==PLAY_ACTION_SHOT&&(next.phase==GP_DEALER_TURN||next.phase==GP_PLAYER_TURN)){
   for(int side=0;side<2;side++){
    if(g->view.cuff_skipped[side]!=next.cuff_skipped[side]){
     g->cuffSide=side;jump(g,CHECK_CUFF);return;
    }
   }
  }
  if(next.phase==GP_NEED_LOAD&&next.major_round!=g->view.major_round)beginBatch(g,true);
  else dispatch(g);
 }
}
static void loadingCues(Game *g,unsigned dt){
  unsigned t=age(g);
  unsigned n=g->view.upcoming_load.live+g->view.upcoming_load.blank;
  if(crossed(t,dt,loadLead(g)+27)||crossed(t,dt,countAt(g,n)))g->fx=PA_SFX_CRACK1;
  for(unsigned j=0;j<n;j++){
   unsigned when=countAt(g,j);
   if(crossed(t,dt,when))g->fx=PA_SFX_LOAD_SINGLE_SHELL;
  }
  if(crossed(t,dt,returnHomeAt(g)-48))g->fx=PA_SFX_RACK_SHOTGUN;
}
static void update(Game *g,Input in,unsigned dt,unsigned entropy){
 int k=in.key;
 g->fx=-1;g->counterFx=-1;
 if(g->paused){
  // When already paused, distinguish a SELECT tap from a new long hold.
  if(k&PAUSE){g->resumeOnRelease=true;g->exitFade=EXIT_FADE;}
  else g->exitFade=g->exitFade>dt?g->exitFade-dt:0;
  if(k&HELD_EXIT){
   g->exitTicks+=dt;
   if(g->exitTicks>=EXIT_HOLD_TICKS){
    g->paused=g->resumeOnRelease=g->fade.active=false;g->page=FRONT;jump(g,MENU);
   }
   return;
  }
  g->exitTicks=0;
  if(k&BACK)g->quit=true;
  if((k&(ACCEPT|START))||g->resumeOnRelease||in.x>=0)g->paused=false;
  return;
 }
 if(g->screen==ERROR_VIEW){if((k&~HELD_EXIT)||in.x>=0)g->quit=true;return;}
 if(g->screen==ENDING){
  if(!g->exitingCar&&((k&~HELD_EXIT)||in.x>=0)){
   g->exitingCar=true;g->endingExitAt=g->now;
  }
  if(g->exitingCar&&g->now+dt-g->endingExitAt>=CAR_EXIT){g->page=FRONT;jump(g,MENU);return;}
 }else if((k&PAUSE)||((k&START)&&g->screen!=MENU&&g->screen!=SIGN)){
  if(g->screen==MENU)g->quit=true;
  else {g->paused=true;g->resumeOnRelease=false;g->exitTicks=0;g->exitFade=(k&PAUSE)?EXIT_FADE:0;g->touched=-1;}
  return;
 }
 dt=sceneTicks(g,dt);
 g->now+=dt;
 refreshView(g);
 if(g->screen>=CLEAR_DECK && g->screen<=DONOR)play_session_clock_tick(g->session,g->now);
 bool yes=(k&ACCEPT)||(in.x>=0&&in.y>=65&&in.y<=211);
 switch(g->screen){
 case MENU:mainMenu(g,in);break;
 case FADE:if(play_menu_start_finish(&g->fade,g->now))enter(g,entropy);break;
 case ENTRY:{
  int previousFocus=g->focus;
  if(bathroomSelect(g,in,entropy)){
   if(g->pillStage)g->showEntryFocus=false;
   else if(previousFocus!=g->focus){g->focusSince=g->now;g->showEntryFocus=true;}
   break;
  }
  PlayEntranceFlow *e=&g->entrance;
  if(e->phase==PLAY_ENTRANCE_ENTER && g->now-e->origin>=330)e->phase=PLAY_ENTRANCE_DONE;
  else play_entrance_flow_advance(e,g->now);
  if(e->phase==PLAY_ENTRANCE_DONE){jump(g,SIGN);play_waiver_begin(&g->waiver,g->now);break;}
  if((k&QUICK)&&(e->phase==PLAY_ENTRANCE_ENTER||e->phase==PLAY_ENTRANCE_EXIT)){
   e->origin=g->now-(e->phase==PLAY_ENTRANCE_ENTER?330u:300u);break;
  }
  bool door=lowerScene(g)&&tapDoor(g,in);
  // IntroManager plays both door clips immediately. The beat belongs to the club light.
  if(((k&(UP|RIGHT|ACCEPT))||door)&&
     (e->phase==PLAY_ENTRANCE_BATHROOM||e->phase==PLAY_ENTRANCE_CORRIDOR)){
   g->showEntryFocus=false;
   e->phase=e->phase==PLAY_ENTRANCE_BATHROOM?PLAY_ENTRANCE_EXIT:PLAY_ENTRANCE_ENTER;
   e->origin=g->now;
  }
  unsigned cues=play_entrance_flow_events(e,g->now);
  if(cues&PLAY_ENTRANCE_LOBBY_SOUND)g->fx=PA_SFX_KICK_DOOR_ENTER_LOBBY;
  if(cues&PLAY_ENTRANCE_BACKROOM_SOUND)g->fx=PA_SFX_KICK_DOOR_ENTER_BACKROOM;
  if(cues&PLAY_ENTRANCE_HANDS_SOUND)g->fx=PA_SFX_DEALER_HANDS_ON_TABLE;
  break;}
 case SIGN:signInput(g,in);break;
 case CLEAR_DECK:
  if(crossed(age(g),dt,2*CLEAR_START))g->fx=PA_SFX_MAIN_COMPARTMENT_CLEAR;
  if(age(g)>=CLEAR_END){
   memset(g->oldStock,0,sizeof g->oldStock);
   g->pendingClear=false;
   beginDistribution(g);
  }
  break;
 case LOAD:
  if(age(g)>=PAN_TICKS){
   memcpy(g->oldStock,g->view.inventory,sizeof g->oldStock);
   if(!play_session_begin_load(g->session,&g->action))failure(g,11);
   else{
    g->hasCase=play_session_peek_grant(g->session,&g->grant);
    startRound(g);
   }
  }
  break;
 case INDICATOR:{
  unsigned t=age(g);
  if(g->batchQuiet&&t>=120){g->batchQuiet=false;g->nextTrackAt=g->now;}
  if(g->returning&&t==dt)g->fx=PA_SFX_DEALER_HANDS_ON_TABLE;
  if(crossed(t,dt,ROUND_FRAME))g->fx=PA_SFX_ROUND_INDICATOR_HUM;
  for(unsigned at=ROUND_FIRST;at<ROUND_END;at+=BLINK_TIME)
   if(crossed(t,dt,at))g->fx=PA_SFX_ROUND_BLINKER_WAVE;
  if(t>=ROUND_END){
   g->fx=PA_SFX_ROUND_INDICATOR_SHUT_DOWN;
   startRound(g);
  }
  break;}
 case SHOWDOWN:
  if(age(g)>=showdownEnd(g)){
   jump(g,CONSOLE_SETUP);
   g->lessons|=READ_SHOWDOWN;
  }
  break;
 case CONSOLE_SETUP:
  g->fx=consoleCue(age(g),dt);
  if(age(g)>=CONSOLE_END){g->consoleReady=true;beginDistribution(g);}
  break;
 case CASE_OPEN:
  if(crossed(age(g),dt,caseOpenAt(g)))g->fx=PA_SFX_BRIEFCASE_COMPARTMENT_SHOW;
  if(!g->deckOpen&&crossed(age(g),dt,deckAt(g)))g->fx=PA_SFX_MAIN_COMPARTMENT_SHOW_ITEMS;
  if(age(g)>=caseEnd(g)){
   g->deckOpen=true;
   if(firstItems(g))g->lessons|=READ_ITEMS;
   if(finalIntro(g))g->lessons|=READ_FINAL_ITEMS;
   chooseGrant(g);g->itemsRead=true;
  }
  break;
 case CASE_CLOSE:if(age(g)>=114)startPreview(g);break;
 case COUNTER:if(age(g)>=114)jump(g,PREVIEW);break;
 case PREVIEW:if(age(g)>=30){unsigned start=g->origin;Lens origin=g->startLens;jump(g,REVEAL);g->origin=start+30;g->startLens=origin;arrangeTray(g);g->fx=PA_SFX_SHELL_LATCH1;}break;
 case GRANT:case CHOICE:case DONOR:
  if(g->screen==DONOR&&!donorReady(g))break;
  if(g->screen==CHOICE&&!choiceReady(g))break;
  if(g->screen==GRANT&&g->delivery==TAKING&&!g->gridShown&&g->now-g->deliveryStart>=DELIVERY_TICKS-12){
   g->lessons|=READ_GRID;g->gridShown=g->gridFlashing=true;g->gridStart=g->deliveryStart+DELIVERY_TICKS-12;
   g->fx=PA_SFX_ITEM_GRID_INDICATOR_BLIP;
  }
  if(g->screen==GRANT&&g->gridFlashing&&crossed(g->now-g->gridStart,dt,12))g->fx=PA_SFX_ITEM_GRID_INDICATOR_BLIP;
  tableInput(g,in);
  break;
 case REVEAL:
  for(unsigned j=0;j<previewCount(g);j++)if(crossed(age(g),dt,trayToneAt(j)))
   g->fx=trayRed(g,j)?PA_SFX_SHELL_INDICATOR_LIVE:PA_SFX_SHELL_INDICATOR_BLANK;
  if(age(g)>=trayLength(g)||(age(g)>=60&&yes)){
   if(quietTray(g)&&!g->mode){g->drillRead=true;g->lessons|=READ_DRILL;}
   jump(g,CLOSE_FLAP);g->fx=PA_SFX_SHELL_LATCH2;
  }break;
 case CLOSE_FLAP:
  if(age(g)>=(fastLoad(g)?12u:30u)){jump(g,LOADING);}
  break;
 case LOADING:{
  unsigned t=age(g);
  loadingCues(g,dt);
  if(t>=returnHomeAt(g)+PAN_TICKS){
   if(spokenHold(g)){
    g->lessons|=g->readLines==1?READ_FIRST:READ_SECOND;
    g->readLines++;
   }
   if(!play_session_finish_shown(g->session,g->action.ticket))failure(g,12);
   else dispatch(g);
  }break;}
 case RAISE:if(age(g)>=42)jump(g,AIM);break;
 case AIM:
  if(k&(LEFT|UP))g->aim=GP_DEALER;
  if(k&(RIGHT|DOWN))g->aim=GP_PLAYER;
  if(in.y>=0&&in.y<185&&in.x>=104&&in.x<216)g->aim=in.y<82?GP_DEALER:GP_PLAYER;
  if((k&ACCEPT)||(in.x>=104&&in.x<216&&in.y>=0&&in.y<185)){
   if(!play_session_begin_shot(g->session,(GpActor)g->aim,&g->action))failure(g,13);
   else activate(g);
  }break;
 case THINK:
  if(g->dealerCarry){
   if(age(g)>=DEALER_DROP)activate(g);
  }else if(age(g)>=52)startDealer(g,false);
  break;
 case CHECK_CUFF:
  if(g->clearingCuffs){
   if(age(g)>=(g->cuffSide==GP_DEALER?46u:84u))startRound(g);
  }else if(age(g)>=(g->cuffSide==GP_PLAYER?84u:g->view.cuffed[GP_DEALER]?60u:66u))dispatch(g);
  break;
 case ACT:
  if(dealerHit(g)){
   unsigned hit=impact(g);
   finishCues(g,dt);
   if(age(g)>=hit+24&&age(g)-dt<hit+24)g->fx=PA_SFX_DEALER_FLY_AWAY_CRASH2;
   if(!g->event.killed&&age(g)>=hit+246&&age(g)-dt<hit+246)
    g->fx=g->view.cuffed[GP_DEALER]?PA_SFX_DEALER_HANDS_ON_TABLE_CUFFED:PA_SFX_DEALER_HANDS_ON_TABLE;
  }
  if(g->action.actor==GP_DEALER&&g->action.kind!=PLAY_ACTION_SHOT){
   static const int use[]={0,PA_SFX_DEALER_USE1,PA_SFX_DEALER_USE_CIGARETTES,PA_SFX_DEALER_USE_MAGNIFIER,
    PA_SFX_DEALER_USE_HANDSAW,PA_SFX_DEALER_USE_HANDCUFFS,PA_SFX_DEALER_USE_MEDICINE,PA_SFX_DEALER_USE_INVERTER,
    PA_SFX_DEALER_USE_BURNER_PHONE,PA_SFX_DEALER_USE_ADRENALINE};
   if(age(g)>=dealerPickup(g)&&age(g)-dt<dealerPickup(g))g->fx=use[actingItem(g)];
   if(g->badMedicine&&age(g)>=reactionAt(g)&&age(g)-dt<reactionAt(g))g->fx=PA_SFX_DEALER_DEATH_MEDICINE1;
  }
  if(g->action.kind==PLAY_ACTION_SHOT&&g->action.actor==GP_DEALER&&age(g)>=27&&age(g)-dt<27)g->fx=PA_SFX_CRACK1;
  if(itemAction(g,GP_HANDSAW)&&g->action.actor==GP_PLAYER&&age(g)>=takeDelay(g)&&age(g)-dt<takeDelay(g))
   g->fx=effectSound(GP_HANDSAW);
  if(recovering(g)&&age(g)-baseEnd(g)>=36&&age(g)-baseEnd(g)-dt<36)g->fx=PA_SFX_GROW_BARREL;
  actionStep(g);break;
 case DEFEAT:
  if(age(g)>=LOSS_BLACK){
   if(g->mode)enter(g,entropy);
   else jump(g,g->view.major_round==2?HEAVEN:RESCUE);
  }
  break;
 case RESCUE:
  if(age(g)>=RESCUE_READY){enter(g,entropy);g->fx=PA_SFX_SHOW_CURSOR;}
  break;
 case HEAVEN:
  if(g->heavenPhase==2){
   if(age(g)>=HEAVEN_DONE){
    if(g->focus)g->quit=true;
    else enter(g,entropy);
   }
  }else if(heavenReady(g)){
   unsigned ready=g->heavenPhase?HEAVEN_CHOICE:HEAVEN_DOOR;
   if(crossed(age(g),dt,ready))g->fx=PA_SFX_SHOW_CURSOR;
   if(!g->heavenPhase){
    if((k&ACCEPT)||entryHit(in,160,120,45)){
     g->heavenPhase=1;g->origin=g->now;
    }
   }else{
    if(k&(LEFT|UP))g->focus=0;
    if(k&(RIGHT|DOWN))g->focus=1;
    bool tap=in.x>=98&&in.x<=222&&in.y>=130&&in.y<=172;
    if(tap)g->focus=in.y>=150;
    if((k&ACCEPT)||tap){
     g->heavenPhase=2;g->origin=g->now;g->fx=PA_SFX_BUTTON_DEATH_NEW;
    }
   }
  }
  break;
 case PAYOUT:{
  PlayPayoutView v=play_payout_view(&g->payout,g->now);
  if(v.input_ready){
   if(k&(RIGHT|DOWN))g->focus=1;
   if(k&(LEFT|UP))g->focus=0;
   bool hit=abs(in.y-PAYOUT_Y)<=18&&(abs(in.x-YES_X)<=50||abs(in.x-NO_X)<=50);
   if(hit)g->focus=in.x>160;
   if((k&ACCEPT)||hit)play_payout_accept(&g->payout,g->focus,g->now);
  }else if(v.continue_ready&&g->now-g->payout.confirm_tick>=90){
   if(!play_session_continue_double(g->session))failure(g,15);
   else beginBatch(g,false);
  }else if(g->mode?(v.confirmed&&v.no&&g->now-g->payout.confirm_tick>=90):age(g)>=42){
   if(!play_session_cash_out(g->session)){failure(g,16);break;}
   jump(g,PRIZE);g->latchMask=0;g->latchAt[0]=g->latchAt[1]=0;
   g->fx=PA_SFX_BRIEFCASE_MACHINE_FULL_1_71S_MACHINE_MOVE_START;
  }break;}
 case PRIZE:
  if(prizeInput(g,in)){
   jump(g,PRIZE_OPEN);g->fx=PA_SFX_OPEN_BRIEFCASE;
  }
  break;
 case PRIZE_OPEN:if(age(g)>=T_PRIZE)jump(g,ENDING);break;
 case ENDING:case ERROR_VIEW:break;
 }
 refreshView(g);
 updateLoose(g);counterTick(g,dt);
 planReaction(g);
}
