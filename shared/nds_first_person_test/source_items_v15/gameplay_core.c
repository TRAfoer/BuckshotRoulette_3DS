#include "gameplay_core.h"
#include <stddef.h>
#include <string.h>

/* Source: main.tscn RoundBatch resources; source_audit.json records all15. */
static const GpLoadConfig loads[GP_MAJOR_ROUNDS][GP_LOADS_PER_ROUND] = {
    {{1,2,false,true},{3,2,false,true},{3,2,false,true},{3,3,false,true},{5,2,false,true}},
    {{1,1,false,true},{2,2,false,true},{3,2,false,true},{3,3,false,true},{5,2,false,true}},
    {{1,2,false,true},{4,4,true,true},{3,2,true,true},{4,2,true,true},{5,3,true,true}}
};

static uint32_t random_next(uint32_t *state) {
    uint32_t value=*state;
    if(!value)value=UINT32_C(0x6d2b79f5);
    value^=value<<13;value^=value>>17;value^=value<<5;
    *state=value;return value;
}

static unsigned random_below(uint32_t *state,unsigned bound) {
    const uint32_t threshold=(uint32_t)(0u-bound)%bound;
    uint32_t value;
    do { value=random_next(state); } while(value<threshold);
    return (unsigned)(value%bound);
}

static void shuffle(GpGame *game,unsigned count) {
    for(unsigned i=count;i>1;--i) {
        unsigned j=random_below(&game->shuffle_rng,i);
        GpShell previous=game->shells[i-1];
        game->shells[i-1]=game->shells[j];game->shells[j]=previous;
    }
}

const GpLoadConfig *gp_config_for(unsigned major_round,unsigned load_index) {
    return major_round<GP_MAJOR_ROUNDS && load_index<GP_LOADS_PER_ROUND ? &loads[major_round][load_index] : NULL;
}

const GpLoadConfig *gp_current_config(const GpGame *g) {
    if (!g || !gp_config_for(g->major_round, g->load_index)) return NULL;
    return g->endless ? &g->endless_loads[g->load_index] : gp_config_for(g->major_round, g->load_index);
}

static void endless_batch(GpGame *g) {
    g->max_health = 2 + random_below(&g->item_rng, 3);
    for (int i = 0; i < GP_LOADS_PER_ROUND; ++i) {
        unsigned shells = 2 + random_below(&g->item_rng, 7);
        g->endless_loads[i] = (GpLoadConfig){shells / 2, shells - shells / 2,
            random_below(&g->item_rng, 2) != 0, true};
        g->endless_grants[i] = 2 + random_below(&g->item_rng, 4);
    }
}

static void deal(GpGame *g, GpActor actor, unsigned grant) {
    static const uint8_t caps[2][10] = {{0,8,2,8,8,8,0,0,0,0}, {0,2,1,3,3,1,1,8,1,2}};
    unsigned counts[10] = {0};
    for (unsigned i = 0; i < GP_ITEM_SLOTS; ++i) ++counts[g->inventory[actor][i]];
    for (unsigned i = 0; i < GP_ITEM_SLOTS && grant; ++i) {
        if (g->inventory[actor][i] != GP_ITEM_NONE) continue;
        GpItem candidates[9];
        unsigned n = 0;
        for (int k = GP_BEER; k <= GP_ADRENALINE; ++k) {
            const unsigned cap = actor == GP_DEALER && !g->endless && k == GP_BEER ? 4u : caps[g->endless][k];
            if (counts[k] < cap) candidates[n++] = (GpItem)k;
        }
        if (!n) return;
        GpItem item = candidates[random_below(&g->item_rng, n)];
        g->inventory[actor][i] = item;
        ++counts[item];
        --grant;
    }
}

static void clear_memory(GpGame *g) {
    for (int a = 0; a < 2; ++a)
        for (int i = 0; i < GP_MAX_SHELLS; ++i) g->knowledge[a][i] = GP_UNKNOWN_SHELL;
}

static bool valid(const GpGame *game) {
    return game && gp_config_for(game->major_round,game->load_index) &&
        game->max_health>=2 && game->max_health<=6 &&
        game->health[GP_PLAYER]<=game->max_health && game->health[GP_DEALER]<=game->max_health &&
        game->shell_count<=GP_MAX_SHELLS && game->shell_cursor<=GP_MAX_SHELLS &&
        (unsigned)game->shell_cursor+game->shell_count<=GP_MAX_SHELLS &&
        (unsigned)game->live_remaining+game->blank_remaining==game->shell_count;
}

