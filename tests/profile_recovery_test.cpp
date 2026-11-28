#include "fm1/controller.hpp"
#include <cassert>
#include <cstdio>

int main() {
    using namespace fm1;
    unsigned cases=0;
    for (std::size_t old=0;old<profileCount();++old) {
        for (std::size_t next=0;next<profileCount();++next) {
            if(old==next)continue;
            Controller c;
            c.selectProfile(old);
            c.dispatch({ActionType::SelectTransport,static_cast<int16_t>(TransportKind::Wifi)});
            c.setConnection(ConnectionState::Failed,true,"old profile failed");
            UiAction action{};
            while(c.takePlatformAction(action)) {}
            c.selectProfile(next);
            assert(c.model().profileIndex==next);
            assert(c.model().connection==ConnectionState::Offline);
            assert(!c.model().mockPeer && !c.model().companionReady && !c.model().noteHeld);
            assert(!c.takePlatformAction(action)); // failed link was already retired
            MidiMessage message;
            assert(!c.popMidi(message));
            c.dispatch({ActionType::Connect});
            assert(c.takePlatformAction(action) && action.type==ActionType::Connect);
            ++cases;
        }
    }
    std::printf("Profile recovery: %u ordered failed-link transitions PASS\n",cases);
}
