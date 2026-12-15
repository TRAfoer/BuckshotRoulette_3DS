#ifndef BUCKSHOT_GAMEPLAY_CORE_H
#define BUCKSHOT_GAMEPLAY_CORE_H

#include <stdbool.h>
#include <stdint.h>

enum { GP_MAJOR_ROUNDS = 3, GP_LOADS_PER_ROUND = 5, GP_MAX_SHELLS = 8 };

typedef enum { GP_PLAYER = 0, GP_DEALER = 1, GP_NO_ACTOR = 2 } GpActor;
typedef enum { GP_BLANK = 0, GP_LIVE = 1, GP_UNKNOWN_SHELL = 2 } GpShell;
typedef enum {
    GP_NEED_LOAD = 0, GP_PLAYER_TURN, GP_DEALER_TURN,
    GP_SHOT, GP_LOST, GP_WON, GP_ITEM
} GpPhase;

enum { GP_ITEM_SLOTS = 8 };
typedef enum { GP_ITEM_NONE, GP_BEER, GP_CIGARETTES, GP_MAGNIFIER, GP_HANDSAW,
    GP_HANDCUFFS, GP_MEDICINE, GP_INVERTER, GP_PHONE, GP_ADRENALINE } GpItem;
typedef struct {
    GpActor actor;
    GpItem kind, effect;
    int slot, stolen_slot;
    bool resolved;
    GpShell shell;
    int offset, health_delta;
    uint32_t token;
} GpItemAction;

typedef struct {
    uint8_t live, blank;
    bool shuffle_display, random_insert;
} GpLoadConfig;

typedef struct {
    GpActor actor, target;
    GpShell shell;                 /* Unknown until the one resolve call. */
    bool resolved, killed;
    bool wire_cut_now[2];
    uint8_t damage;                /* One or two for live, zero for blank. */
} GpShot;

typedef struct {
    GpPhase phase;
    GpActor turn;
    uint8_t major_round;           /* 0..2: original batchIndex. */
    uint8_t load_index;            /* 0..4, last configuration repeats. */
    uint8_t health[2], max_health;
    bool wire_cut[2];              /* Independent, once in third major round. */
    uint8_t live_remaining, blank_remaining;
    uint8_t shell_count;           /* Remaining shells; decremented at resolve. */
    uint8_t shell_cursor;          /* Consumed prefix in the hidden array. */
    GpShell shells[GP_MAX_SHELLS];  /* Hidden: rendering/AI must not inspect. */
    GpShot shot;                   /* Current or most recent shot. */
    uint32_t reload_count, shots_fired;
    uint32_t shuffle_rng, dealer_rng;
    uint8_t dealer_coin;           /* Chosen once upon entering dealer turn. */
    GpItem inventory[2][GP_ITEM_SLOTS];
    bool sawed, cuffed[2], cuff_skipped[2], endless;
    GpShell knowledge[2][GP_MAX_SHELLS]; /* Absolute shell indices. */
    uint32_t item_rng;
    GpItemAction item;
    GpLoadConfig endless_loads[GP_LOADS_PER_ROUND];
    uint8_t endless_grants[GP_LOADS_PER_ROUND];
} GpGame;

/* Null/invalid/repeated operations return false without changing state. */
void gp_init(GpGame *game, uint32_t seed);
const GpLoadConfig *gp_config_for(unsigned major_round, unsigned load_index);
bool gp_finish_load(GpGame *game); /* Original ShellLoader always yields player. */
bool gp_begin_shot(GpGame *game, GpActor target); /* Absolute target; locks input. */
bool gp_resolve_shot(GpGame *game); /* Consume/damage once at visual fire time. */
bool gp_finish_shot(GpGame *game);  /* After animation: turn/reload/round/result. */
GpActor gp_dealer_target(const GpGame *game); /* Pure, never reads hidden order. */

void gp_init_mode(GpGame *game, uint32_t seed, bool endless);
const GpLoadConfig *gp_current_config(const GpGame *game);
bool gp_can_item(const GpGame *game, int slot, int stolen_slot);
bool gp_begin_item(GpGame *game, int slot, int stolen_slot);
bool gp_resolve_item(GpGame *game, uint32_t token);
bool gp_finish_item(GpGame *game, uint32_t token);
bool gp_dealer_item(const GpGame *game, int *slot, int *stolen_slot);

#endif
