#pragma once
#include <sys/stat.h>
// One 16-byte record per slot. Alternate slots on each save so a torn write
// cannot invalidate the last confirmed settings. No names or session data.
#ifndef PROFILE_DIR
#define PROFILE_DIR "sdmc:/3ds/BuckshotRoulette"
#endif
static const char *const profilePaths[]={
 PROFILE_DIR "/preferences-a.bin",PROFILE_DIR "/preferences-b.bin"
};
typedef struct {
 uint32_t generation;
 unsigned saved;
 int slot;
} GameProfile;
// BRP1 originally left bits 16..20 clear, which selects English (index 0).
enum { PROFILE_LANG_SHIFT=16, PROFILE_LANG_MASK=31u<<PROFILE_LANG_SHIFT };
_Static_assert(LANG_COUNT>0&&LANG_COUNT<=32,"language index must fit BRP1");
static bool validSettings(unsigned settings){
 const unsigned allowed=31u|(LESSON_MASK<<8)|PROFILE_LANG_MASK;
 return !(settings&~allowed)&&(settings&15u)<=10&&
        ((settings&PROFILE_LANG_MASK)>>PROFILE_LANG_SHIFT)<LANG_COUNT;
}
static unsigned preferences(const Game *g){
 if((unsigned)g->language>=LANG_COUNT)return UINT32_MAX;
 return (unsigned)g->volume|(g->muted?16u:0u)|(g->lessons<<8)|
        ((unsigned)g->language<<PROFILE_LANG_SHIFT);
}
static uint32_t profileHash(const uint8_t data[16]){
 uint32_t hash=2166136261u;
 for(unsigned i=0;i<12;i++)hash=(hash^data[i])*16777619u;
 return hash;
}
static bool readRecord(int slot,uint32_t *generation,unsigned *settings){
 FILE *f=fopen(profilePaths[slot],"rb");
 if(!f)return false;
 uint8_t data[16];
 bool ok=fread(data,1,sizeof data,f)==sizeof data&&fgetc(f)==EOF&&!ferror(f);
 fclose(f);
 if(!ok||memcmp(data,"BRP1",4))return false;
 uint32_t checksum;
 memcpy(&checksum,data+12,4);
 if(checksum!=profileHash(data))return false;
 memcpy(generation,data+4,4);
 memcpy(settings,data+8,4);
 return validSettings(*settings);
}
static GameProfile loadProfile(Game *g){
 if((unsigned)g->language>=LANG_COUNT)g->language=0;
 GameProfile p={.saved=preferences(g),.slot=-1};
 for(int i=0;i<2;i++){
  uint32_t generation;unsigned settings;
  if(!readRecord(i,&generation,&settings))continue;
  if(p.slot>=0&&(int32_t)(generation-p.generation)<=0)continue;
  p=(GameProfile){generation,settings,i};
 }
 g->volume=p.saved&15u;g->muted=(p.saved&16u)!=0;
 g->lessons=(p.saved>>8)&LESSON_MASK;
 g->language=(p.saved&PROFILE_LANG_MASK)>>PROFILE_LANG_SHIFT;
 return p;
}
static bool saveSettings(GameProfile *p,unsigned settings){
 if(!validSettings(settings))return false;
 if(settings==p->saved)return true;
 int slot=p->slot==0?1:0;
 uint8_t data[16]={'B','R','P','1'};
 uint32_t next=p->generation+1;
 memcpy(data+4,&next,4);memcpy(data+8,&settings,4);
 uint32_t hash=profileHash(data);
 memcpy(data+12,&hash,4);
#ifdef __3DS__
 if(p->slot<0){
  mkdir("sdmc:/3ds",0777);
  mkdir(PROFILE_DIR,0777);
 }
#endif
 FILE *f=fopen(profilePaths[slot],"wb");
 if(!f)return false;
 bool ok=fwrite(data,1,sizeof data,f)==sizeof data;
 if(fclose(f)||!ok)return false;
 uint32_t check;unsigned actual;
 if(!readRecord(slot,&check,&actual)||check!=next||actual!=settings)return false;
 *p=(GameProfile){next,settings,slot};
 return true;
}
static bool saveProfile(GameProfile *p,const Game *g){
 return saveSettings(p,preferences(g));
}

// Only the worker touches the confirmed record until it has joined. The lock
// covers pending settings, never mkdir, SD writes or the verification read.
enum { PROFILE_QUEUE=8 };
typedef struct {
 GameProfile state;
 Thread thread;
 LightLock lock;
 CondVar ready;
 unsigned requested,head,count,queue[PROFILE_QUEUE];
 bool stopping;
} ProfileWriter;
static ProfileWriter profileWriter;
static void profileLoop(void *arg){
 ProfileWriter *w=arg;
 for(;;){
  LightLock_Lock(&w->lock);
  while(!w->count&&!w->stopping)CondVar_Wait(&w->ready,&w->lock);
  if(!w->count){LightLock_Unlock(&w->lock);return;}
  unsigned settings=w->queue[w->head];
  w->head=(w->head+1)%PROFILE_QUEUE;--w->count;
  LightLock_Unlock(&w->lock);
  // On failure the confirmed record is unchanged. Finish retries the latest.
  saveSettings(&w->state,settings);
 }
}
static void profileWriterStart(const GameProfile *p){
 ProfileWriter *w=&profileWriter;
 *w=(ProfileWriter){.state=*p,.requested=p->saved};
 LightLock_Init(&w->lock);CondVar_Init(&w->ready);
 w->thread=threadCreate(profileLoop,w,0x4000,0x34,0,false);
}
static void profileWriterUpdate(const Game *g){
 ProfileWriter *w=&profileWriter;
 unsigned settings=preferences(g);
 if(settings==w->requested)return;
 w->requested=settings;
 if(!w->thread){saveProfile(&w->state,g);return;}
 LightLock_Lock(&w->lock);
 // A burst of changes can supersede the oldest queued snapshot, never the
 // write in progress. Keep the newest snapshots even on a slow card.
 if(w->count==PROFILE_QUEUE){w->head=(w->head+1)%PROFILE_QUEUE;--w->count;}
 w->queue[(w->head+w->count)%PROFILE_QUEUE]=settings;
 if(!w->count++)CondVar_Signal(&w->ready);
 LightLock_Unlock(&w->lock);
}
static bool profileWriterFinish(const Game *g){
 ProfileWriter *w=&profileWriter;
 if(w->thread){
  profileWriterUpdate(g);
  LightLock_Lock(&w->lock);
  w->stopping=true;CondVar_Signal(&w->ready);
  LightLock_Unlock(&w->lock);
  if(threadJoin(w->thread,UINT64_MAX)!=0)return false;
  threadFree(w->thread);w->thread=NULL;
 }
 return saveProfile(&w->state,g);
}
