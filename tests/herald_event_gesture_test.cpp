#include "fm1/herald_surface.hpp"
#include "fm1/ui.hpp"
#include <cassert>
using namespace fm1;
using namespace fm1::population;
int main() {
    CandidateSession session;
    assert(session.begin(CandidateProfile::Herald,42));
    auto request=session.discover(0);
    CompanionPacket packet;
    assert(decodeCompanion(request.data.data(),request.size,packet,true));
    packet.op=static_cast<CompanionOp>(2); packet.size=6;
    const uint8_t identity[]={7,1,0,0,6,2};
    std::copy(identity,identity+6,packet.payload.begin());
    auto reply=encodeCompanion(packet,true);
    assert(session.receive(reply.data.data(),reply.size,1)==Reply::Identity);
    HeraldSurface panel(session); panel.tick(1);
    Ui ui(HeraldSurface::action,&panel);
    auto touch=[&](TouchPhase phase,int x,int y){ui.touch(phase,x,y,panel.model());};
    auto tap=[&](int x,int y){touch(TouchPhase::Down,x,y);touch(TouchPhase::Up,x,y);};
    for(unsigned row=0;row<4;++row) {
        unsigned last=0;
        for(unsigned code=0;code<128;++code) {
            unsigned v=heraldEventValue(row,code);
            assert(v>=last && v<=heraldEventMax[row]); last=v;
        }
        for(unsigned v=0;v<=heraldEventMax[row];++v)
            assert(heraldEventValue(row,heraldEventPosition(row,v))==v);
        const int y=48+31*int(row);
        touch(TouchPhase::Down,8,y);
        assert(panel.model().heraldFields[row]==0);
        touch(TouchPhase::Move,80,y);
        touch(TouchPhase::Up,165,y);
        assert(panel.model().heraldFields[row]==heraldEventMax[row]);
        assert(!panel.take(1).size);
    }
    // CANCEL with no reference is invalid; SEND must remain disabled.
    assert(!panel.model().heraldSubmitEnabled);
    tap(80,180); assert(!panel.take(1).size);
    tap(8,79); // SIGNAL (no reference required)
    assert(panel.model().heraldSubmitEnabled);
    tap(200,110); assert(panel.model().heraldFields[2]==2);
    touch(TouchPhase::Down,8,141);
    panel.dispatch({ActionType::SetPage,2});
    touch(TouchPhase::Move,165,141); touch(TouchPhase::Up,165,141);
    assert(panel.model().heraldFields[3]==0);
    panel.dispatch({ActionType::SetPage,0});
    tap(165,141);
    panel.dispatch({ActionType::SetLevel,4,127});
    panel.dispatch({ActionType::SetLevel,0,128});
    assert(panel.model().heraldFields[4]==1 && panel.model().heraldFields[0]==3);
    tap(80,180);
    panel.dispatch({ActionType::SetLevel,0,0}); // queued snapshot cannot change
    request=panel.take(2);
    assert(decodeCompanion(request.data.data(),request.size,packet,true));
    assert(unsigned(packet.op)==12 && packet.size==16);
    assert(packet.payload[1]==3 && packet.payload[2]==0 && packet.payload[3]==2 && packet.payload[4]==3);
    assert(!panel.take(2).size);
    panel.transportLost(); assert(!panel.take(3).size);
}
