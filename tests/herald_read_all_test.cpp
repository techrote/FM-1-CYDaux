#include "fm1/herald_surface.hpp"
#include "fm1/ui.hpp"
#include <cassert>
using namespace fm1;
using namespace fm1::population;
int main() {
    CandidateSession session;
    assert(session.begin(CandidateProfile::Herald,42));
    CompanionPacket p;
    auto decode=[&](MidiMessage m,unsigned op){assert(decodeCompanion(m.data.data(),m.size,p,true));assert(unsigned(p.op)==op);};
    decode(session.discover(0),1);
    p.op=static_cast<CompanionOp>(2);p.size=6;
    const uint8_t identity[]={7,1,0,0,6,2};std::copy(identity,identity+6,p.payload.begin());
    auto r=encodeCompanion(p,true);assert(session.receive(r.data.data(),r.size,1)==Reply::Identity);
    HeraldSurface panel(session);panel.tick(1);Ui ui(HeraldSurface::action,&panel);
    auto tap=[&](int x,int y){ui.touch(TouchPhase::Down,x,y,panel.model());ui.touch(TouchPhase::Up,x,y,panel.model());};
    auto reply=[&](unsigned op,unsigned size,Reply expected){p.op=static_cast<CompanionOp>(op);p.size=uint8_t(size);auto m=encodeCompanion(p,true);assert(panel.receive(m.data.data(),m.size,2)==expected);};
    tap(280,220);tap(250,121);assert(panel.model().candidateBusy);
    decode(panel.take(2),14);assert(p.payload[0]==0);reply(15,0,Reply::Unseen);
    assert(!panel.model().heraldPrepareEnabled);decode(panel.take(2),16);assert(p.payload[0]==0);reply(17,1,Reply::NotReady);
    decode(panel.take(2),16);assert(p.payload[0]==1);reply(17,1,Reply::NotReady);
    assert(!panel.model().candidateBusy && panel.model().heraldPrepareEnabled && !panel.take(2).size);
    // A queued panic wins over the remaining reads and invalidates assistance.
    tap(250,121);decode(panel.take(2),14);tap(240,180);reply(15,0,Reply::Unseen);
    decode(panel.take(2),8);p.payload[0]=3;reply(13,1,Reply::Admitted);
    assert(!panel.model().heraldPrepareEnabled && !panel.take(2).size);
    // Non-retiring endpoint refusal stops the batch, with no silent retry.
    tap(250,121);decode(panel.take(2),14);p.payload[0]=1;reply(9,1,Reply::Error);
    assert(!panel.model().candidateBusy && !panel.take(2).size);
    // Individual reads still issue exactly one request.
    tap(55,145);decode(panel.take(2),14);reply(15,0,Reply::Unseen);assert(!panel.take(2).size);
    tap(250,121);decode(panel.take(2),14);reply(15,0,Reply::Unseen);panel.transportLost();assert(!panel.take(3).size);
}
