#include "fm1/companion.hpp"
#include "fm1/ecophon_candidate_wire.h"
#include <cassert>
#include <cstdio>
#include <cstring>
#include <initializer_list>

using namespace fm1;
int main(){
    constexpr auto scope=CompanionFrameScope::EcophonCandidate;
    CydEcoEditSession s{};assert(cyd_eco_open(&s,1,71));
    assert(cyd_eco_begin(&s,255,220,0,CYD_ECO_TAKEOVER));
    CydEcoEdit e{};assert(cyd_eco_take(&s,&e));
    CompanionPacket p{};p.session=71;p.sequence=16383;
    p.op=CompanionOp::SetParameter;p.size=12;
    assert(cyd_eco_wire_submit(&e,p.payload.data()));
    const uint8_t rain[]={0xf0,0x7d,'C','Y',1,0,5,71,0,0,0,127,127,12,1,0,0,0,0,1,127,1,92,1,0,0,0xf7};
    auto m=encodeCompanion(p,scope);assert(m.size==sizeof rain&&!memcmp(m.data.data(),rain,sizeof rain));
    CompanionPacket out{};assert(decodeCompanion(m.data.data(),m.size,out,scope));
    assert(out.session==71&&out.sequence==16383&&out.payload==p.payload);
    assert(!encodeCompanion(p).size&&!encodeCompanion(p,true).size);
    assert(!decodeCompanion(m.data.data(),m.size,out)&&!decodeCompanion(m.data.data(),m.size,out,true));
    auto malformed=m;malformed.data[21]=2;assert(!decodeCompanion(malformed.data.data(),malformed.size,out,scope));
    malformed=m;malformed.data[18]=16;assert(!decodeCompanion(malformed.data.data(),malformed.size,out,scope));
    for(unsigned v=0;v<256;++v){
        e.fertility=e.sharing=e.pressure=(uint8_t)v;assert(cyd_eco_wire_submit(&e,p.payload.data()));
        m=encodeCompanion(p,scope);assert(m.size&&decodeCompanion(m.data.data(),m.size,out,scope));
        for(unsigned i=6;i<12;i+=2)assert(unsigned(out.payload[i]|(out.payload[i+1]<<7))==v);
    }
    for(uint32_t ticket:{1u,127u,128u,16383u,16384u,0x0fffffffu,0xffffffffu}){
        for(unsigned op:{14u,16u}){
            p.op=static_cast<CompanionOp>(op);p.size=5;p.payload.fill(0);
            cyd_eco_wire_put_ticket(p.payload.data(),ticket);
            m=encodeCompanion(p,scope);assert(m.size&&decodeCompanion(m.data.data(),m.size,out,scope));
            assert(cyd_eco_wire_ticket(out.payload.data())==ticket&&!decodeCompanion(m.data.data(),m.size,out,true));
        }
    }
    p.size=6;p.payload.fill(0);cyd_eco_wire_put_ticket(p.payload.data(),1);
    for(unsigned op:{13u,15u,17u})for(unsigned status=0;status<=8;++status){
        p.op=static_cast<CompanionOp>(op);p.payload[5]=uint8_t(status);
        bool valid=op==17?status==1:status>=1&&status<=7;
        m=encodeCompanion(p,scope);assert(bool(m.size)==valid);
        if(valid)assert(decodeCompanion(m.data.data(),m.size,out,scope)&&!decodeCompanion(m.data.data(),m.size,out,true));
    }
    p.op=CompanionOp::SetParameter;p.size=2;p.payload.fill(0);
    assert(encodeCompanion(p).size&&encodeCompanion(p,true).size&&!encodeCompanion(p,scope).size);
    p.op=static_cast<CompanionOp>(13);p.size=1;p.payload[0]=1;
    m=encodeCompanion(p,true);assert(m.size&&decodeCompanion(m.data.data(),m.size,out,true)&&!decodeCompanion(m.data.data(),m.size,out,scope));
    p.op=CompanionOp::Panic;p.size=0;assert(encodeCompanion(p).size&&!encodeCompanion(p,scope).size);
    puts("Ecophon #142 scope: exact framing, 8-bit values, ticket limits, malformed data and legacy/speech separation PASS");
}
