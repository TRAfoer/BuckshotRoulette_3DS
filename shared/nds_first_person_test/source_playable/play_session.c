#include "play_session.h"
#include "play_score.h"

#include <stdlib.h>
#include <string.h>

enum { NO_CORE_SLOT = UINT8_MAX };

struct PlaySession {
    GpGame game;
    GpGame prepared_load;
    PlayAction action;
    PlayGrant grants[GP_ITEM_SLOTS];
    uint32_t seed, epoch, next_ticket, item_token, double_cycles;
    uint8_t display_to_core[GP_ITEM_SLOTS];
    uint8_t dealer_display_to_core[GP_ITEM_SLOTS];
    uint8_t grant_next, grant_count;
    bool cashed_out;
    uint64_t score, previous_score, first_match_ticks;
    uint32_t score_last_tick;
    bool score_clock_valid, score_clock_running;
    PlaySessionStats stats;
};

static bool same_ticket(PlayTicket a, PlayTicket b)
{
    return a.id != 0 && a.id == b.id && a.epoch == b.epoch;
}

static bool active_ticket(const PlaySession *session, PlayTicket ticket)
{
    return session && session->action.kind != PLAY_ACTION_NONE && same_ticket(session->action.ticket, ticket);
}

static bool available(const PlaySession *session)
{
    return session && !session->cashed_out && session->action.kind == PLAY_ACTION_NONE &&
        session->grant_next == session->grant_count;
}

static void reset_dealer_slots(uint8_t slots[GP_ITEM_SLOTS])
{
    for (unsigned slot = 0; slot < GP_ITEM_SLOTS; ++slot) slots[slot] = slot;
}

static void place_dealer_beer(PlaySession *session, const GpGame *prepared)
{
    /* DLI1: the central row is at world X=2.45, the dealer row at X=6.14. */
    static const uint8_t center[] = {2, 3, 6, 7};
    static const uint8_t outer[] = {0, 1, 4, 5};
    const GpItem *before = session->game.inventory[GP_DEALER];
    const GpItem *after = prepared->inventory[GP_DEALER];
    uint8_t *slots = session->dealer_display_to_core;
    bool occupied = false;
    for (unsigned slot = 0; slot < GP_ITEM_SLOTS; ++slot) occupied |= before[slot] != GP_ITEM_NONE;
    if (!occupied) reset_dealer_slots(slots);

    for (unsigned i = 0; i < sizeof(outer); ++i) {
        const unsigned slot = outer[i];
        const uint8_t beer = slots[slot];
        if (after[beer] != GP_BEER) continue;

        /* Use a free center slot, then a newly filled one, then move an existing prop. */
        int target = -1;
        for (unsigned j = 0; j < sizeof(center); ++j) {
            const uint8_t core = slots[center[j]];
            if (after[core] == GP_BEER) continue;
            if (target < 0 || before[core] == GP_ITEM_NONE) target = center[j];
            if (after[core] == GP_ITEM_NONE) break;
        }
        if (target < 0) continue;
        slots[slot] = slots[target];
        slots[target] = beer;
    }
}

static void reset(PlaySession *session, uint32_t seed, bool endless)
{
    gp_init_mode(&session->game, seed, endless);
    session->seed = seed;
    if (++session->epoch == 0) ++session->epoch;
    session->action = (PlayAction){0};
    session->item_token = 0;
    session->grant_next = session->grant_count = 0;
    session->cashed_out = false;
    memset(session->display_to_core, NO_CORE_SLOT, sizeof(session->display_to_core));
    reset_dealer_slots(session->dealer_display_to_core);
}

PlaySession *play_session_create(uint32_t seed)
{
    PlaySession *session = calloc(1, sizeof(*session));
    if (session) {
        reset(session, seed, false);
        session->score_clock_running = true;
    }
    return session;
}

void play_session_destroy(PlaySession *session)
{
    free(session);
}

uint32_t play_session_ram(void)
{
    return (uint32_t)sizeof(PlaySession);
}

bool play_session_restart(PlaySession *session, uint32_t seed)
{
    return play_session_restart_mode(session,seed,PLAY_CLASSIC);
}

bool play_session_restart_mode(PlaySession *session,uint32_t seed,PlayMode mode)
{
    if (!session || (mode!=PLAY_CLASSIC && mode!=PLAY_DOUBLE_OR_NOTHING)) return false;
    session->double_cycles = 0;
    session->score = session->previous_score = session->first_match_ticks = 0;
    session->score_clock_valid = false;
    session->score_clock_running = true;
    session->stats = (PlaySessionStats){0};
    reset(session, seed, mode==PLAY_DOUBLE_OR_NOTHING);
    return true;
}

