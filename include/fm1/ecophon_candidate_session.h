#pragma once
#include "fm1/ecophon_candidate_wire.h"
#include <string.h>

/* Foreground-only decoded CY1 adapter. Caller supplies authenticated peer,
 * local generation and freshly allocated wire session after transport readiness.
 * The existing scoped codec owns framing. No implicit connection or replay. */
enum { CYD_ECO_ID=8, CYD_ECO_CAP=1024, CYD_ECO_REPLY_MS=750, CYD_ECO_IDLE_MS=1200 };
typedef struct {
    uint32_t session;
    uint16_t sequence;
    uint8_t op, major, minor, size, payload[12];
} CydEcoLinkFrame;
typedef struct {
    CydEcoEditSession edit;
    uint32_t session, next_sequence, since, last;
    uint16_t waiting_sequence;
    uint8_t source, ready, waiting_op;
} CydEcoLink;

static inline void cyd_eco_link_close(CydEcoLink *s) {
    cyd_eco_close(&s->edit);s->ready=0;s->waiting_op=0;
}
static inline int cyd_eco_link_open(CydEcoLink *s,uint32_t generation,uint32_t peer,
                                   uint32_t session,unsigned source,uint32_t now) {
    if(!session||session>0x0fffffffu||session==s->session||source<1||source>3||
       !cyd_eco_open(&s->edit,generation,peer))return 0;
    s->session=session;s->source=(uint8_t)source;s->next_sequence=0;
    s->since=s->last=now;s->ready=0;s->waiting_op=0;return 1;
}
/* Deliberately retire before reusing a sequence in the same session. The caller
 * must close/drain the remote endpoint and acquire a new wire session. */
static inline void cyd_eco_link_tick(CydEcoLink *s,uint32_t now) {
    if(s->edit.phase==CYD_ECO_OFFLINE)return;
    if((s->waiting_op&&(uint32_t)(now-s->since)>=CYD_ECO_REPLY_MS)||
       (uint32_t)(now-s->last)>=CYD_ECO_IDLE_MS||(!s->waiting_op&&s->next_sequence>16383u))
        cyd_eco_link_close(s);
}
static inline int cyd_eco_link_begin(CydEcoLink *s,unsigned f,unsigned sh,unsigned p,unsigned intent,uint32_t now) {
    cyd_eco_link_tick(s,now);
    return s->ready&&!s->waiting_op&&cyd_eco_begin(&s->edit,f,sh,p,intent);
}
/* Taking a frame reserves the sequence before transport send. Failed or
 * ambiguous submission must close the link; do not requeue the frame. */
static inline int cyd_eco_link_next(CydEcoLink *s,CydEcoLinkFrame *out,uint32_t now) {
    CydEcoEdit e;
    cyd_eco_link_tick(s,now);
    if(!out||s->edit.phase==CYD_ECO_OFFLINE||s->waiting_op)return 0;
    memset(out,0,sizeof *out);out->major=1;out->session=s->session;
    if(!s->ready){out->op=1;out->size=1;out->payload[0]=CYD_ECO_ID;}
    else if(cyd_eco_take(&s->edit,&e)){
        out->op=CYD_ECO_WIRE_SUBMIT;out->size=12;
        if(!cyd_eco_wire_submit(&e,out->payload)){cyd_eco_link_close(s);return 0;}
    }else if(s->edit.phase==CYD_ECO_PENDING){
        out->op=CYD_ECO_WIRE_POLL;out->size=5;cyd_eco_wire_put_ticket(out->payload,s->edit.edit.ticket);
    }else if(cyd_eco_ack_request(&s->edit,&e)){
        out->op=CYD_ECO_WIRE_ACK;out->size=5;cyd_eco_wire_put_ticket(out->payload,e.ticket);
    }else return 0;
    out->sequence=(uint16_t)s->next_sequence++;
    s->waiting_sequence=out->sequence;s->waiting_op=out->op;s->since=now;return 1;
}
/* Accept only an already decoded packet from the authenticated route. The
 * source tag is compared at Identity, not treated as authentication. */
static inline int cyd_eco_link_receive(CydEcoLink *s,uint32_t generation,uint32_t peer,
                                       const CydEcoLinkFrame *p,uint32_t now) {
    /* Allow the final unique sequence's reply; retire before any further send. */
    if(s->edit.phase!=CYD_ECO_OFFLINE&&((s->waiting_op&&(uint32_t)(now-s->since)>=CYD_ECO_REPLY_MS)||
       (uint32_t)(now-s->last)>=CYD_ECO_IDLE_MS))cyd_eco_link_close(s);
    if(!p||!s->waiting_op||generation!=s->edit.edit.generation||peer!=s->edit.edit.peer||
       p->session!=s->session||p->sequence!=s->waiting_sequence||p->major!=1||p->minor!=0)return 0;
    if(p->op==9&&p->size==1&&p->payload[0]>=1&&p->payload[0]<=7){cyd_eco_link_close(s);return 1;}
    if(s->waiting_op==1){
        if(p->op!=2||p->size!=6||p->payload[0]!=CYD_ECO_ID||p->payload[1]!=1||p->payload[2]!=0||
           p->payload[3]!=0||p->payload[4]!=8||p->payload[5]!=s->source)return 0;
        s->ready=1;
    }else{
        unsigned want=s->waiting_op==CYD_ECO_WIRE_SUBMIT?CYD_ECO_WIRE_SUBMIT_REPLY:
                      s->waiting_op==CYD_ECO_WIRE_POLL?CYD_ECO_WIRE_POLL_REPLY:CYD_ECO_WIRE_ACK_REPLY;
        if(p->op!=want||!cyd_eco_wire_valid(p->op,p->payload,p->size)||
           cyd_eco_wire_ticket(p->payload)!=s->edit.edit.ticket)return 0;
        if(want==CYD_ECO_WIRE_ACK_REPLY){
            if(!cyd_eco_ack_confirm(&s->edit,generation,peer,s->edit.edit.ticket))return 0;
        }else if(!cyd_eco_result(&s->edit,generation,peer,s->edit.edit.ticket,p->payload[5]))return 0;
    }
    s->waiting_op=0;s->last=s->since;return 1;
}
