// Common controller exercised against actual emulated USB through the bridge.
#include "fm1/population_session.hpp"
#include "fm1/population_surface.hpp"
#include "fm1/herald_surface.hpp"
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
    CandidateSession s;
    uint32_t now=0;
    assert(bool(std::cin>>now));
    const auto profile=herald?CandidateProfile::Herald:CandidateProfile::Chimeravox;
    auto request=[&](const MidiMessage& m,Reply expected,ChimeravoxSurface* surface=nullptr,HeraldSurface* heraldSurface=nullptr) {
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
        const auto reply=heraldSurface?heraldSurface->receive(b.data(),hex.size()/2,now):surface?surface->receive(b.data(),hex.size()/2,now):s.receive(b.data(),hex.size()/2,now);
        assert(reply==expected && !s.pending());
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
    ChimeravoxSurface surface(s);
    Ui ui(&ChimeravoxSurface::action,&surface);
    auto tap=[&](int x,int y) {
        surface.tick(now);
        ui.touch(TouchPhase::Down,x,y,surface.model());
        ui.touch(TouchPhase::Up,x,y,surface.model());
    };
    auto flushSurface=[&](Reply expected) {
        auto m=surface.take(now); assert(m.size);
        request(m,expected,&surface);
    };
    HeraldSurface hs(s);
    Ui hui(&HeraldSurface::action,&hs);
    auto htap=[&](int x,int y) {
        hs.tick(now); hui.touch(TouchPhase::Down,x,y,hs.model());
        hui.touch(TouchPhase::Up,x,y,hs.model());
    };
    auto hflush=[&](Reply expected) { request(hs.take(now),expected,nullptr,&hs); };
    if(herald) {
        for(int i=0;i<3;++i) htap(280,48); // source 3
        htap(280,110); htap(280,141); // urgency, certainty 3
        htap(120,220); // IDs
        for(int i=0;i<7;++i) htap(35,65); // revision saturates at 65535, no wrap
        assert(hs.model().heraldFields[4]==65535);
        // Invalid reference on conflict blocks sending.
        htap(35,129); htap(80,180); assert(!hs.take(now).size);
        htap(35,156); assert(hs.model().heraldFields[5]==0);
        htap(200,220); // voice
        for(int i=0;i<3;++i) htap(280,48);
        for(int i=0;i<24;++i) htap(280,79);
        for(int i=0;i<75;++i) htap(280,110);
        for(int i=0;i<12;++i) htap(200,141);
        assert(hs.model().heraldFields[6]==4 && hs.model().heraldFields[7]==84 &&
               hs.model().heraldFields[8]==200 && hs.model().heraldFields[9]==36);
        htap(80,180); hflush(Reply::Admitted);
        assert(!hs.take(now).size);
        assert(s.admission()==Admission::Queued);
        htap(280,220); htap(55,145); hflush(Reply::Observed);
        assert(s.canonicalKnown() && s.canonicalState().event.revision==65535);
        assert(std::string(hs.model().heraldCanonical).find("REV65535")!=std::string::npos);
    } else {
        // Real common touchscreen hit testing, not direct parameter/text calls.
        tap(289,42); // second control bank
        tap(150,125); // pitch maximum, selector 6
        flushSurface(Reply::Admitted);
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
        assert(surface.model().speechMode==1 && std::strcmp(surface.model().speechText,phrase)==0);
        tap(289,180); // SEND
        assert(surface.transferActive());
        flushSurface(Reply::Admitted);
        flushSurface(Reply::Admitted);
        assert(!surface.transferActive() && s.admission()==Admission::Queued);
        assert(!surface.take(now).size); // no mutation replay
        tap(25,220); // PLAY
    }
    unsigned tail=0;
    assert(advance(160,tail)>256);
    if(herald) { htap(155,145); hflush(Reply::Observed); assert(std::string(hs.model().heraldApplied).find("P84 RATE200")!=std::string::npos); }
    else { tap(55,178); flushSurface(Reply::Observed); assert(std::string(surface.model().controls[2].display)=="84"); }
    assert(s.currentKnown() && s.current().controls[6]==84 &&
           s.current().owner==(herald?36:84) && s.current().origin==Origin::Current);
    if(herald) { htap(260,145); hflush(Reply::Observed); assert(std::string(hs.model().heraldHistory).find("R65535")!=std::string::npos); }
    else request(s.applied(1,now),Reply::Observed);
    assert(s.historyKnown() && s.history().valid && s.history().hasEvent==herald &&
           s.history().origin==Origin::Current);
    if(herald) assert(s.history().event.revision==65535);
    if(herald) { htap(80,180); htap(240,180); hflush(Reply::Admitted); assert(!hs.take(now).size); }
    else { tap(260,178); flushSurface(Reply::Admitted); }
    advance(150,tail); assert(tail==0);
    request(s.applied(0,now),Reply::Observed);
    assert(!s.current().active);
    advance(1650,tail); s.tick(now);
    assert(!s.ready() && !s.currentKnown() && !s.panic(now).size);
    if(!herald) { surface.tick(now); tap(260,178); assert(!surface.take(now).size && !surface.model().companionReady); }
    if(herald) { hs.tick(now); htap(80,180); assert(!hs.take(now).size && !hs.model().companionReady); }
    assert(s.begin(profile,43));
    request(s.discover(now),Reply::Identity);
    assert(s.source()==CompanionSource::EmulatedFirmware);
    // A fresh socket/session must be musically usable, not merely panic-able.
    // Use a new source/revision or new phrase rather than replay the retired request.
    if(herald) {
        htap(40,220); htap(200,48); htap(200,110); htap(200,141);
        htap(120,220);
        for(int i=0;i<7;++i) htap(35,92);
        assert(hs.model().heraldFields[4]==1);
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
        request(s.parameter(6,64,now),Reply::Admitted);
        const char phrase[]="OW1 AA1 IY1 UW1 OW1 AA1 IY1";
        request(s.chunk(1,0,phrase,sizeof phrase-1,now),Reply::Admitted);
        request(s.commit(1,sizeof phrase-1,now),Reply::Admitted);
        assert(s.admission()==Admission::Queued);
    }
    assert(advance(450,tail)>256);
    if(herald) { htap(260,145); hflush(Reply::Observed); }
    else request(s.applied(1,now),Reply::Observed);
    assert(s.historyKnown() && s.history().valid && s.history().hasEvent==herald &&
           s.history().origin==Origin::Current);
    if(herald) assert(s.history().event.source==2 && s.history().event.revision==1);
    if(herald) {
        // A valid full-width reference is a typed operation, not an audio
        // readback. ACK preserves canonical active until CANCEL.
        htap(40,220); htap(280,79); // ACK
        htap(120,220); htap(280,65); htap(280,129); // revision 2, reference 1
        assert(hs.model().heraldFields[4]==2 && hs.model().heraldFields[5]==1);
        htap(80,180); hflush(Reply::Admitted);
        assert(s.admission()==Admission::Queued && !s.historyKnown());
        htap(280,220); htap(55,145); hflush(Reply::Observed);
        const auto& c=s.canonicalState();
        assert(c.active && c.event.kind==3 && c.event.revision==2 && c.event.reference==1);
        assert(std::string(hs.model().heraldCanonical).find("REV2 REF1 ACTIVE")!=std::string::npos);
        htap(240,180); hflush(Reply::Admitted);
    }
    else request(s.panic(now),Reply::Admitted);
    advance(150,tail); assert(tail==0);
    std::cout<<"PASS "<<argv[1]<<std::endl;
}
