// Run the same writer loop on the host. Pause one real write so the game
// thread can keep publishing settings while storage is unavailable.
#include <stdatomic.h>
#include <time.h>
static void (*profileTask)(void *);
static bool denyThread;
static _Thread_local bool onWriter;
static atomic_bool blockWrite,writeEntered;
static unsigned failWrites,attempts;
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
typedef SRWLOCK LightLock;
typedef CONDITION_VARIABLE CondVar;
typedef HANDLE Thread;
#define LightLock_Init InitializeSRWLock
#define LightLock_Lock AcquireSRWLockExclusive
#define LightLock_Unlock ReleaseSRWLockExclusive
#define CondVar_Init InitializeConditionVariable
#define CondVar_Signal WakeConditionVariable
#define CondVar_Wait(c,l) assert(SleepConditionVariableSRW(c,l,INFINITE,0))
#define threadJoin(t,timeout) WaitForSingleObject(t,10000)
#define threadFree(t) assert(CloseHandle(t))
#define yieldHost() Sleep(1)
static DWORD WINAPI runWriter(void *arg)
#else
#include <pthread.h>
#include <sched.h>
typedef pthread_mutex_t LightLock;
typedef pthread_cond_t CondVar;
typedef pthread_t *Thread;
static pthread_t hostThread;
static LightLock *writerLock;
static CondVar *writerCond;
#define LightLock_Init(l) assert(!pthread_mutex_init(writerLock=(l),NULL))
#define LightLock_Lock(l) assert(!pthread_mutex_lock(l))
#define LightLock_Unlock(l) assert(!pthread_mutex_unlock(l))
#define CondVar_Init(c) assert(!pthread_cond_init(writerCond=(c),NULL))
#define CondVar_Signal(c) assert(!pthread_cond_signal(c))
#define CondVar_Wait(c,l) assert(!pthread_cond_wait(c,l))
#define threadJoin(t,timeout) pthread_join(*(t),NULL)
#define threadFree(t) assert(!pthread_mutex_destroy(writerLock)&&!pthread_cond_destroy(writerCond))
#define yieldHost() sched_yield()
static void *runWriter(void *arg)
#endif
{
 onWriter=true;profileTask(arg);return 0;
}
static Thread threadCreate(void (*task)(void*),void *arg,size_t stack,int priority,int core,bool detached){
 assert(stack>=8192&&priority>0x30&&priority<=0x3f&&core==0&&!detached);
 if(denyThread)return NULL;
 profileTask=task;
#ifdef _WIN32
 return CreateThread(NULL,0,runWriter,arg,0,NULL);
#else
 return pthread_create(&hostThread,NULL,runWriter,arg)?NULL:&hostThread;
#endif
}
static FILE *profileOpen(const char *path,const char *mode){
 if(*mode=='w'){
  attempts++;
  if(blockWrite){
   assert(onWriter);writeEntered=true;
   time_t start=time(NULL);
   while(blockWrite){assert(time(NULL)-start<5);yieldHost();}
  }
  if(failWrites){--failWrites;return NULL;}
 }
 return fopen(path,mode);
}
