#pragma once
// One loader owns all new allocations until joined. Only the render thread
// selects buffers, evicts textures, or issues draws, after FrameBegin drained
// the last list. Shared maps are written once and never recopied.
static struct {
 Thread worker;
 bool ready[BANK_FORM+1],ok,serial;
 int slot;
 u32 budget,released,previous;
} stream;

static void dropRooms(void){
 freePerformance();
 for(int i=0;i<=BANK_FORM;i++){
  freeExtra(extras+i);
  stream.ready[i]=false;
 }
 for(int i=0;i<BANKS;i++){
  Room *r=rooms+i;
  if(r->vtx)linearFree(r->vtx);
  if(r->idx)linearFree(r->idx);
  free(r->rail);free(r->batch);
  *r=(Room){0};
 }
 for(int i=0;i<TEXTURES;i++)if(resident[i]){
  C3D_TexDelete(&images[i]);resident[i]=false;
 }
 activeBank=-1;
}
static bool readRoom(int slot){
 int bank=slot==BANK_FORM?BANK_TABLE:slot;
 if(bank<BANKS&&!rooms[bank].rail){
  const struct BankSpec *s=bankSpec+bank;
  Room *r=rooms+bank;
  FILE *f=fopen("romfs:/scenes.bin","rb");
  if(!f)return false;
  bool ok=geometry(f,s,r);
  fclose(f);
  if(!ok)return false;
  f=fopen("romfs:/textures.bin","rb");
  if(!f)return false;
  ok=readMaps(f,1u<<bank);
  fclose(f);
  if(!ok)return false;
  for(u32 i=0;i<s->batches;i++)if(!resident[r->batch[i].tex])return false;
  if(bank==BANK_TABLE&&(!loadItems()||!loadPerformance()))return false;
 }
 return loadExtra(slot);
}
static void readJob(void *unused){
 (void)unused;
 stream.ok=readRoom(stream.slot);
}
static void publishRoom(void){
 u32 available=linearSpaceFree();
 u32 current=stream.budget-available;
 u32 added=current+stream.released-sceneBytes;
 sceneBytes=current;
 if(current>peakBytes)peakBytes=current;
 stream.ready[stream.slot]=true;
 char report[144];
 int n=snprintf(report,sizeof report,"R24CACHE slot %d released %lu added %lu resident %lu peak %lu free %lu\n",
    stream.slot,(unsigned long)stream.released,(unsigned long)added,(unsigned long)current,
    (unsigned long)peakBytes,(unsigned long)available);
 svcOutputDebugString(report,n);
 stream.released=0;
}
static void finishRoom(bool wait){
 if(!stream.worker)return;
 // Kernel timeout is a positive status. Only zero means the loader
 // exited, so the renderer can publish its buffers and reclaim its stack.
 if(threadJoin(stream.worker,wait?U64_MAX:0)!=0)return;
 threadFree(stream.worker);
 stream.worker=NULL;
 if(stream.ok)publishRoom();
 else stream.serial=true; // Reclaim partial data at the next cold switch.
}
static void prefetchRooms(bool signing){
 finishRoom(false);
 if(stream.worker||stream.serial)return;
 // Title -> bathroom -> corridor -> signing -> closeups. After signing
 // the car takes the form's place. The two are never visible together.
 bool driving=activeBank==BANK_CAR||(activeBank==BANK_TABLE&&!signing);
 int special=driving?BANK_CAR:BANK_FORM;
 int order[]={BANK_BATH,BANK_APPROACH,special,BANK_TABLE};
 for(unsigned i=0;i<sizeof order/sizeof *order;i++){
  int slot=order[i];
  if(stream.ready[slot])continue;
  if(slot==special){
   int old=driving?BANK_FORM:BANK_CAR;
   if(stream.ready[old]){
    u32 before=linearSpaceFree();
    freeExtra(extras+old);
    stream.released=linearSpaceFree()-before;
    stream.ready[old]=false;
   }
  }
  stream.slot=slot;
  stream.worker=threadCreate(readJob,NULL,32*1024,0x36,0,false);
  if(!stream.worker)stream.serial=true;
  return;
 }
}
static bool switchBank(int next,bool signing){
 int slot=signing?BANK_FORM:next;
 u64 start=svcGetSystemTick();
 if(!stream.budget)stream.budget=linearSpaceFree();
 if(!stream.ready[slot]){
  // A skip, a slow SD card, or a cold boot can outrun prefetch.
  finishRoom(true);
  if(!stream.ready[slot]){
   if(stream.serial||!readRoom(slot)){
    // Failed allocations can leave partially constructed objects. No
    // references survive FrameBegin, so retry just this scene in isolation.
    stream.serial=true;
    dropRooms();
    stream.released=sceneBytes;
    if(!readRoom(slot))return false;
   }
   stream.slot=slot;
   publishRoom();
  }
 }
 if(next<BANKS){
  Room r=rooms[next];
  rail=r.rail;batch=r.batch;vtx=r.vtx;idx=r.idx;
 }
 extra=extras+slot;
 activeBank=next;
 char report[160];
 u32 freed=stream.previous>sceneBytes?stream.previous-sceneBytes:0;
 u32 added=sceneBytes+freed-stream.previous;
 stream.previous=sceneBytes;
 int len=snprintf(report,sizeof report,"R24BANK %d released %lu added %lu resident %lu peak %lu wait_us %lu\n",next,
    (unsigned long)freed,(unsigned long)added,(unsigned long)sceneBytes,(unsigned long)peakBytes,
    (unsigned long)((svcGetSystemTick()-start)*1000000ULL/SYSCLOCK_ARM11));
 svcOutputDebugString(report,len);
 return true;
}
