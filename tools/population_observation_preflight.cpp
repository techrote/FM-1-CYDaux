#include "fm1/population_observation.hpp"
#include <cassert>
using namespace fm1::population;
int main() {
    CurrentObservation c;
    uint8_t p[29]={0,127,1,0,1,72,1,1,0,2,0,3,0,84,1,36,0,7,
                   127,127,127,127,15,0,0,0,0,8,2};
    assert(decodeCurrent(p,sizeof p,c)==ObservationResult::Present);
    assert(c.controls[0]==255 && c.controls[1]==128 && c.controls[2]==200);
    assert(c.controls[6]==84 && c.active && c.owner==36 && c.pending==7);
    assert(c.commandVersion==0xffffffffu && c.panicSerial==0x80000000u);
    assert(c.origin==Origin::Current);
    assert(decodeCurrent(p,1,c)==ObservationResult::NotReady && c.controls[0]==255);
    for (unsigned i=0;i<sizeof p;++i) {
        auto old=p[i]; p[i]=255;
        assert(decodeCurrent(p,sizeof p,c)==ObservationResult::Invalid);
        assert(c.commandVersion==0xffffffffu && c.origin==Origin::Current);
        p[i]=old;
    }
    p[14]=0;
    assert(decodeCurrent(p,sizeof p,c)==ObservationResult::Invalid);
    p[28]=0;
    assert(decodeCurrent(p,sizeof p,c)==ObservationResult::Present && !c.active);
    HistoryObservation h;
    uint8_t q[24]={1,1,1,3,3,2,1,127,127,3,0,0,1,
                  127,127,127,127,15,1,0,0,0,0,3};
    assert(decodeHistory(q,sizeof q,h)==ObservationResult::Present);
    assert(h.valid && h.hasEvent && h.event.revision==65535 && h.event.reference==16384);
    assert(h.eventId==0xffffffffu && h.eventVersion==1 && h.origin==Origin::Retired);
    assert(decodeHistory(q,1,h)==ObservationResult::NotReady && h.event.revision==65535);
    for (unsigned i=0;i<sizeof q;++i) {
        auto old=q[i]; q[i]=255;
        assert(decodeHistory(q,sizeof q,h)==ObservationResult::Invalid);
        assert(h.event.revision==65535 && h.origin==Origin::Retired);
        q[i]=old;
    }
    for (unsigned i=2;i<13;++i) q[i]=0;
    assert(decodeHistory(q,sizeof q,h)==ObservationResult::Present && h.valid && !h.hasEvent);
    q[3]=1;
    assert(decodeHistory(q,sizeof q,h)==ObservationResult::Invalid && !h.hasEvent);
    for (unsigned i=1;i<sizeof q;++i) q[i]=0;
    assert(decodeHistory(q,sizeof q,h)==ObservationResult::Present && !h.valid);
    q[13]=1;
    assert(decodeHistory(q,sizeof q,h)==ObservationResult::Invalid);
    Admission a=Admission::Accepted;
    uint8_t k=2;
    assert(decodeAdmission(&k,1,a) && a==Admission::Suppressed);
    k=0;
    assert(!decodeAdmission(&k,1,a) && a==Admission::Suppressed);
}
