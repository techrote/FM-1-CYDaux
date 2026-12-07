#include "fm1/ecophon_candidate_session.h"
#include <cassert>
#include <cstdio>
#include <initializer_list>
static CydEcoLinkFrame reply(CydEcoLinkFrame req,unsigned op,unsigned status){
    req.op=(uint8_t)op;req.size=6;req.payload[5]=(uint8_t)status;return req;
}
static void admit(CydEcoLink &s,uint32_t gen,uint32_t peer,uint32_t session,uint32_t now){
    CydEcoLinkFrame a{};assert(cyd_eco_link_open(&s,gen,peer,session,2,now));
    assert(!cyd_eco_link_begin(&s,0,0,255,1,now));assert(cyd_eco_link_next(&s,&a,now));
    assert(a.op==1&&a.payload[0]==8&&a.sequence==0);
    auto b=a;b.op=2;b.size=6;b.payload[0]=8;b.payload[1]=1;b.payload[2]=0;b.payload[3]=0;b.payload[4]=8;b.payload[5]=2;
    auto wrong=b;wrong.payload[4]=4;assert(!cyd_eco_link_receive(&s,gen,peer,&wrong,now));
    wrong=b;wrong.payload[5]=3;assert(!cyd_eco_link_receive(&s,gen,peer,&wrong,now));
    assert(!cyd_eco_link_receive(&s,gen+1,peer,&b,now));assert(!cyd_eco_link_receive(&s,gen,peer+1,&b,now));
    assert(cyd_eco_link_receive(&s,gen,peer,&b,now)&&s.ready);
}
int main(){
    CydEcoLink s{};CydEcoLinkFrame a{},b{};admit(s,1,9,71,0);
    assert(cyd_eco_link_begin(&s,255,220,0,1,1));assert(cyd_eco_link_next(&s,&a,1));
    assert(a.op==5&&a.size==12&&a.sequence==1);assert(!cyd_eco_link_next(&s,&b,1));
    b=reply(a,13,CYD_ECO_BUSY);auto bad=b;bad.sequence++;assert(!cyd_eco_link_receive(&s,1,9,&bad,2));
    bad=b;bad.payload[0]++;assert(!cyd_eco_link_receive(&s,1,9,&bad,2));
    assert(cyd_eco_link_receive(&s,1,9,&b,2));assert(cyd_eco_link_next(&s,&b,3));
    assert(b.sequence==2&&!memcmp(a.payload,b.payload,12));auto old=reply(a,13,CYD_ECO_APPLIED);
    assert(!cyd_eco_link_receive(&s,1,9,&old,4));a=reply(b,13,CYD_ECO_QUEUED);assert(cyd_eco_link_receive(&s,1,9,&a,4));
    assert(!cyd_eco_link_begin(&s,1,2,3,0,4));assert(cyd_eco_link_next(&s,&a,5)&&a.op==14);
    b=reply(a,15,CYD_ECO_APPLIED);bad=b;bad.op=13;assert(!cyd_eco_link_receive(&s,1,9,&bad,6));
    assert(cyd_eco_link_receive(&s,1,9,&b,6)&&s.edit.terminal==CYD_ECO_APPLIED);
    assert(!cyd_eco_link_begin(&s,1,2,3,0,6));assert(cyd_eco_link_next(&s,&a,7)&&a.op==16);
    b=reply(a,17,1);assert(cyd_eco_link_receive(&s,1,9,&b,8)&&s.edit.phase==CYD_ECO_IDLE);
    assert(cyd_eco_link_begin(&s,0,0,255,1,9));assert(cyd_eco_link_next(&s,&a,9));
    cyd_eco_link_tick(&s,759);assert(!s.ready&&!cyd_eco_link_next(&s,&b,759));
    assert(!cyd_eco_link_open(&s,2,9,71,2,760));admit(s,2,9,72,760);
    assert(!cyd_eco_link_receive(&s,1,9,&old,761));assert(!cyd_eco_link_next(&s,&b,761));
    cyd_eco_link_tick(&s,1960);assert(!s.ready);
    admit(s,3,9,73,0xfffffff0u);assert(cyd_eco_link_begin(&s,0,0,255,1,0xfffffff1u));
    assert(cyd_eco_link_next(&s,&a,0xfffffff1u));cyd_eco_link_tick(&s,0x2dfu);assert(!s.ready);
    admit(s,4,9,74,2000);s.next_sequence=16383;assert(cyd_eco_link_begin(&s,1,2,3,0,2001));
    assert(cyd_eco_link_next(&s,&a,2001)&&a.sequence==16383);cyd_eco_link_tick(&s,2002);assert(s.ready);
    b=reply(a,13,CYD_ECO_QUEUED);assert(cyd_eco_link_receive(&s,4,9,&b,2002));
    assert(!cyd_eco_link_next(&s,&a,2003)&&!s.ready);
    // A delayed duplicate ACK is not an outstanding response and must not
    // shorten or refresh the idle lease. Check both sides of each deadline.
    for(uint32_t start : {3000u, 0xffffff00u}) {
        CydEcoLink idle{};admit(idle,1,9,80,start);
        assert(cyd_eco_link_begin(&idle,255,220,0,1,start+1));
        assert(cyd_eco_link_next(&idle,&a,start+1));
        b=reply(a,13,CYD_ECO_APPLIED);assert(cyd_eco_link_receive(&idle,1,9,&b,start+2));
        assert(cyd_eco_link_next(&idle,&a,start+3)&&a.op==16);
        b=reply(a,17,1);assert(cyd_eco_link_receive(&idle,1,9,&b,start+4));
        const uint32_t sent=start+3;
        for(uint32_t elapsed : {749u,750u,751u,1199u}) {
            cyd_eco_link_tick(&idle,sent+elapsed);
            assert(!cyd_eco_link_receive(&idle,1,9,&b,sent+elapsed));
            assert(idle.ready&&idle.edit.phase==CYD_ECO_IDLE&&idle.last==sent);
        }
        assert(!cyd_eco_link_receive(&idle,1,9,&b,sent+1200u));
        assert(!idle.ready&&idle.edit.phase==CYD_ECO_OFFLINE);
    }
    // An actual outstanding reply still expires at 750 ms on receive.
    CydEcoLink pending{};admit(pending,1,9,81,5000);
    assert(cyd_eco_link_begin(&pending,0,0,255,1,5001));
    assert(cyd_eco_link_next(&pending,&a,5001));b=reply(a,13,CYD_ECO_APPLIED);
    assert(!cyd_eco_link_receive(&pending,1,9,&b,5751));
    assert(!pending.ready&&pending.edit.phase==CYD_ECO_OFFLINE);
    printf("PASS idle stale ACK boundaries and wrap, receive deadline;  identity/source/generation, immutable BUSY, queued/poll/terminal ACK, stale op/seq/ticket, timeout, idle, clock wrap, sequence exhaustion; adapter %zu bytes\n",sizeof s);
}
