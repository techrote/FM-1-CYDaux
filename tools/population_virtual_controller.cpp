// Common controller exercised against actual emulated USB through the bridge.
#include "fm1/population_link.hpp"
#include "fm1/ui.hpp"
#include <cstring>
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
    CandidateLink link;
    const auto& s=link.session();
    uint32_t generation=1;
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
        const auto reply=link.receive(generation,b.data(),hex.size()/2,now);
        assert(reply==expected && !s.pending());
        assert(link.receive(generation,b.data(),hex.size()/2,now)==Reply::Invalid);
    };
    auto advance=[&](unsigned ms,unsigned& tail) {
        std::cout<<"ADVANCE "<<ms<<std::endl;
        unsigned samples,nonzero;
        assert(bool(std::cin>>now>>samples>>nonzero>>tail));
        assert(samples>0 && nonzero<=samples && tail<=nonzero);
        return nonzero;
    };
    assert(link.begin(profile,CompanionSource::EmulatedFirmware,generation,42,now));
    request(link.take(now,false),Reply::Identity);
    assert(s.ready() && s.source()==CompanionSource::EmulatedFirmware);
    Ui ui(CandidateLink::action,&link);
    auto tap=[&](int x,int y) {
        link.tick(now);
        ui.touch(TouchPhase::Down,x,y,link.model());
        ui.touch(TouchPhase::Up,x,y,link.model());
    };
    auto flushSurface=[&](Reply expected) { request(link.take(now,false),expected); };
    auto htap=tap;
    auto hflush=flushSurface;
    if(herald) {
        for(int i=0;i<3;++i) htap(280,48); // source 3
        htap(280,110); htap(280,141); // urgency, certainty 3
        htap(120,220); // IDs
        for(int i=0;i<7;++i) htap(35,65); // revision saturates at 65535, no wrap
        assert(link.model().heraldFields[4]==65535);
        // Invalid reference on conflict blocks sending.
        htap(35,129); htap(80,180); assert(!link.take(now,false).size);
        htap(35,156); assert(link.model().heraldFields[5]==0);
        htap(200,220); // voice
        for(int i=0;i<3;++i) htap(280,48);
        for(int i=0;i<24;++i) htap(280,79);
        for(int i=0;i<75;++i) htap(280,110);
        for(int i=0;i<12;++i) htap(200,141);
        assert(link.model().heraldFields[6]==4 && link.model().heraldFields[7]==84 &&
               link.model().heraldFields[8]==200 && link.model().heraldFields[9]==36);
        htap(80,180); hflush(Reply::Admitted);
        assert(!link.take(now,false).size);
        assert(s.admission()==Admission::Queued);
        htap(280,220); htap(55,145); hflush(Reply::Observed);
        assert(s.canonicalKnown() && s.canonicalState().event.revision==65535);
        assert(std::string(link.model().heraldCanonical).find("REV65535")!=std::string::npos);
    } else {
        // Real common touchscreen hit testing, not direct parameter/text calls.
        tap(289,42); // second control bank
        // A real captured drag spans two request/receipt cycles. Start at
        // minimum, take the first frame, then move and release before its reply.
        ui.touch(TouchPhase::Down,15,125,link.model());
        auto first=link.take(now,false);
        assert(first.size);
        ui.touch(TouchPhase::Move,80,125,link.model());
        ui.touch(TouchPhase::Up,150,125,link.model());
        assert(!link.take(now,false).size);
        request(first,Reply::Admitted);
        flushSurface(Reply::Admitted); // latest released pitch reaches target
        assert(!link.take(now,false).size);
        assert(s.admission()==Admission::Accepted);
        tap(75,220); // TEXT page
        tap(25,180); // phonetic mode
        const char phrase[]="AA1 IY2 UW1 OW2 AA1 IY2 UW1";
        const char* rows[]={"QWERTYUIOP","ASDFGHJKL","ZXCVBNM012"};
        for(char c:std::string(phrase)) {
            if(c==' ') { tap(100,180); continue; }
            bool found=false;
            for(int row=0;row<3;++row) if(const char* p=std::strchr(rows[row],c)) {
                tap((row==1?20:5)+int(p-rows[row])*31+14,99+row*25);
                found=true; break;
            }
            assert(found);
        }
        assert(link.model().speechMode==1 && std::strcmp(link.model().speechText,phrase)==0);
        tap(289,180); // SEND
        assert(link.model().candidateBusy);
        flushSurface(Reply::Admitted);
        flushSurface(Reply::Admitted);
        assert(!link.model().candidateBusy && s.admission()==Admission::Queued);
        assert(!link.take(now,false).size); // no mutation replay
        tap(25,220); // PLAY
    }
    unsigned tail=0;
    assert(advance(160,tail)>256);
    if(herald) { htap(155,145); hflush(Reply::Observed); assert(std::string(link.model().heraldApplied).find("P84 RATE200")!=std::string::npos); }
    else { tap(130,220); assert(link.model().page==Page::XY); tap(55,178); flushSurface(Reply::Observed); assert(std::string(link.model().controls[2].display)=="84"); assert(std::string(link.model().candidateAudio).find("AUDIO SESSION")!=std::string::npos && std::string(link.model().candidateAudio).find("P84")!=std::string::npos); }
    assert(s.currentKnown() && s.current().controls[6]==84 &&
           s.current().owner==(herald?36:84) && s.current().origin==Origin::Current);
    if(herald) { htap(260,145); hflush(Reply::Observed); assert(std::string(link.model().heraldHistory).find("R65535")!=std::string::npos); }
    else { tap(155,178); flushSurface(Reply::Observed); assert(std::string(link.model().notice).find("START SESSION")!=std::string::npos); assert(std::string(link.model().candidateHistory).find("START SESSION")!=std::string::npos); }
    assert(s.historyKnown() && s.history().valid && s.history().hasEvent==herald &&
           s.history().origin==Origin::Current);
    if(herald) assert(s.history().event.revision==65535);
    if(herald) { htap(80,180); htap(240,180); hflush(Reply::Admitted); assert(!link.take(now,false).size); }
    else { tap(260,178); flushSurface(Reply::Admitted); }
    advance(150,tail); assert(tail==0);
    link.dispatch({ActionType::Refresh,int16_t(herald?1:0)}); flushSurface(Reply::Observed);
    assert(!s.current().active);
    if(!herald) assert(std::string(link.model().candidateAudio).find("AUDIO ABSENT")!=std::string::npos);
    advance(1650,tail); link.tick(now);
    assert(!s.ready() && !s.currentKnown() && link.needsClose() && !link.take(now,false).size);
    if(!herald) { link.tick(now); tap(260,178); assert(!link.take(now,false).size && !link.model().companionReady); assert(std::string(link.model().candidateAudio).find("READ")!=std::string::npos && std::string(link.model().candidateHistory).find("READ")!=std::string::npos); }
    if(herald) { link.tick(now); htap(80,180); assert(!link.take(now,false).size && !link.model().companionReady); }
    link.transportLost(generation,now); ++generation;
    assert(link.begin(profile,CompanionSource::EmulatedFirmware,generation,43,now));
    request(link.take(now,false),Reply::Identity);
    assert(s.source()==CompanionSource::EmulatedFirmware);
    // A fresh socket/session must be musically usable, not merely panic-able.
    // Use a new source/revision or new phrase rather than replay the retired request.
    if(herald) {
        htap(40,220); htap(200,48); htap(200,110); htap(200,141);
        htap(120,220);
        for(int i=0;i<7;++i) htap(35,92);
        assert(link.model().heraldFields[4]==1);
        htap(200,220);
        for(int i=0;i<3;++i) htap(200,48);
        for(int i=0;i<24;++i) htap(200,79);
        for(int i=0;i<75;++i) htap(200,110);
        for(int i=0;i<12;++i) htap(280,141);
        htap(80,180); hflush(Reply::Admitted);
        assert(s.admission()==Admission::Queued);
        htap(280,220); htap(55,145); hflush(Reply::Observed);
        assert(s.canonicalKnown() && s.canonicalState().event.source==2 &&
               s.canonicalState().event.revision==1);
    } else {
        link.dispatch({ActionType::SetControl,2,64}); flushSurface(Reply::Admitted);
        const char phrase[]="OW1 AA1 IY1 UW1 OW1 AA1 IY1";
        link.dispatch({ActionType::SpeechClear});
        for(char c:std::string(phrase)) link.dispatch({ActionType::SpeechKey,int16_t(c)});
        link.dispatch({ActionType::SpeechSubmit});
        flushSurface(Reply::Admitted); flushSurface(Reply::Admitted);
        assert(s.admission()==Admission::Queued);
    }
    assert(advance(450,tail)>256);
    if(herald) { htap(260,145); hflush(Reply::Observed); }
    else { tap(155,178); flushSurface(Reply::Observed); }
    assert(s.historyKnown() && s.history().valid && s.history().hasEvent==herald &&
           s.history().origin==Origin::Current);
    if(herald) assert(s.history().event.source==2 && s.history().event.revision==1);
    if(herald) {
        // A valid full-width reference is a typed operation, not an audio
        // readback. ACK preserves canonical active until CANCEL.
        htap(40,220); htap(280,79); // ACK
        htap(120,220); htap(280,65); htap(280,129); // revision 2, reference 1
        assert(link.model().heraldFields[4]==2 && link.model().heraldFields[5]==1);
        htap(80,180); hflush(Reply::Admitted);
        assert(s.admission()==Admission::Queued && !s.historyKnown());
        htap(280,220); htap(55,145); hflush(Reply::Observed);
        const auto& c=s.canonicalState();
        assert(c.active && c.event.kind==3 && c.event.revision==2 && c.event.reference==1);
        assert(std::string(link.model().heraldCanonical).find("REV2 REF1 ACTIVE")!=std::string::npos);
        htap(240,180); hflush(Reply::Admitted);
    }
    else { tap(200,42); flushSurface(Reply::Admitted); }
    advance(150,tail); assert(tail==0);
    std::cout<<"PASS "<<argv[1]<<std::endl;
}
