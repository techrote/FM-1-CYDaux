#include "fm1/herald_surface.hpp"
#include "fm1/ui.hpp"
#include <cassert>
#include <string_view>
using namespace fm1;
using namespace fm1::population;
int main() {
    CandidateSession session;
    assert(session.begin(CandidateProfile::Herald,42));
    auto req=session.discover(0);
    CompanionPacket p;
    assert(decodeCompanion(req.data.data(),req.size,p,true));
    p.op=static_cast<CompanionOp>(2); p.size=6;
    const uint8_t identity[]={7,1,0,0,6,2};
    std::copy(identity,identity+6,p.payload.begin());
    auto reply=encodeCompanion(p,true);
    assert(session.receive(reply.data.data(),reply.size,1)==Reply::Identity);
    HeraldSurface panel(session); panel.tick(1);
    Ui ui(HeraldSurface::action,&panel);
    auto tap=[&](int x,int y){ui.touch(TouchPhase::Down,x,y,panel.model());ui.touch(TouchPhase::Up,x,y,panel.model());};
    auto read=[&](unsigned revision,bool active,bool panicDuringRead=false) {
        tap(55,145); assert(!panel.model().heraldPrepareEnabled);
        req=panel.take(2); assert(decodeCompanion(req.data.data(),req.size,p,true));
        assert(unsigned(p.op)==14); const auto source=p.payload[0];
        p.op=static_cast<CompanionOp>(15);p.size=revision?12:0;
        if(revision){p.payload[0]=1;p.payload[1]=source;p.payload[2]=0;p.payload[3]=1;p.payload[4]=2;
            put16(p.payload.data()+5,uint16_t(revision));put16(p.payload.data()+8,0);p.payload[11]=active;}
        if(panicDuringRead) tap(230,180);
        reply=encodeCompanion(p,true);
        assert(panel.receive(reply.data.data(),reply.size,2)==(revision?Reply::Observed:Reply::Unseen));
    };
    tap(280,220); assert(!panel.model().heraldPrepareEnabled);
    read(0,false); assert(panel.model().heraldPrepareEnabled);
    tap(120,121); assert(panel.model().heraldFields[4]==1 && panel.model().heraldFields[5]==0);
    assert(!panel.take(2).size);
    read(123,true); tap(120,121); assert(panel.model().heraldFields[4]==124);
    panel.dispatch({ActionType::SetLevel,1,32}); // CHANGE needs reference
    assert(panel.model().heraldPrepareEnabled); tap(120,121);
    assert(panel.model().heraldFields[5]==123 && panel.model().heraldSubmitEnabled);
    panel.dispatch({ActionType::SetLevel,0,127}); assert(!panel.model().heraldPrepareEnabled);
    tap(120,121); assert(panel.model().heraldFields[4]==124);
    read(44,false); assert(!panel.model().heraldPrepareEnabled);
    read(65535,true); assert(!panel.model().heraldPrepareEnabled);
    // A correlated read can arrive after PANIC was requested but before it is sent.
    // It must not become an "unseen" source when panic clears session observations.
    panel.dispatch({ActionType::SetLevel,1,0}); // SIGNAL permits an unseen source
    read(77,true,true);
    assert(!panel.model().heraldPrepareEnabled);
    req=panel.take(2); assert(decodeCompanion(req.data.data(),req.size,p,true));
    assert(unsigned(p.op)==8);
    p.op=static_cast<CompanionOp>(13); p.size=1; p.payload[0]=3;
    reply=encodeCompanion(p,true);
    assert(panel.receive(reply.data.data(),reply.size,2)==Reply::Admitted);
    assert(!panel.model().heraldPrepareEnabled);
    assert(std::string_view(panel.model().heraldCanonical).find("UNSEEN")==std::string_view::npos);
    tap(120,121); assert(panel.model().heraldFields[4]==124);
    read(77,true); assert(panel.model().heraldPrepareEnabled);
    tap(120,121); assert(panel.model().heraldFields[4]==78);
    panel.dispatch({ActionType::SetLevel,1,32}); // CHANGE
    read(65534,true); tap(120,121);
    assert(panel.model().heraldFields[4]==65535 && panel.model().heraldFields[5]==65534);
    assert(!panel.take(2).size);
    tap(80,180); assert(!panel.model().heraldPrepareEnabled);
    req=panel.take(2); assert(decodeCompanion(req.data.data(),req.size,p,true));
    uint16_t rev=0,ref=0; assert(get16(p.payload.data()+5,rev)&&get16(p.payload.data()+8,ref));
    assert(unsigned(p.op)==12 && rev==65535 && ref==65534);
    panel.transportLost(); assert(!panel.model().heraldPrepareEnabled && !panel.take(3).size);
}