bool play_session_retry_classic(PlaySession *session, uint32_t seed)
{
    if (!available(session) || session->game.endless || session->game.phase != GP_LOST)
        return false;
    /* SaveFileManager retains the current batch and campaign statistics,
       while the room reload clears items, effects and all in-flight tickets. */
    const uint8_t batch = session->game.major_round;
    const uint8_t health = session->game.max_health;
    reset(session, seed, false);
    session->game.major_round = batch;
    session->game.max_health = health;
    session->game.health[GP_PLAYER] = session->game.health[GP_DEALER] = health;
    session->score_clock_valid = false;
    session->score_clock_running = true;
    return true;
}

void play_session_clock_tick(PlaySession *session, uint32_t now)
{
    if (!session) return;
    if (session->score_clock_valid && session->score_clock_running)
        session->first_match_ticks += (uint32_t)(now - session->score_last_tick);
    session->score_last_tick = now;
    session->score_clock_valid = true;
}

static int core_slot(const PlaySession *session, unsigned display_slot)
{
    if (display_slot >= GP_ITEM_SLOTS || session->display_to_core[display_slot] == NO_CORE_SLOT) return -1;
    return session->display_to_core[display_slot];
}

static int display_slot(const uint8_t slots[GP_ITEM_SLOTS], int source_slot)
{
    if (source_slot < 0 || source_slot >= GP_ITEM_SLOTS) return -1;
    for (unsigned slot = 0; slot < GP_ITEM_SLOTS; ++slot)
        if (slots[slot] == source_slot) return (int)slot;
    return -1;
}

static void remove_consumed_bindings(PlaySession *session)
{
    for (unsigned slot = 0; slot < GP_ITEM_SLOTS; ++slot) {
        const int source = core_slot(session, slot);
        if (source >= 0 && session->game.inventory[GP_PLAYER][source] == GP_ITEM_NONE)
            session->display_to_core[slot] = NO_CORE_SLOT;
    }
}

static uint8_t donor_mask(const PlaySession *session, int own_slot)
{
    uint8_t mask = 0;
    for (unsigned slot = 0; slot < GP_ITEM_SLOTS; ++slot)
        if (gp_can_item(&session->game, own_slot, session->dealer_display_to_core[slot])) mask |= 1u << slot;
    return mask;
}

PlayView play_session_view(const PlaySession *session)
{
    PlayView view = {.phase = GP_LOST, .turn = GP_NO_ACTOR};
    for (unsigned i = 0; i < GP_MAX_SHELLS; ++i) view.player_knowledge[i] = GP_UNKNOWN_SHELL;
    if (!session) return view;
    const GpGame *game = &session->game;
    view.phase = game->phase;
    view.turn = game->turn;
    view.mode = game->endless ? PLAY_DOUBLE_OR_NOTHING : PLAY_CLASSIC;
    view.pending = session->action.kind;
    view.epoch = session->epoch;
    view.double_cycles = session->double_cycles;
    view.reload_count = game->reload_count;
    view.shots_fired = game->shots_fired;
    view.major_round = game->major_round;
    view.load_index = game->load_index;
    view.max_health = game->max_health;
    memcpy(view.health, game->health, sizeof(view.health));
    view.ammo_remaining = game->shell_count;
    view.live_remaining = game->live_remaining;
    view.blank_remaining = game->blank_remaining;
    view.grants_pending = session->grant_count - session->grant_next;
    if(gp_current_config(game))view.grants_each=game->endless?
        game->endless_grants[game->load_index]:(uint8_t)(2u*game->major_round);
    view.sawed = game->sawed;
    memcpy(view.cuffed, game->cuffed, sizeof(view.cuffed));
    memcpy(view.cuff_skipped, game->cuff_skipped, sizeof(view.cuff_skipped));
    memcpy(view.wire_cut, game->wire_cut, sizeof(view.wire_cut));
    view.cashed_out = session->cashed_out;
    view.score = session->score;
    view.previous_score = session->previous_score;
    view.stats = session->stats;
    if (game->phase == GP_NEED_LOAD) view.upcoming_load = *gp_current_config(game);
    const GpGame *stock = session->action.kind == PLAY_ACTION_LOAD ? &session->prepared_load : game;
    for (unsigned slot = 0; slot < GP_ITEM_SLOTS; ++slot) {
        const int source = core_slot(session, slot);
        if (source >= 0) view.inventory[GP_PLAYER][slot] = stock->inventory[GP_PLAYER][source];
        view.inventory[GP_DEALER][slot] = stock->inventory[GP_DEALER][session->dealer_display_to_core[slot]];
    }
    for (unsigned i = 0; i < game->shell_count; ++i)
        view.player_knowledge[i] = game->knowledge[GP_PLAYER][game->shell_cursor + i];
    if (session->action.kind == PLAY_ACTION_CHOOSE_DONOR)
        view.donor_mask = donor_mask(session, core_slot(session, (unsigned)session->action.slot));
    return view;
}

