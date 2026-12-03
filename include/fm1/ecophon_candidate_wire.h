#pragma once
#include "fm1/eco_edit_session.h"
#include <stddef.h>

/* #142 joint-review CY1 payloads. Not a registry or authorization. Only use
 * after an explicit Ecophon candidate scope; never in the speech/legacy scope. */
enum { CYD_ECO_WIRE_SUBMIT=5, CYD_ECO_WIRE_SUBMIT_REPLY=13,
       CYD_ECO_WIRE_POLL=14, CYD_ECO_WIRE_POLL_REPLY=15,
       CYD_ECO_WIRE_ACK=16, CYD_ECO_WIRE_ACK_REPLY=17 };
static inline void cyd_eco_wire_put_ticket(uint8_t *p,uint32_t ticket) {
    for(unsigned i=0;i<5;++i)p[i]=(uint8_t)((ticket>>(7u*i))&127u);
}
static inline uint32_t cyd_eco_wire_ticket(const uint8_t *p) {
    if(p[4]>15u)return 0;
    uint32_t ticket=0;
    for(unsigned i=0;i<5;++i){if(p[i]>127u)return 0;ticket|=(uint32_t)p[i]<<(7u*i);}
    return ticket;
}
static inline int cyd_eco_wire_valid(unsigned op,const uint8_t *p,size_t n) {
    size_t expected;
    switch(op){
    case CYD_ECO_WIRE_SUBMIT: expected=12;break;
    case CYD_ECO_WIRE_POLL:case CYD_ECO_WIRE_ACK:expected=5;break;
    case CYD_ECO_WIRE_SUBMIT_REPLY:case CYD_ECO_WIRE_POLL_REPLY:case CYD_ECO_WIRE_ACK_REPLY:expected=6;break;
    default:return 0;
    }
    if(!p||n!=expected||!cyd_eco_wire_ticket(p))return 0;
    if(op==CYD_ECO_WIRE_SUBMIT)
        return p[5]<=CYD_ECO_TAKEOVER&&p[6]<=127u&&p[7]<=1u&&p[8]<=127u&&p[9]<=1u&&p[10]<=127u&&p[11]<=1u;
    if(op==CYD_ECO_WIRE_ACK_REPLY)return p[5]==1u;
    if(op==CYD_ECO_WIRE_SUBMIT_REPLY||op==CYD_ECO_WIRE_POLL_REPLY)return p[5]>=CYD_ECO_BUSY&&p[5]<=CYD_ECO_RETIRED;
    return 1;
}
static inline int cyd_eco_wire_submit(const CydEcoEdit *e,uint8_t *p) {
    if(!e||!p||!e->ticket||e->intent>CYD_ECO_TAKEOVER)return 0;
    cyd_eco_wire_put_ticket(p,e->ticket);p[5]=e->intent;
    p[6]=e->fertility&127u;p[7]=e->fertility>>7;
    p[8]=e->sharing&127u;p[9]=e->sharing>>7;
    p[10]=e->pressure&127u;p[11]=e->pressure>>7;return 1;
}