static bool both_alive(const GpGame *game) {
    return game->health[GP_PLAYER]>0 && game->health[GP_DEALER]>0;
}

static void enter_turn(GpGame *game,GpActor actor) {
    game->turn=actor;
    game->phase=actor==GP_PLAYER?GP_PLAYER_TURN:GP_DEALER_TURN;
    if(actor==GP_DEALER)game->dealer_coin=(uint8_t)(random_next(&game->dealer_rng)&1u);
}

void gp_init(GpGame *game,uint32_t seed) {
    gp_init_mode(game, seed, false);
}

void gp_init_mode(GpGame *game,uint32_t seed,bool endless) {
    if(!game)return;
    memset(game,0,sizeof(*game));
    game->phase=GP_NEED_LOAD;game->turn=GP_PLAYER;
    game->max_health=game->health[GP_PLAYER]=game->health[GP_DEALER]=2;
    game->item_rng = seed ^ UINT32_C(0x1378acb1);
    game->endless = endless;
    if (endless) {
        endless_batch(game);
        game->health[0] = game->health[1] = game->max_health;
    }
    clear_memory(game);
    game->shuffle_rng=seed?seed:UINT32_C(0x6d2b79f5);
    game->dealer_rng=seed^UINT32_C(0xa511e9b3);
    if(!game->dealer_rng)game->dealer_rng=UINT32_C(0x9e3779b9);
    for(unsigned i=0;i<GP_MAX_SHELLS;++i)game->shells[i]=GP_UNKNOWN_SHELL;
    game->shot.actor=game->shot.target=GP_NO_ACTOR;game->shot.shell=GP_UNKNOWN_SHELL;
}

bool gp_finish_load(GpGame *game) {
    if(!valid(game) || game->phase!=GP_NEED_LOAD || !both_alive(game))return false;
    const GpLoadConfig *config=gp_current_config(game);
    for (int actor=0; actor<2; ++actor)
        for (int i=0; i<GP_ITEM_SLOTS; ++i)
            if ((unsigned)game->inventory[actor][i] > GP_ADRENALINE) return false;
    unsigned count=(unsigned)config->live+config->blank;
    if(!count || count>GP_MAX_SHELLS)return false;
    for(unsigned i=0;i<GP_MAX_SHELLS;++i)
        game->shells[i]=i<config->live?GP_LIVE:i<count?GP_BLANK:GP_UNKNOWN_SHELL;
    /* SpawnShells may shuffle the display; insertion always shuffles twice. */
    if(config->shuffle_display)shuffle(game,count);
    if(config->random_insert) { shuffle(game,count);shuffle(game,count); }
    game->shell_cursor=0;game->shell_count=(uint8_t)count;
    game->live_remaining=config->live;game->blank_remaining=config->blank;
    clear_memory(game);
    memset(game->cuffed, 0, sizeof(game->cuffed));
    memset(game->cuff_skipped, 0, sizeof(game->cuff_skipped));
    unsigned grant = game->endless ? game->endless_grants[game->load_index] : 2u * game->major_round;
    deal(game, GP_PLAYER, grant);
    deal(game, GP_DEALER, grant);
    ++game->reload_count;
    /* ShellLoader.LoadShells ends by restoring player permissions every time. */
    enter_turn(game,GP_PLAYER);
    return true;
}

bool gp_begin_shot(GpGame *game,GpActor target) {
    if(!valid(game) || !both_alive(game) || !game->shell_count ||
        (target!=GP_PLAYER && target!=GP_DEALER) ||
        !((game->phase==GP_PLAYER_TURN && game->turn==GP_PLAYER) ||
          (game->phase==GP_DEALER_TURN && game->turn==GP_DEALER)))return false;
    memset(&game->shot,0,sizeof(game->shot));
    game->shot.actor=game->turn;game->shot.target=target;game->shot.shell=GP_UNKNOWN_SHELL;
    game->phase=GP_SHOT;
    return true;
}

static void cut_wires(GpGame *game, bool *changed) {
    if (game->endless || game->major_round != 2) return;
    for (int actor = 0; actor < 2; ++actor) {
        if (!game->health[actor] || game->health[actor] > 2 || game->wire_cut[actor]) continue;
        game->health[actor] = 1;
        game->wire_cut[actor] = true;
        if (changed) changed[actor] = true;
    }
}