static void start_action(PlaySession *session, PlayAction request, PlayAction *action)
{
    if (++session->next_ticket == 0) ++session->next_ticket;
    request.ticket = (PlayTicket){session->epoch, session->next_ticket};
    session->action = request;
    *action = request;
}

bool play_session_begin_load(PlaySession *session, PlayAction *action)
{
    if (!available(session) || !action || session->game.phase != GP_NEED_LOAD) return false;
    GpGame next = session->game;
    if (!gp_finish_load(&next)) return false;
    place_dealer_beer(session, &next);
    start_action(session, (PlayAction){.kind = PLAY_ACTION_LOAD, .actor = GP_NO_ACTOR, .target = GP_NO_ACTOR,
        .slot = -1, .stolen_slot = -1}, action);
    session->prepared_load = next;
    session->grant_count = session->grant_next = 0;
    for (unsigned slot = 0; slot < GP_ITEM_SLOTS; ++slot) {
        const GpItem item = next.inventory[GP_PLAYER][slot];
        if (!session->game.inventory[GP_PLAYER][slot] && item) {
            const unsigned index = session->grant_count++;
            session->grants[index] = (PlayGrant){action->ticket, index, item, slot};
        }
    }
    return true;
}

static bool finish_load(PlaySession *session)
{
    if (session->grant_next != session->grant_count) return false;
    /* Preparation uses the unmodified rules once. The shell movie commits that
       exact result after the earlier item distribution has finished. */
    session->game = session->prepared_load;
    return true;
}

bool play_session_grant_at(const PlaySession *session, unsigned index, PlayGrant *grant)
{
    if (!session || !grant || index >= (unsigned)(session->grant_count - session->grant_next)) return false;
    *grant = session->grants[session->grant_next + index];
    return true;
}

bool play_session_peek_grant(const PlaySession *session, PlayGrant *grant)
{
    return play_session_grant_at(session, 0, grant);
}

bool play_session_place_grant(PlaySession *session, PlayTicket ticket, unsigned ordinal, unsigned slot)
{
    PlayGrant grant;
    if (!play_session_peek_grant(session, &grant) || !same_ticket(ticket, grant.load_ticket) ||
        ordinal != grant.ordinal || slot >= GP_ITEM_SLOTS || core_slot(session, slot) >= 0 ||
        display_slot(session->display_to_core, grant.core_slot) >= 0) return false;
    session->display_to_core[slot] = grant.core_slot;
    ++session->grant_next;
    return true;
}

static bool begin_shot(PlaySession *session, GpActor target, PlayAction *action)
{
    if (!gp_begin_shot(&session->game, target)) return false;
    start_action(session, (PlayAction){.kind = PLAY_ACTION_SHOT, .actor = session->game.shot.actor,
        .target = target, .slot = -1, .stolen_slot = -1}, action);
    return true;
}

bool play_session_begin_shot(PlaySession *session, GpActor target, PlayAction *action)
{
    return available(session) && action && session->game.phase == GP_PLAYER_TURN && begin_shot(session, target, action);
}

bool play_session_can_player_item(const PlaySession *session, unsigned slot)
{
    if (!available(session) || session->game.phase != GP_PLAYER_TURN) return false;
    const int source = core_slot(session, slot);
    if (source < 0) return false;
    if (session->game.inventory[GP_PLAYER][source] == GP_ADRENALINE) return donor_mask(session, source) != 0;
    return gp_can_item(&session->game, source, -1);
}

