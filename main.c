#include <3ds.h>
#include "scene.h"
#include "scene_draw.h"
#include "panel.h"
#include "touch_plan.h"
#include "sound.h"
#include "lighting.h"
#include "smoker.h"
#include "profile.h"
#include "performance_log.h"
#include "frame_clock.h"
#ifdef STEREO_TEST
#include "test/stress.h"
#endif
static Input poll(void){
 hidScanInput();
 u32 k=hidKeysDown();
 int keys=((k&KEY_UP)?UP:0)|((k&KEY_DOWN)?DOWN:0)|((k&KEY_LEFT)?LEFT:0)|
          ((k&KEY_RIGHT)?RIGHT:0)|((k&KEY_A)?ACCEPT:0)|((k&KEY_B)?BACK:0)|
          ((k&KEY_START)?START:0)|((k&KEY_X)?ERASE:0)|((k&KEY_SELECT)?PAUSE:0)|
          ((k&KEY_R)?QUICK:0);
 if(hidKeysHeld()&KEY_SELECT)keys|=HELD_EXIT;
 if(hidKeysHeld()&KEY_L)keys|=LOOK_HELD;
 if(k&KEY_Y)keys|=LAB_KEY;
 Input input={keys,-1,-1};
 if(k&KEY_TOUCH){touchPosition p;hidTouchRead(&p);input.x=p.px;input.y=p.py;}
 return input;
}
static bool scriptFrame(Game *game,unsigned dt,int flags){
 CameraLink *c=&cameraLink;
 int place=c->lab?BR_LAB:cameraPlace(game);
 flags=cameraFlags(c,game,flags);
 BrView v={0};
 if(!br_camera(place,flags,dt,&v)||!(v.zoom>=.999f&&v.zoom<=1.26f)||
    !(fabsf(v.dx)<=.051f&&fabsf(v.dy)<=.051f)||v.linear<0||v.linear>1||
    (c->lab&&(unsigned)v.room>1))return false;
 if(v.frames<=2||flags!=c->lastFlags||place!=c->lastPlace||
    (!game->paused&&(!(v.frames%15)||v.motion!=c->view.motion||v.zoom!=c->view.zoom))){
  char msg[180];
  int n=snprintf(msg,sizeof msg,"R24CAM place=%d flags=%d room=%d frame=%d zoom=%d x=%d y=%d linear=%d motion=%d free=%lu\n",
      place,flags,v.room,v.frames,(int)(v.zoom*1000+.5f),(int)(v.dx*100000),(int)(v.dy*100000),
      v.linear,v.motion,(unsigned long)(stream.worker?stream.budget-sceneBytes:linearSpaceFree()));
  if(n>0&&n<(int)sizeof msg)svcOutputDebugString(msg,n);
 }
 c->view=v;c->lastFlags=flags;c->lastPlace=place;
 return true;
}
// The form and car share a slot in the normal prefetch order. Lend its
// memory to the active cutscene during the blackout. Returning to the
// room releases the temporary assets before normal prefetch can resume.
static bool loadLossScene(Screen stage){
 finishRoom(true);
 for(int slot=BANK_CAR;slot<=BANK_FORM;slot++){
  if(!stream.ready[slot])continue;
  u32 before=linearSpaceFree();
  freeExtra(extras+slot);
  stream.released+=linearSpaceFree()-before;
  stream.ready[slot]=false;
 }
 u32 before=linearSpaceFree();
 if(!(stage==HEAVEN?initHeaven():prepareRescue()))return false;
 char line[96];
 int n=snprintf(line,sizeof line,"R26SCENE stage=%d added=%lu free=%lu\n",stage,
    (unsigned long)(before-linearSpaceFree()),(unsigned long)linearSpaceFree());
 if(n>0&&n<(int)sizeof line)svcOutputDebugString(line,n);
 return true;
}
static int systemLanguage(void){
 static const unsigned char systemLocales[]={LANG_JA,LANG_EN,LANG_FR,LANG_DE,LANG_IT,LANG_ES,
                                             LANG_ZHS,LANG_KO,LANG_EN,LANG_PT,LANG_RU,LANG_ZHT};
 u8 id=CFG_LANGUAGE_EN;
 if(R_SUCCEEDED(cfguInit())){
  if(R_FAILED(CFGU_GetSystemLanguage(&id)))id=CFG_LANGUAGE_EN;
  cfguExit();
 }
 return id<sizeof systemLocales?systemLocales[id]:LANG_EN;
}
static void run(void){
 Game g;setup(&g,(u32)svcGetSystemTick());
 g.language=systemLanguage();
 GameProfile profile=loadProfile(&g);
 profileWriterStart(&profile);
 audioStart();
 performanceLogStart();
 u64 sent=svcGetSystemTick();
 FrameClock clock=frameClockAt(sent);
 unsigned frame=0;bool stall=false,form=false;
 Screen temporary=MENU;
 Input pending={0,-1,-1};
 PadMemory pad={0};
 uint64_t previousHealth=0;
 unsigned padDraw[PAD_OFFER+1]={0},padHeld[PAD_OFFER+1]={0};
 while(aptMainLoop()){
  latchInput(&pending,poll());
  if(!C3D_FrameBegin(C3D_FRAME_NONBLOCK)){
   if(!stall && svcGetSystemTick()-sent>3ULL*SYSCLOCK_ARM11){stall=true;showFault(frame+100);}
   if(stall&&(pending.key&BACK))break;
   svcSleepThread(2000000);continue;
  }
  u64 now=svcGetSystemTick();
  performanceLogBegin(now);
  unsigned dt=frameAdvance(&clock,now);
  unsigned before=g.now;
  int cameraKeys;
  bool intercept=routeCamera(&cameraLink,&g,&pending,&cameraKeys);
  if(!intercept){
#ifdef STEREO_TEST
  (void)update;stressFrame(&g,frame);
#else
  update(&g,pending,dt,(unsigned)now);
#endif
  }else{g.fx=g.counterFx=-1;g.now+=dt;}
  if(!scriptFrame(&g,g.now-before,cameraKeys)){
   C3D_FrameEnd(0);showFault(13);
   while(aptMainLoop()){if(poll().key&(START|BACK))break;gspWaitForVBlank();}
   break;
  }
  pending=(Input){0,-1,-1};
  if(g.screen==ERROR_VIEW){showFault(1000+g.err);C3D_FrameEnd(0);break;}
  Game preview;
  const Game *draw=&g;
  if(cameraLink.lab){
   // Use the very same poses and texture banks as the live entrance.
   // Hold the bathroom rail still for side-by-side lens comparisons.
   preview=(Game){.screen=ENTRY,.session=g.session,.now=60};
   preview.entrance.phase=cameraLink.view.room?PLAY_ENTRANCE_CORRIDOR:PLAY_ENTRANCE_BATHROOM;
   draw=&preview;
  }
  if(g.screen==RESCUE&&age(&g)>=RESCUE_STAND){
   preview=g;preview.screen=ENTRY;preview.greeting=WELCOME_BACK;preview.mode=0;
   play_entrance_flow_begin(&preview.entrance,0,g.origin+RESCUE_STAND);
   draw=&preview;
  }
  int next=bankFor(draw);
  bool signing=g.screen==SIGN;
  bool heaven=g.screen==HEAVEN;
  Screen stage=heaven||draw->screen==RESCUE?draw->screen:MENU;
  if(activeBank!=next||signing!=form||stage!=temporary){
   if(temporary==HEAVEN)freeHeaven();
   if(temporary==RESCUE)freeRescue();
   if(!switchBank(next,signing)||(stage!=MENU&&!loadLossScene(stage))){
    C3D_FrameEnd(0);
    showFault(6+next);
    while(aptMainLoop()){if(poll().key&(START|BACK))break;gspWaitForVBlank();}
    break;
   }
   form=signing;temporary=stage;
   // SD reads are not time spent animating or making a gameplay choice.
   now=svcGetSystemTick();frameAfterLoad(&clock,now);
  }
  if(temporary==MENU)prefetchRooms(signing);
  audioTick(&g);
  if(draw->screen==ENTRY)entryLighting(draw,musicElapsedMs(&g));
  if(draw->screen==ENTRY)updateSmoker(draw);
  blinkLighting(draw);
  float exposure=sceneExposure(&g);
  if(activeBank==BANK_TABLE&&!signing&&g.screen!=DEFEAT)updateDisplay(&g);
  unsigned visibility=(g.screen==MENU||g.screen==FADE)?menuVisibility(&g):endingVisibility(draw);
  if(g.screen==RESCUE||g.screen==DEFEAT)visibility=lossVisibility(&g);
  float slider=stereoLevel(osGet3DSliderState());
  bool stereo=rightEye&&slider>0.f&&(activeBank!=BANK_MENU||heaven);
  float separation=stereo?stereoStrength(draw,slider)*(1.5f/200.f):0.f;
  if(draw->screen!=DEFEAT&&draw->screen!=RESCUE&&!heaven)preparePose(draw);
  topOverlay=0;
  for(int eye=0;eye<1+stereo;eye++){
   // Order the first colour resolve before any GX clear of the shared
   // offscreen target. The final targets are swapped as a pair at FrameEnd.
   if(eye)C3D_FrameSplit(frame<5?0:GX_CMDLIST_FLUSH);
   eyeSign=stereo?(eye?1:-1):0;
   eyeShift=eyeSign*separation;
   if(!visibility&&(g.screen==DEFEAT||g.screen==RESCUE)){
    C3D_RenderTarget *black=eye?rightEye:display;
    C3D_RenderTargetClear(black,C3D_CLEAR_ALL,0x000000ff,0);
    C3D_FrameDrawOn(black);
    continue;
   }
   scenePass(draw,false);
   bool material=eye?topOverlay==2:finishLayer(draw);
   if(eye&&material)compositeMode(true);
   gradePass(false,exposure,visibility,0);
   if(eye){if(topOverlay==1)compositeMode(false);}
   else if(!cameraLink.lab&&!material)upperPanel(&g);
  }
  eyeSign=0;eyeShift=0;
  bool allowTouchReuse=!cameraLink.lab&&dt<9;
#ifdef CONTACT_QA
  // The reference half of the capture suppresses contact shadows. Reset
  // the latch there, so the first frame with shadows redraws both LCDs.
  if(omitContacts)allowTouchReuse=false;
#endif
  bool sceneBelow=!cameraLink.lab&&lowerScene(&g);
  bool controlsBelow=!cameraLink.lab&&hasControls(&g);
  uint64_t health=sceneBelow?lowerHealthKey(&g):0;
  PadContent kind=padContent(&g,sceneBelow,controlsBelow);
  PadPlan plan=planPad(&pad,&g,kind,allowTouchReuse);
  float tableExposure=lowerExposure(&g,exposure,g.exposureKind==EXP_REVIVAL);
  bool holdTable=reuseTouchView(draw,allowTouchReuse&&previousHealth==health,tableExposure,visibility);
  previousHealth=health;
  if(plan.reuse||holdTable)padHeld[kind]++;
  else{
   padDraw[kind]++;
   if(sceneBelow){
    scenePass(&g,true);
    gradePass(true,tableExposure,(visibility*plan.opacity+127)/255,tableSlide(&g));
   }else{
    C3D_RenderTargetClear(touchTarget,C3D_CLEAR_ALL,0x000000ff,0);
    C3D_FrameDrawOn(touchTarget);
   }
   if(controlsBelow||health)lowerPanel(&g,plan.opacity,controlsBelow,health);
  }
  C3D_FrameEnd(frame<5?0:GX_CMDLIST_FLUSH);
  sent=svcGetSystemTick();stall=false;
  performanceLogFrame(sent,cameraLink.lab?255:(unsigned)g.screen,activeBank,stereo,slider);
#ifdef STEREO_TEST
  stressLog(frame,now,slider);
#endif
  profileWriterUpdate(&g);
  frame++;
  if(g.quit)break;
  u64 nap=frameSleepNs(&clock,svcGetSystemTick());
  if(nap>18000000){
   // Use idle time to catch short presses at the intermediate LCD refresh.
   svcSleepThread(nap-16666667);
   latchInput(&pending,poll());
   nap=frameSleepNs(&clock,svcGetSystemTick());
  }
  if(nap)svcSleepThread(nap);
 }
 for(int k=0;k<=PAD_OFFER;k++)if(padDraw[k]){
  char line[90];
  int n=snprintf(line,sizeof line,"R27PAD %d draw=%u held=%u\n",k,padDraw[k],padHeld[k]);
  if(n>0&&n<(int)sizeof line)svcOutputDebugString(line,n);
 }
 if(!profileWriterFinish(&g))svcOutputDebugString("R24 preferences unavailable",27);
 finishRoom(true);
 audioEnd();
 if(!performanceLogFinish())svcOutputDebugString("R24 perf write failed",21);
 play_session_destroy(g.session);
}
int br_game(void){
 bool gpu=C3D_Init(C3D_DEFAULT_CMDBUF_SIZE*2);
 DVLB_s *sh=gpu?DVLB_ParseFile((u32*)shaderBlob,sizeof shaderBlob):NULL;
 shaderProgram_s program={0};
 bool bound=sh && R_SUCCEEDED(shaderProgramInit(&program));
 bool ok=bound && R_SUCCEEDED(shaderProgramSetVsh(&program,&sh->DVLE[0]));
 int stage=1;
 if(ok){
  C3D_BindProgram(&program);
  uProj=shaderInstanceGetUniformLocation(program.vertexShader,"projection");
  uUnpack=shaderInstanceGetUniformLocation(program.vertexShader,"unpack");
  uShadow=shaderInstanceGetUniformLocation(program.vertexShader,"shadow");
  stage=2;ok=uShadow>=0&&uProj>=0 && uUnpack>=0 && prepareGeometry();

  if(ok){stage=4;ok=targets();}

 }
 if(ok)run();
 else {
  showFault(stage);
  while(aptMainLoop()){if(poll().key&(START|BACK))break;gspWaitForVBlank();}
 }
 if(gpu)C3D_Fini();
 if(contactAllocated)C3D_TexDelete(&contactMap);
 if(upperAllocated)C3D_TexDelete(&upperHud);
 if(hudAllocated)C3D_TexDelete(&hud);
 if(floorAllocated)C3D_TexDelete(&floorTex);
 if(initializedSurface)C3D_TexDelete(&surface);
 dropRooms();
 freeRescue();freeHeaven();
 if(quad)linearFree(quad);

 if(bound)shaderProgramFree(&program);
 if(sh)DVLB_Free(sh);
 return ok?0:1;
}
