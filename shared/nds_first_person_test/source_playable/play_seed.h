#ifndef PLAY_SEED_H
#define PLAY_SEED_H
#include <stdint.h>
/* Mix input timing only at the menu confirmation boundary. Regression builds
 * retain their explicit seed; gameplay RNG streams stay independent. */
static inline uint32_t play_seed_confirm(uint32_t base,uint32_t ticks,uint32_t timer,uint32_t scanline)
{
    uint32_t value=base^(ticks*UINT32_C(0x9e3779b9))^(timer<<16)^scanline;
    value^=value>>16;value*=UINT32_C(0x7feb352d);
    value^=value>>15;value*=UINT32_C(0x846ca68b);value^=value>>16;
    return value?value:UINT32_C(0x6d2b79f5);
}
#endif
