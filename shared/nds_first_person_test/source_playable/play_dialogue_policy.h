#ifndef PLAY_DIALOGUE_POLICY_H
#define PLAY_DIALOGUE_POLICY_H
#include "play_dialogue.h"
#include "play_session.h"

typedef struct { uint32_t epoch,cycle,round;bool warned; } PlayDialoguePolicy;

/* Input facts are public/committed. Ammo preview and grants intentionally have
 * no dialogue. A low-health warning survives a presentation-ticket handoff,
 * but never a new game, major round or Double or Nothing cycle. */
static inline void play_dialogue_plan(PlayDialogue *message,PlayDialoguePolicy *policy,
    const PlayView *view,const PlayAction *action,const PlayEvent *event,
    uint32_t now,bool blocked,bool health_shown)
{
    const bool new_round=policy->epoch!=view->epoch || policy->cycle!=view->double_cycles ||
                         policy->round!=view->major_round;
    if(new_round){
        *policy=(PlayDialoguePolicy){view->epoch,view->double_cycles,view->major_round,false};
        memset(message,0,sizeof(*message));
    }
    const bool carry=!new_round && message->epoch==view->epoch &&
                     message->cue==PLAY_DIALOGUE_CAREFUL && play_dialogue_visible(message,now);
    if(carry)message->ticket=action->ticket.id;
    else play_dialogue_context(message,view->epoch,action->ticket.id);
    if(blocked){play_dialogue_cancel(message);return;}
    const bool current=action->ticket.id && event->action.ticket.epoch==view->epoch &&
                       event->action.ticket.id==action->ticket.id;
    if(current && event->action.kind==PLAY_ACTION_SHOT && event->action.target==GP_PLAYER &&
       event->shell==GP_LIVE && event->damage && event->health[GP_PLAYER]==1 &&
       !view->wire_cut[GP_PLAYER] && !event->wire_cut_now[GP_PLAYER] && health_shown && !policy->warned) {
        if(play_dialogue_offer(message,PLAY_DIALOGUE_CAREFUL,BR_EN_CAREFUL,now,180))policy->warned=true;
    }
    if(carry || message->cue==PLAY_DIALOGUE_CAREFUL)return;
    if(!current || event->action.kind!=PLAY_ACTION_ITEM)return;
    char text[PLAY_DIALOGUE_TEXT_BYTES];
    if(event->action.actor==GP_PLAYER && event->action.effect==GP_PHONE) {
        if(play_dialogue_phone(text,sizeof(text),event->shell_index,event->shell))
            play_dialogue_offer(message,PLAY_DIALOGUE_PHONE,text,now,180);
    } else if(event->action.actor==GP_DEALER && event->action.effect==GP_MAGNIFIER) {
        play_dialogue_offer(message,PLAY_DIALOGUE_INSPECTION,BR_EN_INTERESTING,now,180);
    }
}
#endif