bool play_session_begin_player_item(PlaySession *session, unsigned slot, PlayAction *action)
{
    if (!action || !play_session_can_player_item(session, slot)) return false;
    const int source = core_slot(session, slot);
    const GpItem item = session->game.inventory[GP_PLAYER][source];
    PlayAction request = {.kind = PLAY_ACTION_ITEM, .actor = GP_PLAYER, .target = GP_NO_ACTOR,
        .item = item, .effect = item, .slot = (int)slot, .stolen_slot = -1};
    if (item == GP_ADRENALINE) {
        request.kind = PLAY_ACTION_ADRENALINE_PRELUDE;
        request.effect = GP_ITEM_NONE;
    } else {
        if (!gp_begin_item(&session->game, source, -1)) return false;
        session->item_token = session->game.item.token;
    }
    start_action(session, request, action);
    return true;
}

bool play_session_finish_prelude(PlaySession *session, PlayTicket ticket, PlayAction *action)
{
    if (!active_ticket(session, ticket) || !action || session->action.kind != PLAY_ACTION_ADRENALINE_PRELUDE)
        return false;
    session->action.kind = session->action.actor == GP_PLAYER ? PLAY_ACTION_CHOOSE_DONOR : PLAY_ACTION_ITEM;
    *action = session->action;
    return true;
}

bool play_session_choose_donor(PlaySession *session, PlayTicket ticket, unsigned slot, PlayAction *action)
{
    if (!active_ticket(session, ticket) || !action || session->action.kind != PLAY_ACTION_CHOOSE_DONOR ||
        slot >= GP_ITEM_SLOTS) return false;
    if (!gp_begin_item(&session->game, core_slot(session, (unsigned)session->action.slot),
        session->dealer_display_to_core[slot]))
        return false;
    session->item_token = session->game.item.token;
    session->action.kind = PLAY_ACTION_ITEM;
    session->action.effect = session->game.item.effect;
    session->action.stolen_slot = (int)slot;
    *action = session->action;
    return true;
}

bool play_session_cancel_donor(PlaySession *session, PlayTicket ticket)
{
    if (!active_ticket(session, ticket) || session->action.kind != PLAY_ACTION_CHOOSE_DONOR) return false;
    session->action = (PlayAction){0};
    return true;
}

bool play_session_begin_dealer(PlaySession *session, PlayAction *action)
{
    if (!available(session) || !action || session->game.phase != GP_DEALER_TURN) return false;
    int own, stolen;
    if (!gp_dealer_item(&session->game, &own, &stolen))
        return begin_shot(session, gp_dealer_target(&session->game), action);

    const int own_display = display_slot(session->dealer_display_to_core, own);
    const int stolen_display = display_slot(session->display_to_core, stolen);
    if (own_display < 0 || (stolen >= 0 && stolen_display < 0) || !gp_begin_item(&session->game, own, stolen))
        return false;
    const GpItemAction *item = &session->game.item;
    session->item_token = item->token;
    start_action(session, (PlayAction){
        .kind = item->kind == GP_ADRENALINE ? PLAY_ACTION_ADRENALINE_PRELUDE : PLAY_ACTION_ITEM,
        .actor = GP_DEALER, .target = GP_NO_ACTOR, .item = item->kind, .effect = item->effect,
        .slot = own_display, .stolen_slot = stolen_display,
    }, action);
    return true;
}

static bool resolve(GpGame *game, PlayActionKind kind, uint32_t item_token)
{
    if (kind == PLAY_ACTION_SHOT) return gp_resolve_shot(game);
    return kind == PLAY_ACTION_ITEM && gp_resolve_item(game, item_token);
}

static bool finish(GpGame *game, PlayActionKind kind, uint32_t item_token)
{
    if (kind == PLAY_ACTION_SHOT) return gp_finish_shot(game);
    return kind == PLAY_ACTION_ITEM && gp_finish_item(game, item_token);
}

static PlayEvent event_for(const GpGame *game, const PlayAction *action, const bool was_cut[2])
{
    PlayEvent event = {.action = *action, .shell = GP_UNKNOWN_SHELL, .offset = -1, .shell_index = -1,
        .health = {game->health[GP_PLAYER], game->health[GP_DEALER]},
        .wire_cut_now = {game->wire_cut[GP_PLAYER] && !was_cut[GP_PLAYER],
                         game->wire_cut[GP_DEALER] && !was_cut[GP_DEALER]}};
    if (action->kind == PLAY_ACTION_SHOT) {
        event.shell = game->shot.shell;
        event.damage = game->shot.damage;
        event.killed = game->shot.killed;
    } else {
        event.shell = game->item.shell;
        event.offset = game->item.offset;
        if(action->effect==GP_PHONE && event.shell!=GP_UNKNOWN_SHELL && event.offset>0 &&
           game->shell_cursor+event.offset<GP_MAX_SHELLS)
            event.shell_index=game->shell_cursor+event.offset;
        event.health_delta = game->item.health_delta;
        event.killed = !game->health[action->actor];
    }
    return event;
}

