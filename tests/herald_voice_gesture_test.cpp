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
    tap(200,220);
    assert(panel.model().page==Page::XY);
    for(unsigned row=0;row<4;++row) {
        const int y=48+31*int(row);
        touch(TouchPhase::Down,8,y);
        assert(panel.model().heraldFields[6+row]==heraldVoiceMin[row]);
        touch(TouchPhase::Move,80,y);
        touch(TouchPhase::Up,165,y);
        assert(panel.model().heraldFields[6+row]==heraldVoiceMax[row]);
        assert(!panel.take(1).size);
    }
    tap(200,141); // precise decrement still available
    assert(panel.model().heraldFields[9]==83);
    touch(TouchPhase::Down,8,141); // owner min
    touch(TouchPhase::Up,8,141);
    assert(panel.model().heraldFields[9]==36);
    panel.dispatch({ActionType::SetLevel,5,127});
    panel.dispatch({ActionType::SetLevel,8,128});
    assert(panel.model().heraldFields[5]==0 && panel.model().heraldFields[8]==200);
    // Cancelled capture must not mutate the next page.
    touch(TouchPhase::Down,165,79);
    panel.dispatch({ActionType::SetPage,0});
    touch(TouchPhase::Move,8,79); touch(TouchPhase::Up,8,79);
    assert(panel.model().heraldFields[7]==84);
    // One valid typed event snapshots the selected voice; no draft writes.
    panel.dispatch({ActionType::SpeechSubmit});
    panel.dispatch({ActionType::SetLevel,8,0});
    request=panel.take(2);
    assert(decodeCompanion(request.data.data(),request.size,packet,true));
    assert(unsigned(packet.op)==12 && packet.size==16);
    assert(packet.payload[11]==4 && packet.payload[12]==84 &&
           (packet.payload[13]+128u*packet.payload[14])==200 && packet.payload[15]==36);
    assert(!panel.take(2).size);
    panel.transportLost();
    assert(!panel.take(3).size);
}
