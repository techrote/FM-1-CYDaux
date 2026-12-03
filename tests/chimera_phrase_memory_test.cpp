#include "fm1/population_surface.hpp"
#include "fm1/ui.hpp"
#include <cassert>
#include <cstring>
using namespace fm1;
using namespace fm1::population;
int main(){
    CandidateSession s;
    ChimeravoxSurface p(s);
    Ui ui(ChimeravoxSurface::action,&p);
    auto tap=[&](int x,int y){ui.touch(TouchPhase::Down,x,y,p.model());ui.touch(TouchPhase::Up,x,y,p.model());};
    tap(75,220); // TEXT
    p.dispatch({ActionType::SpeechKey,'A'});
    tap(185,220);p.tick(1);assert(p.model().speechStoreArmed);
    tap(240,220);assert(p.model().speechMemoryMask==1&&!p.model().speechStoreArmed);
    p.dispatch({ActionType::SpeechClear});p.dispatch({ActionType::SpeechToggleMode});
    for(char c: "IY2")if(c)p.dispatch({ActionType::SpeechKey,c});
    tap(185,220);tap(290,220);assert(p.model().speechMemoryMask==3);
    tap(240,220);assert(p.model().speechMode==0&&!std::strcmp(p.model().speechText,"A"));
    tap(290,220);assert(p.model().speechMode==1&&!std::strcmp(p.model().speechText,"IY2"));
    tap(185,220);p.dispatch({ActionType::SpeechKey,'X'});assert(!p.model().speechStoreArmed);
    tap(290,220);assert(!std::strcmp(p.model().speechText,"IY2"));
    tap(185,220);tap(25,220);assert(!p.model().speechStoreArmed);tap(75,220);
    tap(185,220);p.transportLost();assert(!p.model().speechStoreArmed);
    tap(240,220);assert(p.model().speechMode==0&&!std::strcmp(p.model().speechText,"A"));
    assert(!p.take(100).size);
}