bool gp_resolve_shot(GpGame *game) {
    if(!valid(game) || game->phase!=GP_SHOT || game->shot.resolved || !both_alive(game) ||
        !game->shell_count || game->shot.actor!=game->turn ||
        (game->shot.actor!=GP_PLAYER && game->shot.actor!=GP_DEALER) ||
        (game->shot.target!=GP_PLAYER && game->shot.target!=GP_DEALER))return false;
    GpShell shell=game->shells[game->shell_cursor];
    if((shell!=GP_LIVE && shell!=GP_BLANK) ||
        (shell==GP_LIVE && !game->live_remaining) || (shell==GP_BLANK && !game->blank_remaining))return false;
    game->shot.shell=shell;game->shot.resolved=true;
    ++game->shell_cursor;--game->shell_count;++game->shots_fired;
    if(shell==GP_LIVE) {
        --game->live_remaining;
        game->shot.damage=game->sawed ? 2 : 1;
        int hp = game->health[game->shot.target] - game->shot.damage;
        game->health[game->shot.target] = hp > 0 ? hp : 0;
        game->shot.killed=game->health[game->shot.target]==0;
        cut_wires(game, game->shot.wire_cut_now);
    } else --game->blank_remaining;
    game->sawed = false;
    game->knowledge[0][game->shell_cursor-1] = game->knowledge[1][game->shell_cursor-1] = GP_UNKNOWN_SHELL;
    return true;
}

static bool advance_round(GpGame *game) {
    if(!game->health[GP_PLAYER]) { game->phase=GP_LOST;game->turn=GP_NO_ACTOR;return true; }
    if(!game->health[GP_DEALER]) {
        if(game->major_round==GP_MAJOR_ROUNDS-1) { game->phase=GP_WON;game->turn=GP_NO_ACTOR;return true; }
        ++game->major_round;game->load_index=0;
        game->max_health=(uint8_t)(2+2*game->major_round);
        if (game->endless) endless_batch(game);
        memset(game->inventory, 0, sizeof(game->inventory));
        game->sawed=false;
        game->health[GP_PLAYER]=game->health[GP_DEALER]=game->max_health;
        game->wire_cut[0]=game->wire_cut[1]=false;
        game->shell_count=game->shell_cursor=game->live_remaining=game->blank_remaining=0;
        for(unsigned i=0;i<GP_MAX_SHELLS;++i)game->shells[i]=GP_UNKNOWN_SHELL;
        game->phase=GP_NEED_LOAD;game->turn=GP_PLAYER;return true;
    }
    if(!game->shell_count) {
        if(game->load_index<GP_LOADS_PER_ROUND-1)++game->load_index;
        game->phase=GP_NEED_LOAD;game->turn=GP_PLAYER;return true;
    }
    return false;
}

bool gp_finish_shot(GpGame *game) {
    if(!valid(game) || game->phase!=GP_SHOT || !game->shot.resolved)return false;
    if (advance_round(game)) return true;
    bool same_turn=game->shot.shell==GP_BLANK && game->shot.target==game->shot.actor;
    GpActor next = same_turn ? game->shot.actor : 1-game->shot.actor;
    if (game->cuffed[next]) {
        if (!game->cuff_skipped[next]) {
            game->cuff_skipped[next] = true;
            next = 1-next;
        } else {
            game->cuffed[next] = game->cuff_skipped[next] = false;
        }
    }
    enter_turn(game,next);
    return true;
}

static GpShell dealer_known(const GpGame *g) {
    GpShell current = g->knowledge[GP_DEALER][g->shell_cursor];
    if (current != GP_UNKNOWN_SHELL) return current;
    if (!g->endless && g->shell_count != 1) return GP_UNKNOWN_SHELL;
    int live = g->live_remaining, blank = g->blank_remaining;
    for (int i = g->shell_cursor+1; i < g->shell_cursor+g->shell_count; ++i) {
        live -= g->knowledge[GP_DEALER][i] == GP_LIVE;
        blank -= g->knowledge[GP_DEALER][i] == GP_BLANK;
    }
    if (!live) return GP_BLANK;
    if (!blank) return GP_LIVE;
    return GP_UNKNOWN_SHELL;
}

