#include "game.h"
#include "loss_setup.h"
#include <assert.h>
#define PROFILE_DIR "intermediate"
#include "profile_threads.h"
#define fopen profileOpen
#include "profile.h"
#undef fopen

static void holdFirstWrite(Game *g,int volume){
 writeEntered=false;blockWrite=true;
 g->volume=volume;profileWriterUpdate(g);
 time_t start=time(NULL);
 while(!writeEntered){assert(time(NULL)-start<5);yieldHost();}
}
static void testProfileWriter(void){
 attempts=0;
 Game g={.volume=10},check={0};
 GameProfile p=loadProfile(&g);
 assert(p.slot<0);
 profileWriterStart(&p);
 profileWriterUpdate(&g);
 holdFirstWrite(&g,9);
 g.muted=true;g.language=LANG_COUNT-1;profileWriterUpdate(&g);
 blockWrite=false;
 assert(profileWriterFinish(&g)&&attempts==2);
 uint32_t generation;unsigned saved;
 assert(readRecord(0,&generation,&saved)&&generation==1&&saved==9);
 assert(readRecord(1,&generation,&saved)&&generation==2&&saved==(9|16|((LANG_COUNT-1u)<<16)));
 p=loadProfile(&check);assert(p.saved==preferences(&g)&&check.language==g.language&&!check.lessons);

 // Reverting to the previously saved value mid-write must still enqueue it.
 profileWriterStart(&p);holdFirstWrite(&g,7);
 g.volume=9;profileWriterUpdate(&g);blockWrite=false;
 assert(profileWriterFinish(&g)&&attempts==4);
 p=loadProfile(&check);assert(p.saved==preferences(&g));
 profileWriterStart(&p);assert(profileWriterFinish(&g)&&attempts==4);

 // Force a queue overflow with the first request in flight. An unsubmitted
 // last-frame change must also reach the SD before shutdown returns.
 profileWriterStart(&p);
 holdFirstWrite(&g,8);
 for(int i=0;i<1000;i++){g.volume=i%11;profileWriterUpdate(&g);}
 unsigned previous=preferences(&g);
 g.lessons=READ_FIRST;blockWrite=false;
 assert(profileWriterFinish(&g));
 p=loadProfile(&check);assert(p.saved==preferences(&g));
 assert(readRecord(1-p.slot,&generation,&saved)&&generation==p.generation-1&&saved==previous);

 // A failed write is retried on exit. Permanent failures leave the previous
 // committed record intact. Worker creation failure uses the synchronous path.
 profileWriterStart(&p);failWrites=1;g.volume=7;
 profileWriterUpdate(&g);assert(profileWriterFinish(&g));
 p=loadProfile(&check);assert(p.saved==preferences(&g));
 profileWriterStart(&p);failWrites=10;g.volume=6;
 profileWriterUpdate(&g);assert(!profileWriterFinish(&g));
 assert(loadProfile(&check).saved==p.saved);
 failWrites=0;denyThread=true;profileWriterStart(&p);
 profileWriterUpdate(&g);assert(loadProfile(&check).saved==preferences(&g));
 assert(profileWriterFinish(&g));denyThread=false;
 for(int i=0;i<2;i++)assert(remove(profilePaths[i])==0);
}

