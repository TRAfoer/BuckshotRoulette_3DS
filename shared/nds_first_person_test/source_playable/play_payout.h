#ifndef PLAY_PAYOUT_H
#define PLAY_PAYOUT_H
#include <stdbool.h>
#include <stdint.h>

typedef enum {
    PLAY_PANEL_HEALTH, PLAY_PANEL_BLANK, PLAY_PANEL_WIN, PLAY_PANEL_SCORE,
    PLAY_PANEL_QUESTION, PLAY_PANEL_ENDING, PLAY_PANEL_ROUND_III
} PlayPanelMode;

typedef struct {
    uint64_t before, amount;
    uint32_t start_tick, confirm_tick;
    uint32_t last_sound_tick;
    uint16_t sound_pitch,sound_gain;
    bool active, endless, no, confirmed;
} PlayPayout;

typedef struct {
    uint64_t amount;
    PlayPanelMode mode;
    int brightness;
    bool input_ready, continue_ready, no, confirmed;
} PlayPayoutView;

/* Called after profiler gesture consumption; ordinary game bindings stay intact. */
static inline unsigned play_payout_input_keys(PlayPanelMode mode,unsigned pressed,unsigned game_mask)
{
    return mode==PLAY_PANEL_ENDING?pressed:pressed&game_mask;
}

static inline uint64_t play_payout_interpolate(uint64_t from, uint64_t to, uint32_t sample)
{
    if (sample >= 180) return to;
    const uint64_t difference = to - from;
    return from + difference / 180u * sample + difference % 180u * sample / 180u;
}

static inline bool play_payout_begin(PlayPayout *state, bool endless, uint32_t now,
                                     uint64_t before, uint64_t amount)
{
    if (!state || state->active || amount < before || amount > INT64_MAX) return false;
    *state = (PlayPayout){.before=before, .amount=amount, .start_tick=now,
                          .active=true, .endless=endless};
    return true;
}

static inline unsigned play_payout_fade(uint32_t elapsed)
{
    return elapsed >= 30 ? 16 : elapsed * 16u / 30u;
}

static inline PlayPayoutView play_payout_view(const PlayPayout *state, uint32_t now)
{
    if (!state || !state->active) return (PlayPayoutView){0};
    const uint32_t elapsed = now - state->start_tick;
    PlayPayoutView result = {.amount=state->amount, .no=state->no,
                            .confirmed=state->confirmed};
    uint32_t fade = 0;
    bool fading = false;
    if (state->endless) {
        if (elapsed < 66) result.mode = PLAY_PANEL_BLANK;
        else if (elapsed < 309) {
            result.mode = PLAY_PANEL_SCORE;
            result.amount = play_payout_interpolate(state->before, state->amount,
                                                    elapsed > 96 ? elapsed - 96 : 0);
        } else {
            result.mode = PLAY_PANEL_QUESTION;
            result.input_ready = elapsed >= 399 && !state->confirmed;
        }
        if (state->confirmed) {
            const uint32_t confirmed = now - state->confirm_tick;
            result.continue_ready = !state->no && confirmed >= 12;
            fading = state->no;
            fade = confirmed;
        }
    } else {
        result.mode = PLAY_PANEL_WIN;
        fading = elapsed >= 140;
        fade = elapsed - 140;
    }
    if (fading) {
        if (fade < 30) result.brightness = -(int)play_payout_fade(fade);
        else {
            result.mode = PLAY_PANEL_ENDING;
            const uint32_t reveal=fade-30;
            result.brightness = -16 + (reveal>=360?16:(int)(reveal*16u/360u));
        }
    }
    return result;
}

static inline bool play_payout_accept(PlayPayout *state, bool no, uint32_t now)
{
    if (!play_payout_view(state, now).input_ready) return false;
    state->no = no;
    state->confirmed = true;
    state->confirm_tick = now;
    return true;
}
#endif