GpActor gp_dealer_target(const GpGame *game) {
    if(!valid(game) || game->phase!=GP_DEALER_TURN || game->turn!=GP_DEALER ||
        !both_alive(game) || !game->shell_count)return GP_NO_ACTOR;
    GpShell known = dealer_known(game);
    if (known != GP_UNKNOWN_SHELL) return known == GP_LIVE ? GP_PLAYER : GP_DEALER;
    return game->dealer_coin?GP_PLAYER:GP_DEALER;
}

static bool usable(const GpGame *g, GpItem k) {
    if (k < GP_BEER || k > GP_ADRENALINE) return false;
    if (k == GP_HANDSAW) return !g->sawed;
    if (k == GP_HANDCUFFS) return !g->cuffed[1-g->turn];
    return true;
}

bool gp_can_item(const GpGame *g, int slot, int stolen_slot) {
    if (!valid(g) || !both_alive(g) || !g->shell_count ||
        !((g->turn == GP_PLAYER && g->phase == GP_PLAYER_TURN) ||
          (g->turn == GP_DEALER && g->phase == GP_DEALER_TURN)) ||
        slot < 0 || slot >= GP_ITEM_SLOTS) return false;
    GpItem kind = g->inventory[g->turn][slot];
    if (kind != GP_ADRENALINE) return stolen_slot == -1 && usable(g, kind);
    if (stolen_slot < 0 || stolen_slot >= GP_ITEM_SLOTS) return false;
    GpItem target = g->inventory[1-g->turn][stolen_slot];
    return target != GP_ADRENALINE && usable(g, target);
}

bool gp_begin_item(GpGame *g, int slot, int stolen_slot) {
    if (!gp_can_item(g, slot, stolen_slot)) return false;
    uint32_t token = g->item.token + 1;
    GpItem kind = g->inventory[g->turn][slot];
    g->item = (GpItemAction){.actor=g->turn, .kind=kind, .slot=slot,
        .stolen_slot=stolen_slot, .effect=kind, .shell=GP_UNKNOWN_SHELL,
        .offset=-1, .token=token ? token : 1};
    if (stolen_slot >= 0) g->item.effect = g->inventory[1-g->turn][stolen_slot];
    g->phase = GP_ITEM;
    return true;
}

bool gp_resolve_item(GpGame *g, uint32_t token) {
    if (!valid(g) || g->phase != GP_ITEM || !token || token != g->item.token ||
        g->item.resolved || !both_alive(g) || !g->shell_count) return false;
    GpItemAction *action = &g->item;
    GpActor actor = action->actor;
    if ((unsigned)actor > GP_DEALER || actor != g->turn ||
        (unsigned)action->slot >= GP_ITEM_SLOTS ||
        g->inventory[actor][action->slot] != action->kind) return false;
    if (action->kind == GP_ADRENALINE) {
        if ((unsigned)action->stolen_slot >= GP_ITEM_SLOTS || action->effect == GP_ADRENALINE ||
            g->inventory[1-actor][action->stolen_slot] != action->effect) return false;
    } else if (action->stolen_slot != -1 || action->effect != action->kind) return false;
    if (!usable(g, action->effect)) return false;
    int cursor = g->shell_cursor;
    int hp = g->health[actor];
    switch (action->effect) {
    case GP_BEER: {
        GpShell shell = g->shells[cursor];
        if (shell == GP_LIVE && g->live_remaining) --g->live_remaining;
        else if (shell == GP_BLANK && g->blank_remaining) --g->blank_remaining;
        else return false;
        action->shell = shell;
        g->knowledge[0][cursor] = g->knowledge[1][cursor] = GP_UNKNOWN_SHELL;
        ++g->shell_cursor;
        --g->shell_count;
        break;
    }
    case GP_CIGARETTES:
    case GP_MEDICINE: {
        int delta = 1;
        if (action->effect == GP_MEDICINE) delta = random_below(&g->item_rng,2) ? -1 : 2;
        if (delta > 0 && g->wire_cut[actor]) delta = 0;
        int next = hp + delta;
        g->health[actor] = next > g->max_health ? g->max_health : next;
        if (delta < 0) cut_wires(g, NULL);
        action->health_delta = g->health[actor] - hp;
        break;
    }
    case GP_MAGNIFIER:
        action->offset = 0;
        action->shell = g->knowledge[actor][cursor] = g->shells[cursor];
        break;
    case GP_PHONE:
        if (g->shell_count > 1) {
            int offset = 1 + random_below(&g->item_rng, g->shell_count-1);
            if (actor == GP_PLAYER && offset == 7) --offset;
            action->offset = offset;
            action->shell = g->knowledge[actor][cursor+offset] = g->shells[cursor+offset];
        }
        break;
    case GP_INVERTER: {
        GpShell before = g->shells[cursor];
        if ((before != GP_LIVE && before != GP_BLANK) ||
            (before == GP_LIVE && !g->live_remaining) ||
            (before == GP_BLANK && !g->blank_remaining)) return false;
        int delta = before == GP_LIVE ? -1 : 1;
        g->live_remaining += delta;
        g->blank_remaining -= delta;
        g->shells[cursor] = before == GP_LIVE ? GP_BLANK : GP_LIVE;
        for (int a=0; a<2; ++a)
            if (g->knowledge[a][cursor] != GP_UNKNOWN_SHELL) g->knowledge[a][cursor] = g->shells[cursor];
        break;
    }
    case GP_HANDSAW: g->sawed = true; break;
    case GP_HANDCUFFS:
        g->cuffed[1-actor] = true;
        g->cuff_skipped[1-actor] = false;
        break;
    default: return false;
    }
    g->inventory[actor][action->slot] = GP_ITEM_NONE;
    if (action->stolen_slot >= 0) g->inventory[1-actor][action->stolen_slot] = GP_ITEM_NONE;
    action->resolved = true;
    return true;
}

