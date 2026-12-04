#include "fm1/ecophon_intervention.hpp"
#include <cassert>
using namespace fm1;
int main() {
    using P=EcoInterventionCapture::Phase;
    using G=EcoIntervention;
    EcoInterventionCapture c;
    auto t=[&](P p,int x,int y,unsigned g=1,bool idle=true){return c.touch(p,x,y,g,idle);};
    static_assert(ecoDryValues[0]==0 && ecoDryValues[1]==0 && ecoDryValues[2]==255);
    static_assert(ecoRainValues[0]==255 && ecoRainValues[1]==220 && ecoRainValues[2]==0);
    assert(ecoInterventionAt(70,209)==G::Dry && ecoInterventionAt(126,232)==G::Dry);
    assert(ecoInterventionAt(127,232)==G::None && ecoInterventionAt(192,209)==G::Rain);
    assert(ecoInterventionAt(248,232)==G::Rain && ecoInterventionAt(249,232)==G::None);
    assert(t(P::Up,200,220)==G::None);
    assert(t(P::Down,200,220)==G::None && t(P::Up,200,220)==G::Rain);
    assert(t(P::Up,200,220)==G::None);
    assert(t(P::Down,80,220)==G::None && t(P::Up,80,220)==G::Dry);
    t(P::Down,80,220); t(P::Move,200,220); assert(t(P::Up,80,220)==G::None);
    t(P::Down,80,220); t(P::Cancel,80,220); assert(t(P::Up,80,220)==G::None);
    t(P::Down,80,220,1,false); assert(t(P::Up,80,220)==G::None);
    t(P::Down,80,220); assert(t(P::Up,80,220,1,false)==G::None);
    t(P::Down,80,220); assert(t(P::Up,80,220,2)==G::None);
    t(P::Down,80,220,0); assert(t(P::Up,80,220)==G::None);
    t(P::Down,80,220); c.cancel(); assert(t(P::Up,80,220)==G::None);
    return 0;
}
