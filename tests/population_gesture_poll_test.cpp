// Actual shared Ui + CandidateLink; synthetic endpoint replies, no audio claim.
#include "fm1/population_link.hpp"
#include "fm1/ui.hpp"
#include <cassert>
#include <initializer_list>
using namespace fm1;
using namespace fm1::population;
static CompanionPacket packet(const MidiMessage& q) {
    CompanionPacket p; assert(decodeCompanion(q.data.data(),q.size,p,true)); return p;
}
static void respond(CandidateLink& l,const MidiMessage& q,unsigned op,
                    std::initializer_list<uint8_t> bytes,uint32_t now,Reply expected) {
    auto p=packet(q); p.op=static_cast<CompanionOp>(op); p.size=uint8_t(bytes.size());
    std::copy(bytes.begin(),bytes.end(),p.payload.begin()); const auto r=encodeCompanion(p,true);
    assert(l.receive(1,r.data.data(),r.size,now)==expected);
}
int main() {
    CandidateLink l; assert(l.begin(CandidateProfile::Chimeravox,CompanionSource::EmulatedFirmware,1,42,10));
    auto q=l.take(10); respond(l,q,2,{6,1,0,2,3,2},11,Reply::Identity);
    Ui ui(CandidateLink::action,&l);
    auto touch=[&](TouchPhase phase,int x,int y){ui.touch(phase,x,y,l.model());};
    // Automatic read occupies the wire when the first drag starts.
    q=l.take(511); assert(unsigned(packet(q).op)==16);
    assert(l.model().controls[0].enabled && l.model().controls[1].enabled);
    touch(TouchPhase::Down,15,80); touch(TouchPhase::Move,90,80); touch(TouchPhase::Up,148,80);
    touch(TouchPhase::Down,171,80); touch(TouchPhase::Up,238,80);
    assert(!l.take(512).size && l.model().candidateBusy);
    l.dispatch({ActionType::SpeechKey,'A'}); l.dispatch({ActionType::SpeechSubmit});
    respond(l,q,17,{0},513,Reply::NotReady);
    q=l.take(513); auto p=packet(q); assert(unsigned(p.op)==5 && p.payload[0]==0 && p.payload[1]==127);
    // First control keeps moving, but round robin must service control 1.
    l.dispatch({ActionType::SetControl,0,20}); l.dispatch({ActionType::SetControl,0,40});
    assert(!l.take(514).size);
    respond(l,q,13,{3},515,Reply::Admitted);
    q=l.take(515); p=packet(q); assert(unsigned(p.op)==5 && p.payload[0]==1 && p.payload[1]>0);
    respond(l,q,13,{3},516,Reply::Admitted);
    q=l.take(516); p=packet(q); assert(unsigned(p.op)==5 && p.payload[0]==0 && p.payload[1]==40);
    l.dispatch({ActionType::SetControl,0,80}); l.dispatch({ActionType::SetControl,0,40});
    respond(l,q,13,{3},517,Reply::Admitted);
    assert(!l.take(517).size); // no text or redundant parameter replay
    q=l.take(1017); assert(unsigned(packet(q).op)==16);
    l.dispatch({ActionType::SetControl,0,99}); l.dispatch({ActionType::SetControl,1,99});
    l.dispatch({ActionType::Panic});
    respond(l,q,17,{0},1018,Reply::NotReady);
    q=l.take(1018); assert(unsigned(packet(q).op)==8);
    respond(l,q,13,{3},1019,Reply::Admitted); assert(!l.take(1019).size);
    q=l.take(1519); assert(unsigned(packet(q).op)==16);
    l.dispatch({ActionType::SetControl,2,50}); l.transportLost(1,1520);
    assert(!l.take(1520).size && !l.model().companionReady);
    assert(l.begin(CandidateProfile::Chimeravox,CompanionSource::EmulatedFirmware,2,43,1521));
    q=l.take(1521); auto id=packet(q); id.op=static_cast<CompanionOp>(2); id.size=6;
    const uint8_t bytes[]={6,1,0,2,3,2}; std::copy(bytes,bytes+6,id.payload.begin());
    const auto r=encodeCompanion(id,true); assert(l.receive(2,r.data.data(),r.size,1522)==Reply::Identity);
    assert(!l.take(1522).size);
}
