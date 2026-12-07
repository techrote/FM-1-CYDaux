// Synthetic frame fault injection only; actual audio is qualified separately.
#include "fm1/population_surface.hpp"
#include "fm1/ui.hpp"
#include <cassert>
#include <initializer_list>
using namespace fm1;
using namespace fm1::population;
static MidiMessage reply(const MidiMessage& request,unsigned op,std::initializer_list<uint8_t> payload) {
    CompanionPacket p;
    assert(decodeCompanion(request.data.data(),request.size,p,true));
    p.op=static_cast<CompanionOp>(op);
    p.size=uint8_t(payload.size());
    std::copy(payload.begin(),payload.end(),p.payload.begin());
    return encodeCompanion(p,true);
}
static void identity(CandidateSession& s,CandidateProfile p,uint32_t id,uint32_t now) {
    assert(s.begin(p,id));
    auto q=s.discover(now);
    const auto r=p==CandidateProfile::Chimeravox?
        reply(q,2,{6,1,0,2,3,2}):reply(q,2,{7,1,0,0,6,2});
    assert(r.size && s.receive(r.data.data(),r.size,now)==Reply::Identity);
}
int main() {
    CandidateSession s;
    identity(s,CandidateProfile::Chimeravox,1,100);
    ChimeravoxSurface panel(s);
    panel.tick(100);
    // More than one chunk, and local edits must not change the staged snapshot.
    panel.dispatch({ActionType::SpeechKey,'A'});
    for(int i=1;i<60;++i) panel.dispatch({ActionType::SpeechKey,'B'});
    panel.dispatch({ActionType::SpeechSubmit});
    panel.dispatch({ActionType::SpeechClear});
    auto q=panel.take(100);
    CompanionPacket decoded;
    assert(decodeCompanion(q.data.data(),q.size,decoded,true));
    assert(decoded.op==CompanionOp::TextChunk && decoded.payload[3]==43 && decoded.payload[4]=='A');
    assert(!panel.take(101).size);
    auto ack=reply(q,13,{3});
    assert(panel.receive(ack.data.data(),ack.size,102)==Reply::Admitted);
    assert(panel.receive(ack.data.data(),ack.size,102)==Reply::Invalid);
    q=panel.take(103);
    assert(decodeCompanion(q.data.data(),q.size,decoded,true));
    assert(decoded.op==CompanionOp::TextChunk && decoded.payload[1]==43 &&
           decoded.payload[3]==17 && decoded.payload[4]=='B');
    // Panic supersedes the remaining commit after the outstanding chunk.
    panel.dispatch({ActionType::Panic});
    assert(!panel.take(104).size);
    ack=reply(q,13,{3});
    assert(panel.receive(ack.data.data(),ack.size,105)==Reply::Admitted);
    q=panel.take(106);
    assert(decodeCompanion(q.data.data(),q.size,decoded,true) && decoded.op==CompanionOp::Panic);
    ack=reply(q,13,{3});
    assert(panel.receive(ack.data.data(),ack.size,107)==Reply::Admitted);
    assert(!panel.transferActive() && !panel.take(108).size);
    // Lost response: retire the lease, never retry the ambiguous mutation.
    panel.dispatch({ActionType::SpeechKey,'C'});
    panel.dispatch({ActionType::SpeechSubmit});
    q=panel.take(109); assert(q.size);
    ack=reply(q,13,{3});
    panel.tick(1109);
    assert(!panel.model().companionReady && !panel.transferActive() && !panel.take(1110).size);
    assert(panel.receive(ack.data.data(),ack.size,1110)==Reply::Invalid);
    identity(s,CandidateProfile::Chimeravox,2,1111);
    panel.tick(1111);
    assert(panel.model().companionReady && !panel.take(1111).size);
    // A drag during the outstanding parameter transaction retains its final
    // position, not every intermediate sample. Applied state is not invented.
    panel.dispatch({ActionType::SetControl,0,12});
    q=panel.take(1111); assert(q.size);
    panel.dispatch({ActionType::SetControl,0,34});
    panel.dispatch({ActionType::SetControl,0,127});
    panel.dispatch({ActionType::SetControl,1,64}); // new independent slot
    assert(!panel.take(1111).size);
    assert(panel.model().controls[0].origin==ValueOrigin::Unknown);
    ack=reply(q,13,{3});
    assert(panel.receive(ack.data.data(),ack.size,1112)==Reply::Admitted);
    q=panel.take(1112);
    assert(decodeCompanion(q.data.data(),q.size,decoded,true));
    assert(unsigned(decoded.op)==5 && decoded.payload[0]==1 && decoded.payload[1]==64);
    ack=reply(q,13,{3});
    assert(panel.receive(ack.data.data(),ack.size,1112)==Reply::Admitted);
    q=panel.take(1112);
    assert(decodeCompanion(q.data.data(),q.size,decoded,true));
    assert(unsigned(decoded.op)==5 && decoded.payload[0]==0 && decoded.payload[1]==127);
    panel.dispatch({ActionType::SetControl,0,30});
    panel.dispatch({ActionType::Panic});
    ack=reply(q,13,{3});
    assert(panel.receive(ack.data.data(),ack.size,1113)==Reply::Admitted);
    q=panel.take(1113);
    assert(decodeCompanion(q.data.data(),q.size,decoded,true) && decoded.op==CompanionOp::Panic);
    ack=reply(q,13,{3});
    assert(panel.receive(ack.data.data(),ack.size,1114)==Reply::Admitted);
    assert(!panel.take(1114).size);
    panel.dispatch({ActionType::SetControl,0,99});
    panel.dispatch({ActionType::Panic}); // unsent gesture must not precede panic
    q=panel.take(1114);
    assert(decodeCompanion(q.data.data(),q.size,decoded,true) && decoded.op==CompanionOp::Panic);
    ack=reply(q,13,{3}); assert(panel.receive(ack.data.data(),ack.size,1115)==Reply::Admitted);
    assert(!panel.take(1115).size);
    panel.dispatch({ActionType::SetControl,0,1});
    q=panel.take(1115); assert(q.size);
    panel.dispatch({ActionType::SetControl,0,127});
    panel.tick(2115);
    assert(!panel.take(2115).size && !panel.model().companionReady);
    identity(s,CandidateProfile::Chimeravox,4,2116);
    panel.tick(2116); assert(!panel.take(2116).size);
    // A wrong profile may not be controlled by the Chimeravox surface.
    identity(s,CandidateProfile::Herald,5,2117);
    panel.tick(2117);
    panel.dispatch({ActionType::Panic});
    panel.dispatch({ActionType::SpeechSubmit});
    assert(!panel.model().companionReady && !panel.take(2117).size && s.ready());
}
