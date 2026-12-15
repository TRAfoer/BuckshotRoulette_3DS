#pragma once
#include <stdint.h>

// Hardware time is independent of the number of LCDs being drawn. Keep a
// 30 Hz deadline and integrate the game's 60 Hz clock separately. Carry the
// fractional cycle through both conversions, even on long play sessions.
typedef struct {
 uint64_t last,deadline;
 unsigned carry,fraction;
} FrameClock;

static inline FrameClock frameClockAt(uint64_t now){
 return (FrameClock){.last=now,.deadline=now,.fraction=SYSCLOCK_ARM11/2};
}

static inline unsigned frameAdvance(FrameClock *clock,uint64_t now){
 uint64_t elapsed=now-clock->last,late=now-clock->deadline;
 clock->last=now;
 // Absorb brief scheduler jitter. A slow frame starts a fresh cadence
 // instead of consuming the next frames' sleep budgets to catch up.
 if(late>SYSCLOCK_ARM11/300&&late<UINT64_MAX/2)clock->deadline=now;
 clock->carry+=SYSCLOCK_ARM11;
 clock->deadline+=clock->carry/30;
 clock->carry%=30;
 // Ignore an interrupted application. Smaller delays retain the game's
 // existing nine-tick upper bound. Neither can leave a backlog.
 if(elapsed>=9ULL*SYSCLOCK_ARM11/60){
  clock->fraction=SYSCLOCK_ARM11/2;
  return elapsed>=SYSCLOCK_ARM11?0:9;
 }
 uint64_t ticks=clock->fraction+elapsed*60;
 clock->fraction=ticks%SYSCLOCK_ARM11;
 return ticks/SYSCLOCK_ARM11;
}

static inline void frameAfterLoad(FrameClock *clock,uint64_t now){
 // The original simulation excludes time spent waiting for a cold bank.
 clock->deadline+=now-clock->last;
 clock->last=now;
}

static inline uint64_t frameSleepNs(const FrameClock *clock,uint64_t now){
 uint64_t left=clock->deadline-now;
 if(left>SYSCLOCK_ARM11/20)return 0; // Overdue, including unsigned wrap.
 return (left*1000000000ULL+SYSCLOCK_ARM11-1)/SYSCLOCK_ARM11;
}

static inline void latchInput(Input *pending,Input in){
 // Keep edges, including a tap released before the next GPU submission.
 // SELECT-to-exit and L zoom always follow the most recent held state.
 pending->key=(pending->key&~(HELD_EXIT|LOOK_HELD))|in.key;
 if(in.x>=0){pending->x=in.x;pending->y=in.y;}
}
