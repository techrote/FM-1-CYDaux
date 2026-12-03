#include "fm1/eco_edit_session.h"
#include <cassert>
#include <cstdio>
int main(){
    CydEcoEditSession s{}; CydEcoEdit e{},retry{};
    assert(!cyd_eco_begin(&s,0,0,255,CYD_ECO_TAKEOVER));
    assert(!cyd_eco_open(&s,0,1));assert(!cyd_eco_open(&s,1,0));
    assert(cyd_eco_open(&s,1,7));assert(!cyd_eco_open(&s,2,8));
    assert(!cyd_eco_begin(&s,256,0,255,CYD_ECO_TAKEOVER));
    assert(!cyd_eco_begin(&s,0,0,255,2));
    assert(cyd_eco_begin(&s,0,0,255,CYD_ECO_TAKEOVER));
    assert(cyd_eco_take(&s,&e));assert(e.ticket==1&&e.intent==CYD_ECO_TAKEOVER);
    assert(!cyd_eco_take(&s,&retry));assert(!cyd_eco_ack_request(&s,&retry));
    assert(!cyd_eco_result(&s,1,8,1,CYD_ECO_BUSY));
    assert(cyd_eco_result(&s,1,7,1,CYD_ECO_BUSY)==1);
    assert(cyd_eco_take(&s,&retry));assert(retry.ticket==e.ticket&&retry.fertility==e.fertility&&retry.sharing==e.sharing&&retry.pressure==e.pressure&&retry.intent==e.intent);
    assert(cyd_eco_result(&s,1,7,1,CYD_ECO_QUEUED)==1);
    assert(cyd_eco_result(&s,1,7,1,CYD_ECO_QUEUED)==2);
    assert(!cyd_eco_result(&s,1,7,1,CYD_ECO_BUSY));assert(!cyd_eco_take(&s,&retry));
    assert(!cyd_eco_begin(&s,255,220,0,CYD_ECO_SET));assert(!cyd_eco_ack_request(&s,&retry));
    for(unsigned r=CYD_ECO_APPLIED;r<=CYD_ECO_RETIRED;++r){
        const auto ticket=s.edit.ticket;
        assert(cyd_eco_result(&s,1,7,ticket,r)==1);
        assert(cyd_eco_result(&s,1,7,ticket,r)==2);
        assert(!cyd_eco_result(&s,1,7,ticket,CYD_ECO_QUEUED));
        assert(!cyd_eco_result(&s,1,7,ticket,255));
        assert(cyd_eco_ack_request(&s,&retry));assert(retry.ticket==ticket);
        assert(!cyd_eco_ack_confirm(&s,2,7,ticket));assert(!cyd_eco_ack_confirm(&s,1,7,ticket+1));
        assert(!cyd_eco_begin(&s,255,220,0,CYD_ECO_SET));
        assert(cyd_eco_ack_confirm(&s,1,7,ticket));assert(!cyd_eco_result(&s,1,7,ticket,r));
        assert(cyd_eco_begin(&s,255,220,0,CYD_ECO_SET));assert(cyd_eco_take(&s,&e));
    }
    // Ambiguous response never resends; reconnect is explicit and stale reply cannot apply.
    assert(!cyd_eco_take(&s,&retry));cyd_eco_close(&s);
    assert(!cyd_eco_open(&s,1,7));assert(cyd_eco_open(&s,2,8));
    assert(!cyd_eco_take(&s,&retry));assert(cyd_eco_begin(&s,1,2,3,CYD_ECO_SET));assert(cyd_eco_take(&s,&e));
    assert(e.ticket==1);assert(!cyd_eco_result(&s,1,7,1,CYD_ECO_APPLIED));
    assert(cyd_eco_result(&s,2,8,1,CYD_ECO_INVALID));assert(s.phase==CYD_ECO_OFFLINE);
    assert(cyd_eco_open(&s,3,9));s.edit.ticket=UINT32_MAX;assert(!cyd_eco_begin(&s,1,2,3,CYD_ECO_SET));
    std::printf("PASS local intent, explicit BUSY retry, pending vs terminal, duplicate/stale receipts, ack gate, ambiguous disconnect, exhaustion; tracker %zu bytes\n",sizeof s);
}