static void advance(Game *g,unsigned t){
 update(g,(Input){0,-1,-1},t,321);
 assert(g->screen!=ERROR_VIEW);
}
static void testProfile(void){
 for(int i=0;i<2;i++)remove(profilePaths[i]);
 Game g={.volume=10};
 GameProfile p=loadProfile(&g);
 assert(p.slot<0&&g.volume==10&&!g.muted&&!g.lessons&&!g.language);
 assert(saveProfile(&p,&g)&&p.slot<0);
 g.volume=9;g.lessons=READ_FIRST;
 assert(saveProfile(&p,&g)&&p.slot==0);
 g.muted=true;g.volume=4;g.lessons=LESSON_MASK;
 assert(saveProfile(&p,&g)&&p.slot==1&&p.generation==2);
 assert(saveProfile(&p,&g)&&p.generation==2);
 Game next={.volume=10};
 GameProfile second=loadProfile(&next);
 assert(second.slot==1&&next.volume==4&&next.muted&&next.lessons==LESSON_MASK);
 // Simulate a torn write and corrupt every byte of the newest record.
 uint8_t data[16];FILE *f=fopen(profilePaths[1],"rb");assert(f);
 assert(fread(data,1,16,f)==16);fclose(f);
 for(int i=0;i<32;i++){
  f=fopen(profilePaths[1],"wb");assert(f);
  size_t n=i<16?(size_t)i:16;
  if(i>=16)data[i-16]^=1;
  assert(fwrite(data,1,n,f)==n);fclose(f);
  if(i>=16)data[i-16]^=1;
  Game check={0};
  assert(loadProfile(&check).slot==0&&check.volume==9&&!check.muted&&check.lessons==READ_FIRST);
 }
 // An invalid volume must fail even with an intact checksum.
 data[8]=15;uint32_t hash=profileHash(data);memcpy(data+12,&hash,4);
 f=fopen(profilePaths[1],"wb");assert(f&&fwrite(data,1,16,f)==16);fclose(f);
 assert(loadProfile(&next).slot==0);
 for(int i=0;i<2;i++)assert(remove(profilePaths[i])==0);
 p=(GameProfile){.slot=-1,.generation=UINT32_MAX-1};
 assert(saveProfile(&p,&g)&&p.generation==UINT32_MAX);
 g.lessons=0;
 assert(saveProfile(&p,&g)&&p.generation==0);
 assert(loadProfile(&next).slot==1&&!next.lessons);
 for(int i=0;i<2;i++)assert(remove(profilePaths[i])==0);
}
static void testLanguageProfile(void){
 // No record: respect a valid language supplied by the system.
 Game g={.volume=10,.language=LANG_COUNT-1};
 GameProfile p=loadProfile(&g);
 assert(p.slot<0&&g.language==LANG_COUNT-1&&saveProfile(&p,&g)&&p.slot<0);
 g.language=-1;assert(loadProfile(&g).slot<0&&!g.language);
 // An independent pre-language BRP1 record: generation 41, volume 4,
 // muted, every normal lesson read. It overrides the system default.
 uint8_t data[16]={'B','R','P','1',41,0,0,0,0x14,0x7f,0,0,0x7e,0xc7,0x13,0x2a};
 FILE *f=fopen(profilePaths[0],"wb");
 assert(f&&fwrite(data,1,16,f)==16&&!fclose(f));
 g.language=LANG_COUNT-1;p=loadProfile(&g);
 assert(p.slot==0&&p.generation==41&&p.saved==0x7f14);
 assert(!g.language&&g.volume==4&&g.muted&&g.lessons==LESSON_MASK);
 assert(saveProfile(&p,&g)&&p.generation==41);
 // A newer record with a valid checksum must not smuggle in a reserved
 // flag or an out-of-range language. Keep the last confirmed slot intact.
 unsigned invalid[]={LANG_COUNT<<16,31u<<16,1u<<5,1u<<7,1u<<15,1u<<21,1u<<31};
 data[4]=42;
 for(unsigned i=0;i<sizeof invalid/sizeof *invalid;i++){
  unsigned bits=p.saved|invalid[i];
  memcpy(data+8,&bits,4);
  uint32_t hash=profileHash(data);memcpy(data+12,&hash,4);
  f=fopen(profilePaths[1],"wb");assert(f&&fwrite(data,1,16,f)==16&&!fclose(f));
  assert(loadProfile(&g).slot==0&&!g.language&&g.lessons==LESSON_MASK);
  assert(!saveSettings(&p,bits)&&p.generation==41);
 }
 // Change only the language, ending back at English.
 for(unsigned i=1;i<=LANG_COUNT;i++){
  g.language=i%LANG_COUNT;
  assert(saveProfile(&p,&g)&&p.generation==41+i);
  Game check={0};GameProfile saved=loadProfile(&check);
  assert(saved.slot==p.slot&&saved.saved==(0x7f14u|((unsigned)g.language<<16)));
  assert(check.language==g.language&&check.lessons==LESSON_MASK&&check.muted&&check.volume==4);
 }
 g.language=LANG_COUNT;assert(!saveProfile(&p,&g));
 g.language=-1;assert(!saveProfile(&p,&g));
 for(int i=0;i<2;i++)assert(remove(profilePaths[i])==0);
}
static void testReread(void){
 Game g;setup(&g,1);
 g.lessons=READ_FIRST;enter(&g,1);
 assert(g.readLines==2&&!g.itemsRead&&!g.gridShown&&!g.drillRead);
 g.mode=1;enter(&g,2);
 assert(g.readLines==3&&g.itemsRead&&g.gridShown&&g.drillRead&&g.lessons==READ_FIRST);
 g.mode=0;g.lessons=LESSON_MASK;enter(&g,3);
 assert(g.readLines==3&&g.itemsRead&&g.gridShown&&g.drillRead&&!g.gridFlashing);
 g.view.major_round=2;
 g.screen=SHOWDOWN;g.startLens=sockets[S_HEALTH];
 assert(showdownEnd(&g)==216&&caseEnd(&g)==192&&spokenHold(&g)==0);
 g.now=g.origin+36;
 Speech s=speechAt(&g);
 assert(s.low&&!s.wide&&s.shown==1&&!strcmp(s.text,UI_BETTER_NOT));
 g.now=g.origin+216;assert(!speechAt(&g).shown);
 g.lessons=0;enter(&g,4);g.view.major_round=2;g.screen=SHOWDOWN;
 assert(showdownEnd(&g)==804&&g.readLines==1);
 g.now=g.origin+36;assert(speechAt(&g).wide);
 g.now=g.origin+516;assert(!strcmp(speechAt(&g).text,UI_FINAL_SHOW3));
 // Signature advances one letter cue per punch and shuts down once.
 play_waiver_begin(&g.waiver,g.now);jump(&g,SIGN);
 g.waiver.phase=PLAY_WAIVER_EDIT;
 strcpy(g.waiver.name,"abcdef");g.waiver.length=6;
 update(&g,(Input){START,-1,-1},1,7);
 assert(g.fx==PA_SFX_SIGNATURE_MACHINE_KEY_PRESS);
 unsigned letters=0,off=0;
 for(int i=0;i<120;i++){
  advance(&g,1);
  letters+=g.fx==PA_SFX_SIGNATURE_MACHINE_LETTER_PUNCH;
  off+=g.fx==PA_SFX_SIGNATURE_MACHINE_SHUTDOWN1;
 }
 assert(letters==6&&off==1&&g.waiver.printed==6);
 play_session_destroy(g.session);
}
static void testFirstVisit(void){
 for(unsigned accepted=0;accepted<2;accepted++){
  Game g;setup(&g,19);enter(&g,5);advance(&g,20);
  update(&g,(Input){0,entryPillX(),entryPillY()},1,3);
  assert(g.pillStage==1);
  advance(&g,96);
  update(&g,(Input){0,accepted?90:232,160},1,3);
  advance(&g,BOTTLE_RESET-1);assert(g.pillStage==2&&!g.mode);
  advance(&g,1);assert(g.pillStage==3&&!!g.mode==accepted);
  advance(&g,BOTTLE_ENABLE);assert(pillsAvailable(&g)==!accepted);
  assert(!g.lessons&&g.readLines==(accepted?3u:1u));
  assert(g.itemsRead==accepted&&g.gridShown==accepted&&g.drillRead==accepted);
  update(&g,(Input){0,entryDoorX(&g),entryDoorY(&g)},1,3);
  assert(g.entrance.phase==PLAY_ENTRANCE_EXIT);
  for(unsigned tex=0;tex<74;tex++)
   assert(hideSmoker(&g,tex)==(accepted&&(tex==18||tex==47)));
  advance(&g,300);
  assert(g.entrance.phase==PLAY_ENTRANCE_CORRIDOR&&hideSmoker(&g,18)==accepted);
  update(&g,(Input){0,BACKROOM_X,BACKROOM_Y},1,3);
  assert(g.entrance.phase==PLAY_ENTRANCE_ENTER&&hideSmoker(&g,47)==accepted);
  advance(&g,330);
  assert(g.screen==SIGN&&!hideSmoker(&g,18));
  advance(&g,WAIVER_TALK-1);assert(!speechAt(&g).shown);
  advance(&g,1);assert(!strcmp(speechAt(&g).text,UI_WAIVER));
  advance(&g,WAIVER_MOVE-WAIVER_TALK);assert(!speechAt(&g).shown);
  advance(&g,PAN_TICKS);assert(g.waiver.phase==PLAY_WAIVER_READY);
  play_session_destroy(g.session);
 }
}
static void testReturningPlayer(void){
 Game g;setup(&g,19);enter(&g,5);
 assert(seekImpact(&g,2,0,0,DEALER_END));
 strcpy(g.name,"LIN");
 g.lessons=READ_FIRST|READ_SECOND|READ_GRID|READ_ITEMS;
 advance(&g,impact(&g)-age(&g));advance(&g,LOSS_BLACK);
 assert(g.screen==RESCUE);advance(&g,RESCUE_READY);
 assert(g.screen==ENTRY&&g.entrance.phase==PLAY_ENTRANCE_BATHROOM);
 assert(!strcmp(g.name,"LIN")&&!g.mode&&g.readLines==3&&g.gridShown&&g.itemsRead);
 advance(&g,20);
 assert(lowerScene(&g));
 update(&g,(Input){0,entryPillX(),entryPillY()},1,3);
 assert(!g.pillStage&&!g.focus);
 g.entrance.phase=PLAY_ENTRANCE_DONE;
 advance(&g,1);advance(&g,WAIVER_TALK);
 assert(g.screen==SIGN&&!speechAt(&g).low&&!strcmp(speechAt(&g).text,UI_WELCOME));
 advance(&g,WAIVER_MOVE-WAIVER_TALK+PAN_TICKS);
 assert(g.screen==INDICATOR&&!strcmp(g.name,"LIN"));
 assert(seekImpact(&g,1,0,2,DEALER_END));
 strcpy(g.name,"LIN");
 advance(&g,impact(&g)-age(&g));advance(&g,LOSS_BLACK);
 assert(g.screen==HEAVEN);
 update(&g,(Input){ACCEPT,-1,-1},HEAVEN_DOOR,11);
 update(&g,(Input){ACCEPT,-1,-1},HEAVEN_CHOICE,11);
 advance(&g,HEAVEN_DONE);
 assert(g.greeting==FINAL_RETURN&&!pillsAvailable(&g));
 g.entrance.phase=PLAY_ENTRANCE_DONE;
 advance(&g,1);advance(&g,WAIVER_TALK);
 assert(speechAt(&g).low&&!strcmp(speechAt(&g).text,"..."));
 advance(&g,WAIVER_MOVE-WAIVER_TALK+PAN_TICKS);
 assert(g.screen==INDICATOR&&!strcmp(g.name,"LIN"));
 g.mode=1;jump(&g,DEFEAT);advance(&g,130);
 assert(g.screen==ENTRY&&!g.mode&&!g.name[0]);
 advance(&g,20);
 update(&g,(Input){0,entryPillX(),entryPillY()},1,3);
 assert(g.pillStage==1);
 play_session_destroy(g.session);
}
static void testConsole(void){
 Game g={.screen=CONSOLE_SETUP,.startLens=sockets[S_ENEMY]};
 g.view.major_round=2;
 const int events[]={36,252,366,371,377,382,388,453,483};
 const int sounds[]={49,46,47,47,47,47,47,45,44};
 const int socketsAt[]={S_ENEMY,S_RIG,S_CONSOLE,S_RIG,S_INSERT,S_HOME};
 const unsigned at[]={0,36,288,453,555,663};
 for(int i=0;i<6;i++){
  g.now=at[i];Lens l=gameplayLens(&g);
  assert(!memcmp(&l,sockets+socketsAt[i],sizeof l));
 }
 for(int dt=1;dt<=9;dt++)for(int t=0;t<=663;t++){
  int expected=-1;
  for(int j=0;j<9;j++)if(t>=events[j]&&t-dt<events[j])expected=sounds[j];
  assert(consoleCue(t,dt)==expected);
 }
 g.mode=1;assert(!consoleActive(&g));
 g.mode=0;g.screen=GRANT;assert(!consoleActive(&g));
 g.consoleReady=true;assert(consoleActive(&g));
 g.view.major_round=1;assert(!consoleActive(&g));
}
static void testPrizeTouch(void){
 Game g={.screen=PRIZE,.now=PRIZE_READY-1};
 Input left={0,91,190},right={0,225,190},lid={0,160,146},outside={0,270,140};
 assert(!prizeInput(&g,left)&&!g.latchMask);
 ++g.now;
 assert(!prizeInput(&g,lid)&&!prizeInput(&g,outside)&&!g.latchMask);
 assert(!prizeInput(&g,left)&&g.latchMask==1&&g.focus==1);
 g.now+=5;
 assert(!prizeInput(&g,left)&&g.latchMask==1&&g.latchAt[0]==PRIZE_READY);
 assert(!prizeInput(&g,right)&&g.latchMask==3);
 g.now+=17;assert(!prizeInput(&g,lid));
 ++g.now;
 assert(!prizeInput(&g,outside)&&!prizeInput(&g,right)&&prizeInput(&g,lid));
}
int main(void){
 testFirstVisit();testReturningPlayer();testProfile();testLanguageProfile();testProfileWriter();testReread();testConsole();testPrizeTouch();
 puts("BRP1 legacy settings, language round trips and invalid language fallback OK");
 puts("Both first greetings, smoker visibility, retry names and return dialogue OK");
 puts("Asynchronous profile, fallback, rereads, six print cues, five pans, nine console cues and two touch latches OK");
}