bool gp_finish_item(GpGame *g, uint32_t token) {
    if (!valid(g) || g->phase != GP_ITEM || token != g->item.token || !g->item.resolved) return false;
    if (!advance_round(g)) g->phase = g->turn == GP_PLAYER ? GP_PLAYER_TURN : GP_DEALER_TURN;
    return true;
}

static bool wants_item(const GpGame *g, GpItem k, GpShell known, bool has_cigs) {
    switch (k) {
    case GP_MAGNIFIER: return known == GP_UNKNOWN_SHELL && g->shell_count > 1;
    case GP_CIGARETTES: return g->health[GP_DEALER] < g->max_health && !g->wire_cut[GP_DEALER];
    case GP_MEDICINE: return !has_cigs && g->health[GP_DEALER] > 1 && g->health[GP_DEALER] < g->max_health;
    case GP_BEER: return known != GP_LIVE && g->shell_count > 1;
    case GP_HANDCUFFS: return g->shell_count > 1;
    case GP_HANDSAW: return known == GP_LIVE;
    case GP_PHONE: return g->shell_count > 2;
    case GP_INVERTER: return known == GP_BLANK;
    default: return false;
    }
}

bool gp_dealer_item(const GpGame *g, int *slot, int *stolen_slot) {
    if (!slot || !stolen_slot || gp_dealer_target(g) == GP_NO_ACTOR) return false;
    int adrenaline = -1, saw = -1, stolen_saw = -1;
    bool has_cigs = false;
    GpShell known = dealer_known(g);
    for (int i=0; i<GP_ITEM_SLOTS; ++i) {
        if (g->inventory[GP_DEALER][i] == GP_ADRENALINE) adrenaline = i;
        if (g->inventory[GP_DEALER][i] == GP_CIGARETTES) has_cigs = true;
    }
    for (int side=GP_DEALER; side>=GP_PLAYER; --side) {
        if (side == GP_PLAYER && adrenaline < 0) break;
        for (int i=0; i<GP_ITEM_SLOTS; ++i) {
            int own = side == GP_DEALER ? i : adrenaline;
            int stolen = side == GP_DEALER ? -1 : i;
            if (!gp_can_item(g, own, stolen)) continue;
            GpItem k = g->inventory[side][i];
            if (k == GP_HANDSAW && saw < 0) { saw = own; stolen_saw = stolen; }
            if (wants_item(g, k, known, has_cigs)) {
                *slot = own;
                *stolen_slot = stolen;
                return true;
            }
        }
    }
    if (saw < 0 || known != GP_UNKNOWN_SHELL || !g->dealer_coin) return false;
    *slot = saw;
    *stolen_slot = stolen_saw;
    return true;
}
