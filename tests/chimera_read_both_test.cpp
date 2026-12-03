#include "fm1/population_surface.hpp"
#include "fm1/ui.hpp"
#include <cassert>
using namespace fm1;
using namespace fm1::population;
int main(){
    CandidateSession s;
    assert(s.begin(CandidateProfile::Chimeravox,42));
    CompanionPacket p;
    auto decode=[&](MidiMessage m,unsigned op){assert(decodeCompanion(m.data.data(),m.size,p,true));assert(unsigned(p.op)==op);};
    decode(s.discover(0),1);p.op=static_cast<CompanionOp>(2);p.size=6;
    const uint8_t id[]={6,1,0,2,3,2};std::copy(id,id+6,p.payload.begin());
    auto r=encodeCompanion(p,true);assert(s.receive(r.data.data(),r.size,1)==Reply::Identity);
    ChimeravoxSurface panel(s);panel.tick(1);Ui ui(ChimeravoxSurface::action,&panel);
    auto tap=[&](int x,int y){ui.touch(TouchPhase::Down,x,y,panel.model());ui.touch(TouchPhase::Up,x,y,panel.model());};
    auto reply=[&](unsigned op,unsigned byte,Reply expected){p.op=static_cast<CompanionOp>(op);p.size=1;p.payload[0]=uint8_t(byte);auto m=encodeCompanion(p,true);assert(panel.receive(m.data.data(),m.size,2)==expected);};
    tap(130,220);tap(185,220);decode(panel.take(2),16);assert(p.payload[0]==0);
    reply(17,0,Reply::NotReady);assert(panel.model().candidateBusy);
    panel.dispatch({ActionType::SetControl,0,99});
    decode(panel.take(2),16);assert(p.payload[0]==1);reply(17,1,Reply::NotReady);
    decode(panel.take(2),5);assert(p.payload[0]==0&&p.payload[1]==99);reply(13,3,Reply::Admitted);
    assert(!panel.model().candidateBusy&&!panel.take(2).size);
    tap(185,220);decode(panel.take(2),16);tap(260,178);reply(17,0,Reply::NotReady);
    decode(panel.take(2),8);reply(13,3,Reply::Admitted);assert(!panel.take(2).size);
    tap(185,220);decode(panel.take(2),16);reply(9,1,Reply::Error);assert(!panel.take(2).size);
    tap(55,178);decode(panel.take(2),16);assert(p.payload[0]==0);reply(17,0,Reply::NotReady);assert(!panel.take(2).size);
    tap(155,178);decode(panel.take(2),16);assert(p.payload[0]==1);reply(17,1,Reply::NotReady);assert(!panel.take(2).size);
    tap(185,220);decode(panel.take(2),16);reply(17,0,Reply::NotReady);panel.transportLost();assert(!panel.take(3).size);
}
