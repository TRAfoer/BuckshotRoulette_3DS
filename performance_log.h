#pragma once
#include <errno.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/stat.h>
#include <unistd.h>

// Optional diagnostic. The sole startup probe is a zero-length regular file.
// Nothing is created until orderly shutdown. The ring uses ordinary heap,
// never the scarce linear heap used by the renderer and the audio engine.
#ifndef PERF_LOG_DIR
#define PERF_LOG_DIR "sdmc:/3ds/BuckshotRoulette"
#endif
#ifndef PERF_LOG_FRAMES
#define PERF_LOG_FRAMES 16384u
#endif
typedef struct {
 uint32_t intervalUs,cpuUs,linearFree;
 int32_t gpuUs;
 uint16_t command,slider;
 uint8_t screen,bank,stereo,prefetch;
} PerfSample;
_Static_assert(sizeof(PerfSample)==24&&PERF_LOG_FRAMES>0,"performance log budget");
static struct {
 PerfSample *ring;
 unsigned frames,vramFree;
 uint64_t begin,sent;
} perfLog;

static void performanceLogStart(void){
 struct stat st;
 if(perfLog.ring||stat(PERF_LOG_DIR "/perf.flag",&st)||!S_ISREG(st.st_mode)||st.st_size)return;
 perfLog.ring=malloc(sizeof(PerfSample)*PERF_LOG_FRAMES);
 if(!perfLog.ring)return;
 perfLog.frames=0;
 perfLog.vramFree=vramSpaceFree(); // All render targets are fixed by now.
}
static void performanceLogBegin(uint64_t now){
 if(!perfLog.ring)return;
 perfLog.begin=now;
 // A successful FrameBegin drains the last queue. FrameEnd alone doesn't
 // guarantee its GPU time is available. Leave the last undrained frame at -1.
 if(perfLog.frames){
  float us=C3D_GetDrawingTime()*1000.f;
  PerfSample *previous=&perfLog.ring[(perfLog.frames-1)%PERF_LOG_FRAMES];
  if(us>=0&&us<2147483648.f)previous->gpuUs=(int32_t)(us+.5f);
 }
}
static uint32_t perfMicroseconds(uint64_t ticks){
 if(ticks>(uint64_t)UINT32_MAX*SYSCLOCK_ARM11/1000000)return UINT32_MAX;
 return (uint32_t)((ticks*1000000+SYSCLOCK_ARM11/2)/SYSCLOCK_ARM11);
}
static void performanceLogFrame(uint64_t sent,unsigned screen,int bank,bool stereo,float slider){
 if(!perfLog.ring)return;
 float command=C3D_GetCmdBufUsage()*1000.f;
 // Latest published free space. Never traverse libctru's allocator while
 // a prefetch thread is changing its free list.
 PerfSample *s=&perfLog.ring[perfLog.frames%PERF_LOG_FRAMES];
 *s=(PerfSample){
  .intervalUs=perfLog.frames?perfMicroseconds(sent-perfLog.sent):0,
  .cpuUs=perfMicroseconds(sent-perfLog.begin),.gpuUs=-1,
  .command=command>0?(command>=65535?65535:(unsigned)(command+.5f)):0,
  .slider=slider>0?(slider>=1?1000:(unsigned)(slider*1000.f+.5f)):0,
  .screen=screen,.bank=bank,.stereo=stereo,.prefetch=stream.worker!=NULL,
  .linearFree=stream.budget-sceneBytes
 };
 perfLog.sent=sent;perfLog.frames++;
}
static FILE *performanceLogFile(void){
 // O_EXCL maps to an exclusive CreateFile on the SD archive. Emulators
 // can repeat the same tick on successive launches, so retry collisions.
 for(unsigned i=0;i<100;i++){
  char path[sizeof PERF_LOG_DIR+40];
  snprintf(path,sizeof path,PERF_LOG_DIR "/perf-%08lx%08lx-%02u.csv",
      (unsigned long)(perfLog.sent>>32),(unsigned long)(uint32_t)perfLog.sent,i);
  int fd=open(path,O_WRONLY|O_CREAT|O_EXCL,0666);
  if(fd<0){if(errno==EEXIST)continue;return NULL;}
  FILE *out=fdopen(fd,"wb");
  if(!out){close(fd);remove(path);}
  return out;
 }
 return NULL;
}
static bool performanceLogFinish(void){
 if(!perfLog.ring)return true;
 bool ok=!perfLog.frames;
 FILE *out=perfLog.frames?performanceLogFile():NULL;
 if(out){
  char *buffer=malloc(16384);
  if(buffer)setvbuf(out,buffer,_IOFBF,16384);
  ok=fputs("frame,screen,bank,stereo,slider_permille,interval_us,cpu_us,gpu_us,cmd_permille,linear_free,vram_free,prefetch\n",out)>=0;
  unsigned first=perfLog.frames>PERF_LOG_FRAMES?perfLog.frames-PERF_LOG_FRAMES:0;
  for(unsigned i=first;ok&&i<perfLog.frames;i++){
   const PerfSample *s=&perfLog.ring[i%PERF_LOG_FRAMES];
   ok=fprintf(out,"%u,%u,%u,%u,%u,%lu,%lu,%ld,%u,%lu,%u,%u\n",i+1,
       s->screen,s->bank,s->stereo,s->slider,(unsigned long)s->intervalUs,
       (unsigned long)s->cpuUs,(long)s->gpuUs,s->command,
       (unsigned long)s->linearFree,perfLog.vramFree,s->prefetch)>=0;
  }
  if(ferror(out))ok=false;
  if(fclose(out))ok=false;
  free(buffer);
 }
 free(perfLog.ring);perfLog.ring=NULL;
 return ok;
}
