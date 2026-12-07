#include "fm1/ecophon_framed_link.hpp"
#include <cassert>
#include <cstdio>
#include <cstring>
using namespace fm1;
static constexpr auto scope=CompanionFrameScope::EcophonCandidate;
static CompanionPacket decode(const MidiMessage& m) {
    CompanionPacket p{}; assert(decodeCompanion(m.data.data(),m.size,p,scope)); return p;
}
static MidiMessage reply(CompanionPacket p,unsigned op,unsigned status) {
    p.op=static_cast<CompanionOp>(op); p.size=6; p.payload[5]=uint8_t(status);
    return encodeCompanion(p,scope);
}
int main() {
    EcophonFramedLink link;
    unsigned sends=0; MidiMessage last{};
    auto send=[&](const MidiMessage& m){last=m;++sends;return true;};
    auto accept=[&](const MidiMessage& m,uint32_t now){return link.receive(1,7,m.data.data(),m.size,now);};
    assert(!link.open(1,7,81,true,0)); assert(link.open(1,7,81,false,0));
    assert(!link.ready()&&!link.begin(0,0,255,1,0));
    assert(link.pump(0,send)&&sends==1); auto discovery=decode(last);
    assert(discovery.sequence==0&&discovery.payload[0]==8);
    assert(link.pump(1,send)&&sends==1);
    discovery.op=CompanionOp::Identity; discovery.size=6; discovery.payload={8,1,0,0,8,2};
    auto identity=encodeCompanion(discovery,scope);
    auto bad=identity; bad.data[19]=3; // declared source, not authentication
    assert(!accept(bad,1)); assert(!link.receive(1,8,identity.data.data(),identity.size,1));
    assert(!link.receive(2,7,identity.data.data(),identity.size,1));
    assert(accept(identity,1)&&link.idle());
    assert(link.begin(255,220,0,CYD_ECO_TAKEOVER,2));
    assert(link.pump(19,send)&&sends==1); assert(link.pump(20,send)&&sends==2);
    auto request=decode(last); assert(request.size==12&&request.sequence==1);
    assert(request.payload[6]==127&&request.payload[7]==1&&request.payload[8]==92&&request.payload[9]==1);
    auto busy=reply(request,13,CYD_ECO_BUSY); assert(accept(busy,21));
    assert(!link.receipt().ticket&&!link.begin(0,0,255,1,22));
    assert(link.pump(39,send)&&sends==2); assert(link.pump(40,send)&&sends==3);
    auto retry=decode(last); assert(retry.sequence==2&&retry.payload==request.payload);
    assert(!accept(busy,41));
    auto queued=reply(retry,13,CYD_ECO_QUEUED); assert(accept(queued,41)&&!link.receipt().ticket);
    assert(link.pump(60,send)&&sends==4); auto poll=decode(last);
    assert(static_cast<unsigned>(poll.op)==14&&poll.size==5);
    auto applied=reply(poll,15,CYD_ECO_APPLIED); bad=applied; bad.data[14]=2;
    assert(!accept(bad,61)&&!link.receipt().ticket);
    assert(accept(applied,61)&&link.receipt().ticket==1&&link.receipt().outcome==CYD_ECO_APPLIED);
    assert(!link.receipt().acknowledged&&!link.begin(0,0,255,1,62));
    assert(link.pump(80,send)&&sends==5); auto ack=decode(last);
    assert(static_cast<unsigned>(ack.op)==16); auto ackReply=reply(ack,17,1);
    assert(accept(ackReply,81)&&link.idle()&&link.receipt().acknowledged);
    assert(!accept(ackReply,831)&&link.idle());
    assert(link.begin(0,0,255,1,832)&&!link.receipt().ticket);
    assert(!link.pump(832,[&](const MidiMessage&){return false;}));
    assert(!link.active()&&!link.pump(833,send));
    assert(!link.open(1,7,82,false,834)); assert(link.open(2,7,82,false,834));
    assert(link.pump(834,send)&&sends==6);
    assert(!accept(identity,835)); assert(!link.pump(1584,send)&&!link.active());
    // Send pacing and deadlines use unsigned modular elapsed time.
    assert(link.open(3,7,83,false,0xfffffff0u));
    assert(link.pump(0xfffffff0u,send)&&sends==7); auto d=decode(last);
    d.op=CompanionOp::Identity;d.size=6;d.payload={8,1,0,0,8,2};identity=encodeCompanion(d,scope);
    assert(link.receive(3,7,identity.data.data(),identity.size,0xfffffff1u));
    assert(link.begin(0,0,255,1,0xfffffff2u));
    assert(link.pump(3,send)&&sends==7); assert(link.pump(4,send)&&sends==8);
    auto malformed=reply(decode(last),13,CYD_ECO_QUEUED); malformed.data[malformed.size-1]=0;
    assert(!link.receive(3,7,malformed.data.data(),malformed.size,5));
    assert(!link.pump(754,send)&&!link.active());
    printf("PASS actual scoped frame lifecycle, pacing, event-time receipt, source/generation, stale ACK, send failure, timeout, wrap; adapter %zu bytes\n",sizeof link);
}
