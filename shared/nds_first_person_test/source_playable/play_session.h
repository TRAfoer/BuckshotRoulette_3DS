#ifndef PLAY_SESSION_H
#define PLAY_SESSION_H

#include "../source_items_v15/gameplay_core.h"

typedef struct PlaySession PlaySession;

typedef enum { PLAY_CLASSIC, PLAY_DOUBLE_OR_NOTHING } PlayMode;
typedef struct {
    uint32_t rounds_beaten, shells_ejected, doors_kicked, cigarettes_smoked, beer_ml;
    uint32_t live_shots_fired;
} PlaySessionStats;
typedef enum {
    PLAY_ACTION_NONE, PLAY_ACTION_LOAD, PLAY_ACTION_SHOT, PLAY_ACTION_ITEM,
    PLAY_ACTION_ADRENALINE_PRELUDE, PLAY_ACTION_CHOOSE_DONOR
} PlayActionKind;

typedef struct { uint32_t epoch, id; } PlayTicket;
typedef struct {
    PlayTicket ticket;
    PlayActionKind kind;
    GpActor actor, target;
    GpItem item, effect;
    int slot, stolen_slot;           /* Physical display slots for the owning side. */
} PlayAction;

typedef struct {
    GpPhase phase;
    GpActor turn;
    PlayMode mode;
    PlayActionKind pending;
    uint32_t epoch, double_cycles, reload_count, shots_fired;
    uint8_t major_round, load_index, max_health, health[2];
    uint8_t ammo_remaining, live_remaining, blank_remaining;
    uint8_t inventory[2][GP_ITEM_SLOTS]; /* Each side is indexed by its physical display slots. */
    GpShell player_knowledge[GP_MAX_SHELLS]; /* Offsets from the current shell. */
    GpLoadConfig upcoming_load;        /* Valid in GP_NEED_LOAD. */
    uint8_t grants_pending, donor_mask, grants_each; /* Public configured allowance before inventory caps. */
    bool sawed, cuffed[2], cuff_skipped[2], wire_cut[2], cashed_out;
    uint64_t score, previous_score;
    PlaySessionStats stats;
} PlayView;

typedef struct {
    PlayTicket load_ticket;
    unsigned ordinal;
    GpItem item;
    uint8_t core_slot;
} PlayGrant;

/* Public presentation facts. Dealer-only inspections are redacted. */
typedef struct {
    PlayAction action;
    GpShell shell;
    int offset, health_delta;
    uint8_t damage, health[2];
    bool killed, wire_cut_now[2];
    int shell_index;                /* Phone: zero-based original load position; -1 unknown/redacted. */
} PlayEvent;

/* Private renderer data. Do not publish this struct to the HUD or consult it for AI. */
typedef struct {
    GpShell shell;
    int offset, health_delta;
    uint8_t damage, health[2];
    bool killed, wire_cut_now[2];
    GpPhase finish_phase;
    uint8_t finish_round;
    bool finish_sawed, finish_cuffed[2];
} PlayMoviePrediction;

PlaySession *play_session_create(uint32_t seed);
void play_session_destroy(PlaySession *session);
bool play_session_restart(PlaySession *session, uint32_t seed);
/* Explicit menu/start selection. The original restart API remains classic. */
bool play_session_restart_mode(PlaySession *session, uint32_t seed, PlayMode mode);
/* Retry only the current classic batch after a confirmed loss. */
bool play_session_retry_classic(PlaySession *session, uint32_t seed);
PlayView play_session_view(const PlaySession *session);
/* Feed the renderer's monotonic VBlank clock; unsigned wrap is supported. */
void play_session_clock_tick(PlaySession *session, uint32_t now);
uint32_t play_session_ram(void);

/* Prepares the unchanged core load. Place its grants before showing shells;
   ammo, RNG and turn remain uncommitted until finish_shown. */
bool play_session_begin_load(PlaySession *session, PlayAction *action);
bool play_session_grant_at(const PlaySession *session, unsigned pending_index, PlayGrant *grant);
bool play_session_peek_grant(const PlaySession *session, PlayGrant *grant);
bool play_session_place_grant(PlaySession *session, PlayTicket load_ticket, unsigned ordinal, unsigned display_slot);

/* Starts only on an interactive player turn. The renderer owns gun pickup. */
bool play_session_begin_shot(PlaySession *session, GpActor target, PlayAction *action);
bool play_session_can_player_item(const PlaySession *session, unsigned display_slot);
bool play_session_begin_player_item(PlaySession *session, unsigned display_slot, PlayAction *action);
/* Called after the drug prelude was shown. Dealer advances directly to its borrowed item. */
bool play_session_finish_prelude(PlaySession *session, PlayTicket ticket, PlayAction *action);
bool play_session_choose_donor(PlaySession *session, PlayTicket ticket, unsigned dealer_slot, PlayAction *action);
bool play_session_cancel_donor(PlaySession *session, PlayTicket ticket);
/* Select and begin the action using the unmodified core AI. The caller owns think timing. */
bool play_session_begin_dealer(PlaySession *session, PlayAction *action);

bool play_session_movie_prediction(const PlaySession *session, PlayTicket ticket, PlayMoviePrediction *prediction);
bool play_session_resolve_shown(PlaySession *session, PlayTicket ticket, PlayEvent *event);
/* Invoked at the movie endpoint. LOAD commits here, SHOT/ITEM require their effect callback first. */
bool play_session_finish_shown(PlaySession *session, PlayTicket ticket);

/* A core GP_WON is a checkpoint. The same session may continue repeatedly or cash out. */
bool play_session_continue_double(PlaySession *session);
bool play_session_cash_out(PlaySession *session);

#endif
