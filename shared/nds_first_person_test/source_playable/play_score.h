#ifndef PLAY_SCORE_H
#define PLAY_SCORE_H
#include <stdint.h>

/* The port's presentation clock is measured in nominal60Hz VBlanks. */
static inline uint64_t play_score_initial(uint64_t elapsed_ticks)
{
    if (elapsed_ticks >= UINT64_C(63000)) return 10;
    const uint64_t deduction = elapsed_ticks * 40000u / 36000u;
    const uint64_t result = 70000u - deduction;
    return result < 10 ? 10 : result;
}

static inline uint64_t play_score_double(uint64_t score)
{
    return score > (uint64_t)INT64_MAX / 2u ? (uint64_t)INT64_MAX : score * 2u;
}

static inline uint64_t play_score_classic(uint32_t cigarettes,uint32_t beer_ml,uint32_t doors)
{
    const uint64_t deduction=(uint64_t)cigarettes*220u+(uint64_t)beer_ml*3u/2u+
        (doors>2?(uint64_t)doors*1000u:0);
    return deduction>=70000?0:70000-deduction;
}
#endif