bool play_session_movie_prediction(const PlaySession *session, PlayTicket ticket, PlayMoviePrediction *prediction)
{
    if (!active_ticket(session, ticket) || !prediction) return false;
    GpGame copy = session->game;
    const PlayAction *action = &session->action;
    if (!resolve(&copy, action->kind, session->item_token)) return false;
    const PlayEvent event = event_for(&copy, action, session->game.wire_cut);
    if (!finish(&copy, action->kind, session->item_token)) return false;
    *prediction = (PlayMoviePrediction){.shell = event.shell, .offset = event.offset, .health_delta = event.health_delta,
        .damage = event.damage, .health = {event.health[0], event.health[1]}, .killed = event.killed,
        .wire_cut_now = {event.wire_cut_now[0], event.wire_cut_now[1]}, .finish_phase = copy.phase,
        .finish_round = copy.major_round, .finish_sawed = copy.sawed,
        .finish_cuffed = {copy.cuffed[0], copy.cuffed[1]}};
    return true;
}

bool play_session_resolve_shown(PlaySession *session, PlayTicket ticket, PlayEvent *event)
{
    if (!active_ticket(session, ticket)) return false;
    const bool was_cut[2] = {session->game.wire_cut[GP_PLAYER], session->game.wire_cut[GP_DEALER]};
    const PlayAction *action = &session->action;
    if (!resolve(&session->game, action->kind, session->item_token)) return false;
    if((action->kind==PLAY_ACTION_SHOT && !session->game.shot.killed) ||
       (action->kind==PLAY_ACTION_ITEM && action->effect==GP_BEER))
        ++session->stats.shells_ejected;
    if(action->kind==PLAY_ACTION_SHOT && session->game.shot.shell==GP_LIVE)
        ++session->stats.live_shots_fired;
    if(action->kind==PLAY_ACTION_ITEM && action->actor==GP_PLAYER) {
        if(action->effect==GP_CIGARETTES)++session->stats.cigarettes_smoked;
        if(action->effect==GP_BEER)session->stats.beer_ml+=330;
    }
    remove_consumed_bindings(session);
    if (event) {
        *event = event_for(&session->game, action, was_cut);
        if (action->actor == GP_DEALER && (action->effect == GP_MAGNIFIER || action->effect == GP_PHONE)) {
            event->shell = GP_UNKNOWN_SHELL;
            event->offset = -1;
            event->shell_index = -1;
        }
    }
    return true;
}

bool play_session_finish_shown(PlaySession *session, PlayTicket ticket)
{
    if (!active_ticket(session, ticket)) return false;
    const PlayActionKind kind = session->action.kind;
    const unsigned previous_round=session->game.major_round;
    const bool dealer_was_dead=!session->game.health[GP_DEALER];
    const bool completed = kind == PLAY_ACTION_LOAD ? finish_load(session) :
        finish(&session->game, kind, session->item_token);
    if (!completed) return false;
    if(dealer_was_dead &&
       (session->game.phase==GP_WON || (session->game.phase==GP_NEED_LOAD && session->game.major_round>previous_round)))
        ++session->stats.rounds_beaten;
    if (session->game.phase == GP_WON) {
        session->previous_score = session->score;
        session->score = !session->game.endless?
            play_score_classic(session->stats.cigarettes_smoked,session->stats.beer_ml,session->stats.doors_kicked):
            session->double_cycles ? play_score_double(session->score) : play_score_initial(session->first_match_ticks);
        session->score_clock_running = false;
    } else if (session->game.phase == GP_LOST) {
        session->score = 0;
        session->score_clock_running = false;
    }
    session->action = (PlayAction){0};
    session->item_token = 0;
    remove_consumed_bindings(session);
    return true;
}

bool play_session_continue_double(PlaySession *session)
{
    if (!available(session) || session->game.phase != GP_WON) return false;
    const uint32_t cycle = ++session->double_cycles;
    const uint32_t seed = session->seed ^ (cycle * UINT32_C(0x9e3779b9));
    reset(session, seed, true);
    return true;
}

bool play_session_cash_out(PlaySession *session)
{
    if (!available(session) || session->game.phase != GP_WON) return false;
    session->cashed_out = true;
    return true;
}
