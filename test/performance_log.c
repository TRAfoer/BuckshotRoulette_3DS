#define _POSIX_C_SOURCE 200809L
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#ifdef _WIN32
#include <direct.h>
#endif

#define PERF_LOG_DIR "intermediate/perf-host"
#define PERF_LOG_FRAMES 3
#define SYSCLOCK_ARM11 1000000u
static struct {unsigned budget;void *worker;} stream={15000000,NULL};
static unsigned sceneBytes=14000000,drawReads,commandReads,vramReads;
static float gpuMs,usage;
static bool denyAlloc;
static float C3D_GetDrawingTime(void){drawReads++;return gpuMs;}
static float C3D_GetCmdBufUsage(void){commandReads++;return usage;}
static unsigned vramSpaceFree(void){vramReads++;return 1729536;}
static void *testAlloc(size_t n){return denyAlloc?NULL:malloc(n);}
#define malloc testAlloc
#include "performance_log.h"
#undef malloc

#define FLAG PERF_LOG_DIR "/perf.flag"
#define FIRST PERF_LOG_DIR "/perf-0000000000002ee0-00.csv"
#define NEXT PERF_LOG_DIR "/perf-0000000000002ee0-01.csv"
static void tryOff(void){
 performanceLogStart();
 performanceLogBegin(9000);performanceLogFrame(12000,0,3,false,0);
 performanceLogFinish();
 assert(!drawReads&&!commandReads&&!vramReads);
}
static void fixture(void){
 performanceLogStart();
 usage=.25f;
 performanceLogBegin(UINT64_MAX-5999);
 performanceLogFrame(UINT64_MAX-4999,6,2,false,.125f);
 gpuMs=11.125f;usage=.875f;stream.worker=&stream;
 performanceLogBegin(10000);performanceLogFrame(12000,255,0,true,1.1f);
 stream.worker=NULL;
}
static void header(FILE *f){
 char line[256];
 assert(fgets(line,sizeof line,f));
 assert(!strcmp(line,"frame,screen,bank,stereo,slider_permille,interval_us,cpu_us,gpu_us,cmd_permille,linear_free,vram_free,prefetch\n"));
}
static void expect(FILE *f,const char *row){
 char line[256];assert(fgets(line,sizeof line,f)&&!strcmp(line,row));
}
static void expectEnd(FILE *f){assert(fgetc(f)==EOF&&!ferror(f)&&!fclose(f));}
int main(void){
 // Reserve a fresh test directory. Never touch the user's capture files.
#ifdef _WIN32
 assert(_mkdir(PERF_LOG_DIR)==0);
#else
 assert(mkdir(PERF_LOG_DIR,0700)==0);
#endif
 tryOff();
 FILE *f=fopen(FLAG,"wb");assert(f);fputc('x',f);assert(!fclose(f));tryOff();
 f=fopen(FLAG,"wb");assert(f&&!fclose(f));
 denyAlloc=true;tryOff();denyAlloc=false;
 performanceLogStart();performanceLogFinish();
 fixture();
 assert(!fopen(FIRST,"rb")); // No SD write during play.
 performanceLogFinish();performanceLogFinish();
 assert(commandReads==2&&drawReads==1&&vramReads==2);
 // The same last tick (counter restart) must never truncate a capture.
 fixture();performanceLogFinish();
 const char *files[]={FIRST,NEXT};
 for(unsigned i=0;i<2;i++){
  f=fopen(files[i],"r");assert(f);header(f);
  expect(f,"1,6,2,0,125,0,1000,11125,250,1000000,1729536,0\n");
  expect(f,"2,255,0,1,1000,17000,2000,-1,875,1000000,1729536,1\n");
  expectEnd(f);assert(!remove(files[i]));
 }
 // The ring keeps the newest frames in order and retains their original IDs.
 performanceLogStart();
 for(unsigned i=1;i<=12;i++){
  gpuMs=(float)(i-1);usage=1.125f;
  performanceLogBegin(i*1000-500);performanceLogFrame(i*1000,3,2,false,-1);
 }
 performanceLogFinish();
 f=fopen(FIRST,"r");assert(f);header(f);
 expect(f,"10,3,2,0,0,1000,500,10000,1125,1000000,1729536,0\n");
 expect(f,"11,3,2,0,0,1000,500,11000,1125,1000000,1729536,0\n");
 expect(f,"12,3,2,0,0,1000,500,-1,1125,1000000,1729536,0\n");
 expectEnd(f);assert(!remove(FIRST));assert(!remove(FLAG));
#ifdef _WIN32
 assert(!_rmdir(PERF_LOG_DIR));
#else
 assert(!rmdir(PERF_LOG_DIR));
#endif
 puts("performance log: opt-in, OOM, counters, GPU association, rollover and collision passed");
 return 0;
}
