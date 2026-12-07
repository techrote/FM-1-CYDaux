#include "fm1/population_radio.hpp"
#include <cassert>
using namespace fm1;
using namespace fm1::population;
int main() {
    const auto source=CompanionSource::EmulatedFirmware;
    for(const auto profile:{CandidateProfile::Chimeravox,CandidateProfile::Herald}) {
        CandidateRadio radio;
        uint32_t now=0, generation=1;
        assert(!radio.startNext(profile,source,generation,now));
        assert(radio.seedSessionSequence(100));
        assert(!radio.seedSessionSequence(500));
        unsigned sends=0;
        uint32_t observed=0;
        auto send=[&](const MidiMessage& m) {
            CompanionPacket p; assert(decodeCompanion(m.data.data(),m.size,p,true));
            assert(p.op==CompanionOp::Discover); observed=p.session; ++sends; return true;
        };
        for(unsigned i=0;i<40;++i) {
            assert(radio.startNext(profile,source,generation,now));
            assert(!radio.ready(generation+1,false,now));
            assert(!radio.ready(generation,true,now));
            assert(radio.pump(now,send)&&sends==i);
            assert(radio.lost(generation++,now)); now+=1600;
            assert(radio.startNext(profile,source,generation,now));
            assert(radio.ready(generation,false,now));
            assert(radio.pump(now,send)&&sends==i+1);
            assert(observed==101+i);
            assert(radio.lost(generation++,now)); now+=1600;
        }
        // An ambiguous send is consumed; successful readiness without a pump
        // is also consumed, conservatively preventing any reuse after readiness.
        assert(radio.startNext(profile,source,generation,now));
        assert(radio.ready(generation,false,now));
        assert(!radio.pump(now,[&](const MidiMessage& m){send(m);return false;}));
        assert(observed==141);
        assert(radio.lost(generation++,now)); now+=1600;
        assert(radio.startNext(profile,source,generation,now));
        assert(radio.ready(generation,false,now));
        assert(radio.lost(generation++,now)); now+=1600;
        assert(radio.startNext(profile,source,generation,now));
        assert(radio.ready(generation,false,now));
        assert(radio.pump(now,send)&&observed==143);
        assert(!radio.pump(now+1000,send)); // Discovery timeout retires the session.
        assert(radio.lost(generation++,now+1000)); now+=2600;
        assert(radio.startNext(profile,source,generation,now));
        assert(radio.ready(generation,false,now));
        assert(radio.pump(now,send)&&observed==144);
        CandidateRadio wrap;
        assert(wrap.seedSessionSequence(kCompanionSessionMask-1));
        assert(wrap.startNext(profile,source,1,0));
        assert(wrap.ready(1,false,0));
        assert(wrap.pump(0,send)&&observed==kCompanionSessionMask);
        assert(wrap.lost(1,1));
        assert(wrap.startNext(profile,source,2,1601));
        assert(wrap.lost(2,1602));
        assert(wrap.startNext(profile,source,3,3202));
        assert(wrap.ready(3,false,3202));
        assert(wrap.pump(3202,send)&&observed==1);
    }
}
