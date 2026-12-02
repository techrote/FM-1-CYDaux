#include "fm1/population_link.hpp"
#include "fm1/ui.hpp"
#include <cassert>
#include <initializer_list>
#include <cstring>
using namespace fm1;
using namespace fm1::population;
static MidiMessage response(const MidiMessage& q,unsigned op,std::initializer_list<uint8_t> bytes) {
    CompanionPacket p; assert(decodeCompanion(q.data.data(),q.size,p,true));
    p.op=static_cast<CompanionOp>(op); p.size=uint8_t(bytes.size());
    std::copy(bytes.begin(),bytes.end(),p.payload.begin()); return encodeCompanion(p,true);
}
static unsigned op(const MidiMessage& q) {
    CompanionPacket p; assert(decodeCompanion(q.data.data(),q.size,p,true)); return unsigned(p.op);
}
int main(){
    CandidateLink l;
    assert(l.begin(CandidateProfile::Chimeravox,CompanionSource::EmulatedFirmware,1,42,10));
    auto q=l.take(10); assert(op(q)==1 && !l.take(10).size);
    auto r=response(q,2,{6,1,0,2,3,2});
    assert(l.receive(2,r.data.data(),r.size,11)==Reply::Invalid);
    assert(l.receive(1,r.data.data(),r.size,11)==Reply::Identity);
    assert(l.model().companionReady && !l.take(510).size);
    const auto rev=l.model().revision;
    l.tick(510); assert(l.model().revision==rev);
    q=l.take(511); assert(op(q)==16); r=response(q,17,{0});
    assert(l.receive(1,r.data.data(),r.size,512)==Reply::NotReady);
    Ui ui(CandidateLink::action,&l);
    auto tap=[&](int x,int y){ui.touch(TouchPhase::Down,x,y,l.model());ui.touch(TouchPhase::Up,x,y,l.model());};
    tap(130,220); assert(l.model().page==Page::XY && l.model().revision!=rev);
    assert(std::strstr(l.model().candidateAudio,"READ") && std::strstr(l.model().sourceLabel,"EMULATED"));
    tap(55,178); q=l.take(512); assert(op(q)==16);
    r=response(q,17,{0,0,0,0,0,100,0,0,0,0,0,0,0,60,1,1,0,2,0,0,0,0,0,0,0,0,0,0,2});
    assert(l.receive(1,r.data.data(),r.size,512)==Reply::Observed);
    assert(std::strstr(l.model().candidateAudio,"SESSION ON P60 RATE100 N2"));
    tap(75,220); assert(l.model().page==Page::Mix);
    l.dispatch({ActionType::SpeechKey,'A'}); l.dispatch({ActionType::SpeechSubmit});
    tap(200,42); // header panic supersedes unsent text, even on TEXT
    q=l.take(513); assert(op(q)==8);
    r=response(q,13,{3}); assert(l.receive(1,r.data.data(),r.size,514)==Reply::Admitted);
    assert(!l.take(515).size);
    tap(25,220); tap(155,178); q=l.take(516); assert(op(q)==16);
    CompanionPacket p; assert(decodeCompanion(q.data.data(),q.size,p,true)&&p.payload[0]==1);
    l.sendFailed(1,517); assert(l.needsClose() && !l.model().companionReady && !l.take(518).size);
    assert(!l.begin(CandidateProfile::Herald,CompanionSource::EmulatedFirmware,2,43,519));
    l.transportLost(1,520);
    assert(l.begin(CandidateProfile::Herald,CompanionSource::EmulatedFirmware,2,43,521));
    q=l.take(521); r=response(q,2,{7,1,0,0,6,3});
    assert(l.receive(2,r.data.data(),r.size,522)==Reply::Invalid && l.needsClose());
    l.transportLost(2,523);
    assert(l.begin(CandidateProfile::Herald,CompanionSource::EmulatedFirmware,3,44,524));
    q=l.take(524); r=response(q,2,{7,1,0,0,6,2});
    assert(l.receive(3,r.data.data(),r.size,525)==Reply::Identity);
    const auto heraldRev=l.model().revision;
    l.dispatch({ActionType::SetPage,3}); assert(l.model().revision!=heraldRev);
    q=l.take(1025); assert(op(q)==16);
    l.tick(2025); assert(l.needsClose() && !l.model().companionReady);
    l.transportLost(3,2026); assert(!l.active());
}
