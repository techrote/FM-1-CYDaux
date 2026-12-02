#include "fm1/population_session.hpp"
#include <cassert>
#include <cstdio>
using namespace fm1;
using namespace fm1::population;
extern "C" {
int actual_init();
size_t actual_receive(const uint8_t*,size_t,uint32_t,uint8_t*);
unsigned actual_pcm();
void actual_tick(uint32_t);
void actual_disconnect();
}
using Exchange = size_t (*)(const uint8_t*,size_t,uint32_t,uint8_t*);
static Exchange transport=actual_receive;
extern "C" void set_framed_transport(Exchange exchange) {
    transport=exchange?exchange:actual_receive;
}
extern "C" int run_framed_controller(int argc,char** argv) {
    assert(argc==2);
    const bool herald=argv[1][0]=='h';
    const auto profile=herald?CandidateProfile::Herald:CandidateProfile::Chimeravox;
    assert(actual_init());
    CandidateSession s;
    uint32_t now=10;
    assert(s.begin(profile,42));
    auto exchange=[&](const MidiMessage& m,Reply expected) {
        assert(m.size && s.pending());
        uint8_t out[63]{};
        const size_t n=transport(m.data.data(),m.size,now,out);
        assert(n>=15 && n<=sizeof out);
        // A wrong-session reply cannot consume the live request.
        auto id=out[7]; out[7]^=1;
        assert(s.receive(out,n,now)==Reply::Invalid && s.pending());
        out[7]=id;
        assert(s.receive(out,n,now)==expected && !s.pending());
        assert(s.receive(out,n,now)==Reply::Invalid);
        ++now;
    };
    exchange(s.discover(now),Reply::Identity);
    assert(s.ready() && s.source()==CompanionSource::NativeEngine);
    exchange(s.applied(0,now),Reply::NotReady);
    assert(!s.currentKnown());
    if(herald) {
        assert(!s.parameter(0,127,now).size && !s.chunk(1,0,"AA1",3,now).size);
        exchange(s.canonical(1,now),Reply::Unseen);
        exchange(s.herald(Event{1,1,2,3,3,65535,0},4,84,200,36,now),Reply::Admitted);
        assert(s.admission()==Admission::Queued);
        exchange(s.canonical(1,now),Reply::Observed);
        assert(s.canonicalKnown() && s.canonicalState().event.revision==65535);
    } else {
        assert(!s.canonical(1,now).size);
        exchange(s.parameter(6,127,now),Reply::Admitted);
        assert(s.admission()==Admission::Accepted);
        exchange(s.chunk(1,0,"AA1 IY2",7,now),Reply::Admitted);
        exchange(s.commit(1,7,now),Reply::Admitted);
        assert(s.admission()==Admission::Queued);
    }
    const auto audible=actual_pcm();
    assert(audible>0);
    exchange(s.applied(0,now),Reply::Observed);
    assert(s.currentKnown() && s.current().active && s.current().controls[6]==84 &&
           s.current().origin==Origin::Current);
    exchange(s.applied(1,now),Reply::Observed);
    assert(s.historyKnown() && s.history().valid && s.history().origin==Origin::Current);
    assert(s.history().hasEvent==herald);
    if(herald) assert(s.history().event.revision==65535);
    // Candidate operations require explicit codec opt-in; legacy decoder must refuse.
    const auto pending=s.applied(0,now);
    CompanionPacket packet;
    assert(pending.size && !decodeCompanion(pending.data.data(),pending.size,packet));
    assert(decodeCompanion(pending.data.data(),pending.size,packet,true));
    assert(!s.panic(now).size); // one outstanding operation, never duplicate
    exchange(pending,Reply::Observed);
    exchange(s.panic(now),Reply::Admitted);
    assert(actual_pcm()==0);
    exchange(s.applied(0,now),Reply::Observed);
    assert(!s.current().active);
    const auto lost=s.applied(1,now);
    assert(lost.size);
    uint8_t delayed[63]{};
    const size_t n=transport(lost.data.data(),lost.size,now,delayed);
    now+=kCompanionTimeoutMs;
    assert(s.receive(delayed,n,now)==Reply::Invalid && !s.ready() && !s.historyKnown());
    assert(!s.discover(now).size && !s.begin(profile,42));
    now+=500;
    actual_tick(now);
    assert(s.begin(profile,43));
    exchange(s.discover(now),Reply::Identity);
    exchange(s.applied(1,now),Reply::NotReady);
    assert(actual_pcm()==0);
    exchange(s.applied(1,now),Reply::Observed);
    assert(s.historyKnown() && s.history().valid && s.history().origin==Origin::Retired);
    actual_disconnect();
    s.retire();
    assert(!s.panic(now).size && !s.currentKnown() && !s.historyKnown());
    assert(actual_pcm()==0);
    std::printf("FRAMED_CONTROLLER_PASS profile=%s nonzero_samples=%u\n",argv[1],audible);
    return 0;
}
#ifndef POP_FRAMED_LIBRARY
int main(int argc,char** argv) { return run_framed_controller(argc,argv); }
#endif
