#include "game.h"
#include "touch_plan.h"
#include <assert.h>
static Game g;
static void tap(int x,int y){update(&g,(Input){0,x,y},10,42);}
static void keyInput(int k){update(&g,(Input){k,-1,-1},1,42);}
static void waitInput(int t){update(&g,(Input){0,-1,-1},t,27);}
static void tapSlot(int j){tap(slotCenter[0][j][0],slotCenter[0][j][1]);}
static void checkLower(Game *scene,bool visible){
 assert(!scene->paused&&lowerScene(scene)==visible);
 scene->paused=true;
 assert(!lowerScene(scene));
 scene->paused=false;
}
static void testLowerScene(void){
 // Check the camera independently of any original prompt composited on black.
 Game scene={.screen=MENU,.page=FRONT,.now=500};
 checkLower(&scene,true);
 scene.page=OPTIONS;checkLower(&scene,false);
 scene.page=CREDITS;scene.menuSince=scene.now-200;checkLower(&scene,false);
 scene.menuSince=scene.now;checkLower(&scene,true);
 scene.screen=FADE;scene.page=FRONT;checkLower(&scene,true);
 scene.screen=ENTRY;
 scene.entrance.origin=UINT32_MAX-9;
 for(unsigned phase=PLAY_ENTRANCE_OFF;phase<=PLAY_ENTRANCE_DONE;phase++){
  scene.entrance.phase=phase;
  scene.now=scene.entrance.origin+19;
  checkLower(&scene,phase==PLAY_ENTRANCE_CORRIDOR);
  scene.now++;
  checkLower(&scene,phase==PLAY_ENTRANCE_BATHROOM||phase==PLAY_ENTRANCE_CORRIDOR);
  scene.entrance.queued=PLAY_ENTRANCE_EXIT;checkLower(&scene,false);
  scene.entrance.queued=0;
  for(int i=1;i<=3;i++){scene.pillStage=i;checkLower(&scene,false);}
  scene.pillStage=0;
 }
 scene.screen=SIGN;
 for(unsigned phase=PLAY_WAIVER_OFF;phase<=PLAY_WAIVER_DONE;phase++){
  scene.waiver.phase=phase;
  checkLower(&scene,phase==PLAY_WAIVER_READY||phase==PLAY_WAIVER_EDIT);
 }
 scene.screen=GRANT;
 scene.delivery=WAIT_INTAKE;checkLower(&scene,true);
 scene.delivery=TAKING;checkLower(&scene,true);
 scene.delivery=HOLDING;checkLower(&scene,true);
 scene.delivery=PLACING;checkLower(&scene,true);
 scene.screen=CHOICE;scene.origin=UINT32_MAX-5;
 scene.startLens=sockets[S_HOME];
 scene.now=scene.origin;checkLower(&scene,true);
 scene.now+=PAN_TICKS-1;checkLower(&scene,true);
 scene.now++;checkLower(&scene,true);
 // When the previous shot has already arrived there is no transition.
 scene.startLens=sockets[S_ENEMY];scene.now=scene.origin;checkLower(&scene,true);
 scene.startLens.fov+=1;checkLower(&scene,true);
 scene.screen=LOAD;
 for(unsigned returning=0;returning<=1;returning++){
  scene.returning=returning!=0;
  for(unsigned index=0;index<=2;index++){
   scene.view.load_index=index;
   checkLower(&scene,!returning&&index!=0);
  }
 }
 scene.returning=false;
 scene.screen=CHECK_CUFF;
 for(int index=0;index<=1;index++){
  scene.view.load_index=index;
  scene.clearingCuffs=true;checkLower(&scene,index!=0);
  scene.clearingCuffs=false;checkLower(&scene,true);
 }
 scene.screen=PRIZE;
 scene.now=scene.origin+PRIZE_READY-1;checkLower(&scene,false);
 scene.now++;checkLower(&scene,true);
 static const Screen table[]={CASE_OPEN,CASE_CLOSE,COUNTER,PREVIEW,REVEAL,
  CLOSE_FLAP,LOADING,RAISE,AIM,THINK,ACT,CHECK_CUFF,DONOR};
 for(unsigned i=0;i<sizeof table/sizeof *table;i++){
  scene.screen=table[i];
  scene.now=scene.origin;checkLower(&scene,true);
  scene.now+=600;checkLower(&scene,true);
 }
 static const Screen passive[]={CLEAR_DECK,INDICATOR,SHOWDOWN,
  CONSOLE_SETUP,DEFEAT,RESCUE,HEAVEN,PAYOUT,PRIZE_OPEN,ENDING,ERROR_VIEW};
 for(unsigned i=0;i<sizeof passive/sizeof *passive;i++){
  scene.screen=passive[i];
  scene.now=scene.origin;checkLower(&scene,false);
  scene.now+=600;checkLower(&scene,false);
 }
}
static void testTableSlide(void){
 // The lower LCD starts one screen below its final position. Compare the
 // integer offsets to an independently sampled cubic smoothstep curve.
 static const uint32_t starts[]={1234u,UINT32_MAX-14u,UINT32_MAX};
 assert(TABLE_SLIDE_TICKS==30);
 for(unsigned i=0;i<sizeof starts/sizeof *starts;i++){
  Game scene={.origin=starts[i]};
  for(int from=MENU;from<=ERROR_VIEW;from++)for(int to=MENU;to<=ERROR_VIEW;to++){
   scene.previous=(Screen)from;scene.screen=(Screen)to;
   bool slides=(from==INDICATOR||from==CONSOLE_SETUP||from==CLEAR_DECK||from==CHECK_CUFF)&&(to==CASE_OPEN||to==COUNTER);
   unsigned last=240,step=0;
   for(unsigned t=0;t<=60;t++){
    scene.now=scene.origin+t;
    unsigned offset=tableSlide(&scene);
    if(!slides||t>30){assert(offset==0);continue;}
    double u=t/30.0;
    unsigned expected=(unsigned)(240.0*(1.0-u*u*(3.0-2.0*u))+.5);
    assert(offset==expected&&lowerScene(&scene));
    if(t==0)assert(offset==240);
    if(t==15)assert(offset==120);
    if(t==30)assert(offset==0);
    if(t){
     assert(offset<last);
     unsigned speed=last-offset;
     assert(speed>=1&&speed<=12);
     assert(t<=15?speed>=step:speed<=step);
     step=speed;
    }
    last=offset;
   }
   if(from==CHECK_CUFF){
    scene.view.load_index=1;scene.now=scene.origin;
    assert(!tableSlide(&scene));
    scene.view.load_index=0;
   }
   scene.now=scene.origin+UINT32_MAX;
   assert(tableSlide(&scene)==0);
  }
 }
}
static void testMenuLight(void){
 Game m={.screen=MENU,.now=UINT32_MAX-29};
 assert(menuFront(&m)&&menuVisibility(&m)==255&&menuWaterfallTime(&m)==m.now);
 m.page=OPTIONS;
 assert(!menuFront(&m)&&!lowerScene(&m)&&menuVisibility(&m)==255);
 m.page=CREDITS;m.menuSince=m.now;
 for(unsigned t=0;t<=7782;t++){
  m.now=m.menuSince+t;
  unsigned expected=t<102?((102-t)*255+51)/102:t<7494?0:t<7758?((t-7494)*255+132)/264:255;
  assert(!menuFront(&m)&&menuVisibility(&m)==expected&&lowerScene(&m)==(expected!=0));
  assert(menuWaterfallTime(&m)==m.now);
 }
 m.page=FRONT;m.screen=FADE;
 assert(play_menu_start_begin(&m.fade,0,UINT32_MAX-29,0));
 for(unsigned t=0;t<=60;t++){
  m.now=m.fade.start+t;
  assert(!menuFront(&m)&&menuWaterfallTime(&m)==m.fade.start);
  assert(menuLamps(&m)==(60-t)/60.f);
  assert(menuVisibility(&m)==(t<=54?255:((60-t)*255+3)/6));
  assert(play_menu_start_view(&m.fade,m.now).ready==(t==60));
 }
}
static void testOptions(void){
 // Independent projection of the four menu.scn Button rectangles, checked
 // exhaustively to catch holes, overlap and stale interactions in blank space.
 for(int y=0;y<240;y++)for(int x=0;x<320;x++){
  int expected=-1;
  if(x>=223&&x<256&&y>=86&&y<108)expected=0;
  if(x>=222&&x<257&&y>=115&&y<139)expected=1;
  if(x>=222&&x<257&&y>=143&&y<168)expected=2;
  if(x>=109&&x<216&&y>=200&&y<216)expected=3;
  if(x>=69&&x<251&&y>=14&&y<49)expected=OPTIONS_LANGUAGE;
  assert(optionHit((Input){0,x,y})==expected);
  assert(inMenuButton((Input){0,x,y},creditZone)==(x>=276&&x<319&&y>=226&&y<237));
 }
 tap(160,115);tap(90,140);tap(205,140);tap(133,192);
 assert(g.screen==MENU&&g.page==FRONT&&!g.quit);
 tap(160,140);assert(g.page==OPTIONS&&g.focus==VOLUME_UP);
 tap(138,124);tap(195,55);tap(240,112);tap(261,155);tap(310,210);
 assert(g.page==OPTIONS&&!g.muted&&g.focus==VOLUME_UP&&g.volume==10&&g.fx<0);
 tap(240,125);assert(g.volume==9);tap(240,95);assert(g.volume==10);
 tap(240,152);assert(g.muted);
 unsigned phase=vinylPhase(&g);
 waitInput(191);assert(vinylPhase(&g)==phase);
 tap(240,152);assert(!g.muted&&vinylPhase(&g)==phase);
 waitInput(1);assert(vinylPhase(&g)==(phase+1)%300);
 waitInput(299);assert(vinylPhase(&g)==phase);
 keyInput(LEFT);assert(g.focus==VOLUME_DOWN&&g.volume==9);
 keyInput(DOWN);assert(g.focus==MUSIC_TOGGLE);
 keyInput(RIGHT|ACCEPT);assert(g.focus==VOLUME_UP&&g.volume==10&&!g.muted);
 update(&g,(Input){LEFT|ACCEPT,240,155},1,42);
 assert(g.muted&&g.focus==MUSIC_TOGGLE&&g.volume==10);
 g.lessons=LESSON_MASK;
 tap(160,175);tap(160,186);tap(160,197);assert(g.lessons==LESSON_MASK);
 keyInput(ERASE);assert(!g.lessons&&g.fx==PA_SFX_BUTTON_PRESS3);
 assert(g.muted&&g.focus==MUSIC_TOGGLE&&g.volume==10&&g.page==OPTIONS);
 keyInput(ACCEPT);assert(!g.muted);
 for(int i=0;i<12;i++)keyInput(LEFT);
 assert(g.volume==0);
 for(int i=0;i<12;i++)keyInput(RIGHT);
 assert(g.volume==10);
 keyInput(UP);assert(g.focus==OPTIONS_LANGUAGE);
 keyInput(ACCEPT);assert(g.page==LANGUAGES&&g.focus==LANG_EN);
 keyInput(RIGHT);assert(g.focus==LANG_ZHS);
 keyInput(ACCEPT);assert(g.page==OPTIONS&&g.language==LANG_ZHS);
 tap(160,30);keyInput(DOWN);keyInput(BACK);assert(g.language==LANG_ZHS&&g.page==OPTIONS);
 for(int i=LANG_COUNT-1;i>=0;i--){
  tap(160,30);assert(g.page==LANGUAGES);
  tap(i>=LANG_ROWS?240:80,LANG_TOP+(i%LANG_ROWS)*LANG_DY+10);
  assert(g.language==i&&g.page==OPTIONS);
 }
 keyInput(UP);assert(g.focus==OPTIONS_BACK);
 keyInput(ACCEPT);assert(g.page==FRONT&&g.focus==1);
 keyInput(ACCEPT);assert(g.page==OPTIONS);
 tap(160,210);assert(g.page==FRONT&&g.focus==1);
 tap(160,166);assert(g.page==CREDITS);
 tap(160,100);tap(160,210);assert(g.page==CREDITS);
 tap(297,232);assert(g.page==FRONT&&g.focus==2);
 keyInput(ACCEPT);assert(g.page==CREDITS&&g.menuSince==g.now);
 waitInput(7781);assert(g.page==CREDITS);
 waitInput(1);assert(g.page==FRONT&&g.focus==2);
 keyInput(ACCEPT);keyInput(BACK);assert(g.page==FRONT&&g.focus==2);
}
static void testPause(void){
 tap(160,90);assert(g.screen==FADE&&g.fade.active);
 unsigned clock=g.now;
 keyInput(PAUSE|HELD_EXIT);assert(g.paused);
 update(&g,(Input){HELD_EXIT,-1,-1},119,0);
 assert(g.paused&&g.exitTicks==119&&g.now==clock);
 waitInput(1);assert(g.paused&&!g.exitTicks);
 keyInput(PAUSE|HELD_EXIT);assert(g.paused);
 waitInput(1);assert(!g.paused&&g.now==clock&&g.screen==FADE);
 keyInput(START);assert(g.paused);
 keyInput(START);assert(!g.paused);
 keyInput(START);keyInput(ACCEPT);assert(!g.paused);
 keyInput(START);tap(0,0);assert(!g.paused&&g.now==clock);
 // Start a fresh SELECT hold after pausing, including the first sampled tick.
 keyInput(START);keyInput(PAUSE|HELD_EXIT);
 update(&g,(Input){HELD_EXIT,-1,-1},118,0);
 assert(g.paused&&g.exitTicks==119);
 keyInput(HELD_EXIT);
 assert(g.screen==MENU&&g.page==FRONT&&!g.paused&&!g.fade.active&&!g.quit);
 tap(160,90);keyInput(PAUSE|HELD_EXIT);
 update(&g,(Input){HELD_EXIT,-1,-1},121,0);
 assert(g.screen==MENU&&!g.paused&&!g.fade.active&&!g.quit);
}
static void testEndScreens(void){
 const int buttons[]={UP,DOWN,RIGHT,LEFT,ACCEPT,BACK,START,PAUSE,ERASE,QUICK};
 for(unsigned i=0;i<sizeof buttons/sizeof *buttons;i++){
  jump(&g,ENDING);keyInput(HELD_EXIT);assert(g.screen==ENDING&&!g.exitingCar);
  keyInput(buttons[i]);assert(g.screen==ENDING&&g.exitingCar);waitInput(CAR_EXIT);assert(g.screen==MENU&&g.page==FRONT&&!g.paused&&!g.quit);
 }
 jump(&g,ENDING);tap(319,239);assert(g.exitingCar);waitInput(CAR_EXIT);assert(g.screen==MENU&&!g.quit);
 // Setup failures may have no live play session. Exiting must still work.
 for(int i=0;i<3;i++){
  Game fault={.screen=ERROR_VIEW,.err=1};
  update(&fault,(Input){0,-1,-1},2,42);assert(!fault.quit&&fault.err==1);
  Input close=i==2?(Input){0,0,0}:(Input){i?BACK:ACCEPT,-1,-1};
  update(&fault,close,2,42);assert(fault.quit&&!fault.paused);
 }
}
static void testPayout(void){
 // Isolate the pending question from the session's actual continue / cash out.
 for(int no=0;no<=1;no++){
  int x=no?NO_X:YES_X,other=no?YES_X:NO_X,y=PAYOUT_Y;
  Game q={.session=g.session,.screen=PAYOUT,.mode=1,.now=397};
  assert(play_payout_begin(&q.payout,true,0,100,200));
  update(&q,(Input){0,x,y},1,42);
  assert(!q.payout.confirmed&&!play_payout_view(&q.payout,q.now).input_ready);
  update(&q,(Input){0,x-51,y},1,42);
  assert(!q.payout.confirmed&&play_payout_view(&q.payout,q.now).input_ready);
  update(&q,(Input){0,x+51,y},1,42);assert(!q.payout.confirmed);
  update(&q,(Input){0,x,y-19},1,42);assert(!q.payout.confirmed);
  update(&q,(Input){0,x,y+19},1,42);assert(!q.payout.confirmed);
  update(&q,(Input){0,no?x+50:x-50,y+(no?18:-18)},1,42);
  assert(q.payout.confirmed&&q.payout.no==no&&q.focus==no);
  unsigned at=q.payout.confirm_tick;
  update(&q,(Input){ACCEPT|(no?UP:DOWN),other,y},1,42);
  assert(q.screen==PAYOUT&&q.focus==no&&q.payout.no==no&&q.payout.confirm_tick==at);
  assert(!play_payout_view(&q.payout,q.now).input_ready);
 }
}
static void testSelection(void){
 tapSlot(0);assert(g.focus==1&&g.touched==1&&g.screen==CHOICE);
 keyInput(RIGHT);keyInput(LEFT);assert(g.focus==1&&g.touched==-1);
 tapSlot(0);assert(g.screen==CHOICE&&g.touched==1);
 tap(10,230);assert(g.touched==-1);
 tapSlot(0);assert(g.screen==CHOICE);
 keyInput(BACK);assert(g.touched==-1);
 tap(160,90);assert(g.screen==CHOICE&&g.touched==0);
 keyInput(PAUSE);assert(g.paused&&g.touched==-1);
 tap(160,90);assert(!g.paused&&g.screen==CHOICE&&g.touched==-1);
 tap(160,90);assert(g.screen==CHOICE&&g.touched==0);
}
static void testPadFrames(void){
 PadMemory memory={0};
 Game scene={.screen=ENTRY,.now=UINT32_MAX-4,.origin=42};
 scene.entrance.phase=PLAY_ENTRANCE_BATHROOM;
 assert(padContent(&scene,true,true)==PAD_ROOM_PAIR);
 // Fade across the tick counter wrap, then hold until focus changes.
 unsigned last=0;
 for(int i=0;i<=PAD_FADE;i++,scene.now++){
  PadPlan p=planPad(&memory,&scene,PAD_ROOM_PAIR,true);
  assert(p.opacity>last&&!p.reuse);
  last=p.opacity;
 }
 assert(last==255&&planPad(&memory,&scene,PAD_ROOM_PAIR,true).reuse);
 scene.focus=1;
 assert(!planPad(&memory,&scene,PAD_ROOM_PAIR,true).reuse);
 assert(planPad(&memory,&scene,PAD_ROOM_PAIR,true).reuse);
 scene.noticeUntil=scene.now+5;
 assert(!planPad(&memory,&scene,PAD_ROOM_PAIR,true).reuse);
 scene.now+=5;
 assert(!planPad(&memory,&scene,PAD_ROOM_PAIR,true).reuse);
 assert(planPad(&memory,&scene,PAD_ROOM_PAIR,true).reuse);
 assert(!planPad(&memory,&scene,PAD_ROOM_PAIR,false).reuse);
 assert(!planPad(&memory,&scene,PAD_ROOM_PAIR,true).reuse);
 scene.paused=true;
 assert(padContent(&scene,false,false)==PAD_DARK);
 assert(!planPad(&memory,&scene,PAD_DARK,true).reuse);
 assert(planPad(&memory,&scene,PAD_DARK,true).reuse);
 scene.paused=false;
 scene.screen=SIGN;
 scene.waiver.phase=PLAY_WAIVER_EDIT;scene.waiver.length=1;
 scene.waiver.name[0]='a';scene.waiver.pickup_origin=scene.now;
 assert(!planPad(&memory,&scene,PAD_KEYS,true).reuse);
 scene.now+=PAD_FADE;
 assert(!planPad(&memory,&scene,PAD_KEYS,true).reuse);
 assert(planPad(&memory,&scene,PAD_KEYS,true).reuse);
 scene.waiver.name[0]='b';
 assert(!planPad(&memory,&scene,PAD_KEYS,true).reuse);
 scene.waiver.focus++;
 assert(!planPad(&memory,&scene,PAD_KEYS,true).reuse);
 scene.now+=SIGN_BLINK;
 assert(!planPad(&memory,&scene,PAD_KEYS,true).reuse);
 scene.origin++;
 assert(planPad(&memory,&scene,PAD_KEYS,true).opacity<255);
 for(int i=CASE_OPEN;i<=DONOR;i++){
  scene.screen=(Screen)i;
  assert(lowerScene(&scene)&&padContent(&scene,true,false)==PAD_LIVE);
  for(int k=0;k<30;k++,scene.now++)assert(!planPad(&memory,&scene,PAD_LIVE,true).reuse);
 }
 scene.screen=ACT;scene.resolved=true;
 scene.action.kind=PLAY_ACTION_SHOT;scene.action.target=GP_PLAYER;
 scene.event.shell=GP_LIVE;
 assert(lowerExposure(&scene,0,true)==1.f);
 scene.event.killed=true;
 assert(lowerExposure(&scene,0,true)==0.f);
}
int main(void){
 testPadFrames();
 for(int side=0;side<2;side++)for(int j=0;j<8;j++){
  int x=slotCenter[side][j][0],y=slotCenter[side][j][1];
  assert(slotAt((Input){0,x,y},side)==j);
  assert(slotAt((Input){0,x+17,y+22},side)==j);
  assert(slotAt((Input){0,x-17,y-22},side)==j);
 }
 // Compare every shared 256x192 / 320x240 pixel position to the DS hit-test.
 static uint32_t buf[220*1024/4];
 FILE *f=fopen("../NDS/nds_first_person_test/nitrofs_independent_layers_release/waiver.bin","rb");
 assert(f);size_t n=fread(buf,1,sizeof buf,f);fclose(f);
 assert(play_waiver_asset_validate((uint8_t*)buf,n));
 for(int y=0;y<192;y+=4)for(int x=0;x<256;x+=4){
  int key=play_waiver_touch_key((uint8_t*)buf,x,y);
  assert(machineKey(x*5/4,y*5/4)==(key==28?-1:key));
 }
 assert(machineKey(-1,-1)==-1 && machineKey(320,200)==-1);
 setup(&g,2);
 for(int i=0;i<28;i++)assert(machineKey(signKeys[i][0],signKeys[i][1])==i);
 testPayout();
 testEndScreens();
 testLowerScene();testTableSlide();testMenuLight();testOptions();
 testPause();
 tap(160,90);waitInput(20);assert(g.screen==FADE);
 waitInput(42);assert(g.screen==ENTRY && !g.mode);
 tap(160,45);tap(160,177);tap(160,112);
 assert(!g.entrance.queued && !g.pillStage&&lowerScene(&g));
 tap(entryPillX(),entryPillY());waitInput(129);tap(232,160);waitInput(124);assert(!g.mode&&!lowerScene(&g));
 waitInput(35);assert(lowerScene(&g));
 tap(entryPillX(),entryPillY());waitInput(129);tap(90,160);waitInput(124);assert(g.mode);
 waitInput(35);tap(entryDoorX(&g),entryDoorY(&g));waitInput(30);waitInput(301);
 tap(160,112);waitInput(33);waitInput(330);
 assert(g.screen==SIGN && !lowerScene(&g));
 tap(160,122);waitInput(PAN_TICKS);waitInput(T_WAIVER);
 assert(lowerScene(&g));
 keyInput(PAUSE);assert(g.paused&&!lowerScene(&g));
 keyInput(START);assert(!g.paused&&g.waiver.phase==PLAY_WAIVER_EDIT);
 tap(191,45);assert(!g.waiver.length&&g.noticeUntil>g.now);
 tap(138,46);tap(156,45);tap(191,45);assert(!strcmp(g.waiver.name,"a"));
 tap(188,74);waitInput(100);waitInput(146);assert(g.screen==INDICATOR&&!deckTime(&g));
 waitInput(48);assert(g.fx==PA_SFX_ROUND_INDICATOR_HUM);
 waitInput(48);assert(g.fx==PA_SFX_ROUND_BLINKER_WAVE);
 waitInput(120);assert(g.screen==CASE_OPEN&&g.fx==PA_SFX_ROUND_INDICATOR_SHUT_DOWN);
 assert(caseEnd(&g)==192);
 waitInput(48);assert(!deckTime(&g)&&g.fx==PA_SFX_BRIEFCASE_COMPARTMENT_SHOW);
 waitInput(48);assert(!deckTime(&g)&&g.fx==PA_SFX_MAIN_COMPARTMENT_SHOW_ITEMS);
 waitInput(27);assert(deckTime(&g)==27);
 waitInput(27);assert(deckTime(&g)==SHOW_TICKS);
 waitInput(42);
 assert(g.screen==GRANT&&lowerScene(&g));
 for(int i=0;g.screen==GRANT && i<8;i++){
  int item=g.grant.item;
  assert(g.delivery==WAIT_INTAKE&&lowerScene(&g));
  tapSlot(i);assert(g.delivery==WAIT_INTAKE);
  tap(160,120);tapSlot(i);assert(g.delivery==TAKING&&lowerScene(&g));waitInput(27);
  assert(g.delivery==HOLDING&&lowerScene(&g));
  if(i){tapSlot(0);assert(g.delivery==HOLDING);}
  tapSlot(i);assert(g.delivery==PLACING&&lowerScene(&g)&&!visibleStock(&g,0,i));
  tapSlot((i+1)%8);waitInput(27);assert(visibleStock(&g,0,i)==item);
 }
 assert(g.screen==CASE_CLOSE&&lowerScene(&g));waitInput(141);assert(g.screen==COUNTER&&lowerScene(&g));
 waitInput(114);waitInput(30);assert(g.screen==REVEAL&&trayLength(&g)==138);waitInput(138);
 assert(g.screen==CLOSE_FLAP);waitInput(12);assert(g.screen==LOADING);
 assert(closeAt(&g)==12&&trayOnScreen(&g)&&spokenHold(&g)==0);
 waitInput(6);assert(!trayOnScreen(&g));
 waitInput(returnHomeAt(&g)+PAN_TICKS);assert(g.screen==CHOICE&&age(&g)==0&&lowerScene(&g));
 // Keep the table visible during the pan while rejecting taps and buttons.
 tapSlot(0);assert(g.focus==0&&g.touched==-1&&lowerScene(&g));
 waitInput(PAN_TICKS-12);keyInput(RIGHT);
 assert(g.screen==CHOICE&&age(&g)==PAN_TICKS-1&&g.focus==0&&g.touched==-1&&lowerScene(&g));
 waitInput(1);testSelection();
 tap(160,90);assert(g.screen==RAISE);waitInput(43);
 tap(160,44);assert(g.screen==ACT && g.action.target==GP_DEALER);
 waitInput(165);assert(g.resolved);waitInput(480);
 assert(g.view.shots_fired==1);
 unsigned clock=g.now;
 update(&g,(Input){PAUSE,-1,-1},4,0);waitInput(60);assert(g.now==clock && g.paused);
 update(&g,(Input){BACK,-1,-1},1,0);assert(g.quit);
 play_session_destroy(g.session);
 puts("3072 DS sample points, 28 keys, 16 projected slots, 76800 option pixels, replay, credits, restart, delivery, confirmation, pause, payout, ending, error exit OK");
}
