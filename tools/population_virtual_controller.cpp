// Common controller exercised against actual emulated USB through the bridge.
#include "fm1/population_session.hpp"
#include <array>
#include <cassert>
#include <cstdint>
#include <iomanip>
#include <iostream>
#include <string>
using namespace fm1;
using namespace fm1::population;
static unsigned nibble(char c) {
    if(c>='0' && c<='9') return unsigned(c-'0');
    assert(c>='a' && c<='f'); return unsigned(c-'a'+10);
}
int main(int argc,char** argv) {
    assert(argc==2);
    const bool herald=std::string(argv[1])=="semantic_herald";
    assert(herald || std::string(argv[1])=="chimeravox");
    CandidateSession s;
    uint32_t now=0;
    assert(bool(std::cin>>now));
    const auto profile=herald?CandidateProfile::Herald:CandidateProfile::Chimeravox;
    auto request=[&](const MidiMessage& m,Reply expected) {
        assert(m.size && s.pending());
        std::cout<<"MIDI ";
        for(unsigned i=0;i<m.size;++i)
            std::cout<<std::hex<<std::setw(2)<<std::setfill('0')<<unsigned(m.data[i]);
        std::cout<<std::dec<<std::endl;
        std::string hex; assert(bool(std::cin>>now>>hex));
        std::array<uint8_t,63> b{};
        assert(hex.size()>=30 && hex.size()%2==0 && hex.size()<=b.size()*2);
        for(unsigned i=0;i<hex.size()/2;++i)
            b[i]=uint8_t(16*nibble(hex[2*i])+nibble(hex[2*i+1]));
        assert(s.receive(b.data(),hex.size()/2,now)==expected && !s.pending());
        assert(s.receive(b.data(),hex.size()/2,now)==Reply::Invalid);
    };
    auto advance=[&](unsigned ms,unsigned& tail) {
        std::cout<<"ADVANCE "<<ms<<std::endl;
        unsigned samples,nonzero;
        assert(bool(std::cin>>now>>samples>>nonzero>>tail));
        assert(samples>0 && nonzero<=samples && tail<=nonzero);
        return nonzero;
    };
    assert(s.begin(profile,42));
    request(s.discover(now),Reply::Identity);
    assert(s.ready() && s.source()==CompanionSource::EmulatedFirmware);
    if(herald) {
        request(s.herald(Event{1,3,2,3,3,65535,0},4,84,200,36,now),Reply::Admitted);
        assert(s.admission()==Admission::Queued);
        request(s.canonical(3,now),Reply::Observed);
        assert(s.canonicalKnown() && s.canonicalState().event.revision==65535);
    } else {
        request(s.parameter(6,127,now),Reply::Admitted);
        assert(s.admission()==Admission::Accepted);
        const char phrase[]="AA1 IY2 UW1 OW2 AA1 IY2 UW1";
        request(s.chunk(1,0,phrase,sizeof phrase-1,now),Reply::Admitted);
        request(s.commit(1,sizeof phrase-1,now),Reply::Admitted);
        assert(s.admission()==Admission::Queued);
    }
    unsigned tail=0;
    assert(advance(160,tail)>256);
    request(s.applied(0,now),Reply::Observed);
    assert(s.currentKnown() && s.current().controls[6]==84 &&
           s.current().owner==(herald?36:84) && s.current().origin==Origin::Current);
    request(s.applied(1,now),Reply::Observed);
    assert(s.historyKnown() && s.history().valid && s.history().hasEvent==herald &&
           s.history().origin==Origin::Current);
    if(herald) assert(s.history().event.revision==65535);
    request(s.panic(now),Reply::Admitted);
    advance(150,tail); assert(tail==0);
    request(s.applied(0,now),Reply::Observed);
    assert(!s.current().active);
    advance(1650,tail); s.tick(now);
    assert(!s.ready() && !s.currentKnown() && !s.panic(now).size);
    assert(s.begin(profile,43));
    request(s.discover(now),Reply::Identity);
    assert(s.source()==CompanionSource::EmulatedFirmware);
    // A fresh socket/session must be musically usable, not merely panic-able.
    // Use a new source/revision or new phrase rather than replay the retired request.
    if(herald) {
        request(s.herald(Event{1,2,2,2,2,1,0},1,60,125,48,now),Reply::Admitted);
        assert(s.admission()==Admission::Queued);
        request(s.canonical(2,now),Reply::Observed);
        assert(s.canonicalKnown() && s.canonicalState().event.source==2 &&
               s.canonicalState().event.revision==1);
    } else {
        request(s.parameter(6,64,now),Reply::Admitted);
        const char phrase[]="OW1 AA1 IY1 UW1 OW1 AA1 IY1";
        request(s.chunk(1,0,phrase,sizeof phrase-1,now),Reply::Admitted);
        request(s.commit(1,sizeof phrase-1,now),Reply::Admitted);
        assert(s.admission()==Admission::Queued);
    }
    assert(advance(450,tail)>256);
    request(s.applied(1,now),Reply::Observed);
    assert(s.historyKnown() && s.history().valid && s.history().hasEvent==herald &&
           s.history().origin==Origin::Current);
    if(herald) assert(s.history().event.source==2 && s.history().event.revision==1);
    request(s.panic(now),Reply::Admitted);
    advance(150,tail); assert(tail==0);
    std::cout<<"PASS "<<argv[1]<<std::endl;
}
