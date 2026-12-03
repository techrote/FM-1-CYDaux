#pragma once
#include <stdint.h>

/* Local companion correlation, not a wire ABI. The transport owns authenticated
 * peer identity, generation mapping, timeout and scheduling. No DSP, allocation,
 * optimistic telemetry or automatic resend. Zero-init once per local lifetime. */
typedef enum { CYD_ECO_SET, CYD_ECO_TAKEOVER } CydEcoIntent;
typedef enum { CYD_ECO_OFFLINE, CYD_ECO_IDLE, CYD_ECO_READY, CYD_ECO_AWAITING,
               CYD_ECO_PENDING, CYD_ECO_ACK_WAIT } CydEcoPhase;
typedef enum { CYD_ECO_INVALID, CYD_ECO_BUSY, CYD_ECO_QUEUED, CYD_ECO_APPLIED,
               CYD_ECO_UNCHANGED, CYD_ECO_REFUSED, CYD_ECO_HOME,
               CYD_ECO_RETIRED } CydEcoOutcome;
typedef struct {
    uint32_t generation, peer, ticket;
    uint8_t fertility, sharing, pressure, intent;
} CydEcoEdit;
typedef struct {
    CydEcoEdit edit;
    uint8_t phase, terminal;
} CydEcoEditSession;

static inline int cyd_eco_open(CydEcoEditSession *s, uint32_t generation, uint32_t peer) {
    if(s->phase!=CYD_ECO_OFFLINE||!generation||generation<=s->edit.generation||!peer)return 0;
    s->edit.generation=generation;s->edit.peer=peer;s->edit.ticket=0;
    s->phase=CYD_ECO_IDLE;s->terminal=CYD_ECO_INVALID;return 1;
}
/* Never replay an unconfirmed edit after disconnect. The target-side transport
 * must separately retire/drain the corresponding transaction before reopening. */
static inline void cyd_eco_close(CydEcoEditSession *s) {
    s->phase=CYD_ECO_OFFLINE;s->terminal=CYD_ECO_INVALID;
}
static inline int cyd_eco_begin(CydEcoEditSession *s,unsigned f,unsigned sharing,unsigned p,unsigned intent) {
    if(s->phase!=CYD_ECO_IDLE||s->edit.ticket==UINT32_MAX||f>255u||sharing>255u||p>255u||
       (intent!=CYD_ECO_SET&&intent!=CYD_ECO_TAKEOVER))return 0;
    ++s->edit.ticket;s->edit.fertility=(uint8_t)f;s->edit.sharing=(uint8_t)sharing;
    s->edit.pressure=(uint8_t)p;s->edit.intent=(uint8_t)intent;
    s->phase=CYD_ECO_READY;s->terminal=CYD_ECO_INVALID;return 1;
}
/* A second transmission is available ONLY following explicit matching BUSY.
 * An ambiguous timeout requires transport-owned retirement, not local retry. */
static inline int cyd_eco_take(CydEcoEditSession *s,CydEcoEdit *out) {
    if(s->phase!=CYD_ECO_READY||!out)return 0;
    *out=s->edit;s->phase=CYD_ECO_AWAITING;return 1;
}
static inline int cyd_eco_matches(const CydEcoEditSession *s,uint32_t generation,uint32_t peer,uint32_t ticket) {
    return generation&&generation==s->edit.generation&&peer&&peer==s->edit.peer&&ticket&&ticket==s->edit.ticket;
}
/* Return 1 only for a newly accepted response, 2 for a duplicate observation,
 * 0 for stale/invalid response. Terminal is event-time, never live telemetry. */
static inline int cyd_eco_result(CydEcoEditSession *s,uint32_t generation,uint32_t peer,uint32_t ticket,unsigned result) {
    if(!cyd_eco_matches(s,generation,peer,ticket)||result>CYD_ECO_RETIRED)return 0;
    if(s->phase==CYD_ECO_ACK_WAIT)return result==s->terminal?2:0;
    if(s->phase!=CYD_ECO_AWAITING&&s->phase!=CYD_ECO_PENDING)return 0;
    if(result==CYD_ECO_INVALID){cyd_eco_close(s);return 1;}
    if(result==CYD_ECO_BUSY){
        if(s->phase!=CYD_ECO_AWAITING)return 0;
        s->phase=CYD_ECO_READY;return 1;
    }
    if(result==CYD_ECO_QUEUED){
        if(s->phase==CYD_ECO_PENDING)return 2;
        s->phase=CYD_ECO_PENDING;return 1;
    }
    s->terminal=(uint8_t)result;s->phase=CYD_ECO_ACK_WAIT;return 1;
}
/* Terminal acknowledgement is a separate exchange. Until confirmed, the
 * request stays immutable and a second edit is blocked. */
static inline int cyd_eco_ack_request(const CydEcoEditSession *s,CydEcoEdit *out) {
    if(s->phase!=CYD_ECO_ACK_WAIT||!out)return 0;
    *out=s->edit;return 1;
}
static inline int cyd_eco_ack_confirm(CydEcoEditSession *s,uint32_t generation,uint32_t peer,uint32_t ticket) {
    if(s->phase!=CYD_ECO_ACK_WAIT||!cyd_eco_matches(s,generation,peer,ticket))return 0;
    s->phase=CYD_ECO_IDLE;s->terminal=CYD_ECO_INVALID;return 1;
}
