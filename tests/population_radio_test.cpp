#include "fm1/population_radio.hpp"
#include <cassert>
#include <cstring>
using namespace fm1;
using namespace fm1::population;
static MidiMessage identity(const MidiMessage& q,uint8_t profile,uint8_t source) {
    CompanionPacket p; assert(decodeCompanion(q.data.data(),q.size,p,true));
    assert(unsigned(p.op)==1 && p.payload[0]==profile);
    p.op=CompanionOp::Identity; p.size=6;
    p.payload[0]=profile; p.payload[1]=1; p.payload[2]=0;
    p.payload[3]=profile==6?2:0; p.payload[4]=profile==6?3:6; p.payload[5]=source;
    return encodeCompanion(p,true);
}
int main() {
    CandidateRadio r;
    const auto emu=CompanionSource::EmulatedFirmware;
    const auto physical=CompanionSource::PhysicalDevice;
    MidiMessage sent{}; unsigned count=0;
    auto send=[&](const MidiMessage& m){sent=m;++count;return true;};
    assert(r.start(CandidateProfile::Chimeravox,emu,1,40,10));
    assert(r.pump(10,send)&&count==0);
    assert(!r.ready(2,false,11)); assert(!r.ready(1,true,11));
    r.closing(2,12); assert(!r.lost(1,13)); assert(!r.canStart(2000));
    assert(r.lost(2,20)); assert(!r.canStart(1619)); assert(r.canStart(1620));
    assert(r.start(CandidateProfile::Chimeravox,emu,3,41,1620));
    assert(r.ready(3,false,1621)); assert(r.pump(1621,send)&&count==1);
    auto reply=identity(sent,6,2);
    assert(r.receive(2,reply.data.data(),reply.size,1622)==Reply::Invalid);
    assert(r.receive(3,reply.data.data(),reply.size,1622)==Reply::Identity);
    assert(r.model().companionReady);
    r.dispatch({ActionType::SpeechKey,'A'}); r.dispatch({ActionType::SpeechSubmit});
    assert(!r.pump(1623,[](const MidiMessage&){return false;}));
    assert(!r.model().companionReady);
    r.closing(4,1624); assert(r.lost(4,1625));
    assert(!r.start(CandidateProfile::Herald,physical,5,41,3225));
    assert(r.start(CandidateProfile::Herald,physical,5,42,3225));
    assert(r.ready(5,false,3226)); assert(r.pump(3226,send)&&count==2);
    reply=identity(sent,7,2); // Wrong declared source must fail closed.
    assert(r.receive(5,reply.data.data(),reply.size,3227)==Reply::Invalid);
    assert(!r.pump(3227,send)&&count==2);
    assert(r.lost(5,3228));
    assert(r.start(CandidateProfile::Herald,emu,6,43,4828));
    assert(r.ready(6,false,4829)); assert(r.pump(4829,send)&&count==3);
    reply=identity(sent,7,2);
    assert(r.receive(6,reply.data.data(),reply.size,4830)==Reply::Identity);
    assert(r.pump(4830,send)&&count==3); // no stale mutation
    assert(r.pump(5330,send)&&count==4); // idle read
    assert(!r.pump(6330,send)&&count==4); // reply timeout
    assert(r.lost(6,UINT32_MAX-10));
    assert(!r.canStart(1588)); assert(r.canStart(1589));
    // Correlated discovery refusal survives the closing/offline generation.
    // A fresh explicit connection clears it; mutation errors are not discovery failures.
    const char* fallback="link closed";
    for(const auto profile:{CandidateProfile::Chimeravox,CandidateProfile::Herald}) {
        CandidateRadio refused;
        assert(refused.start(profile,emu,10,100,0));
        assert(refused.ready(10,false,1)); assert(refused.pump(1,send));
        CompanionPacket packet; assert(decodeCompanion(sent.data.data(),sent.size,packet,true));
        packet.op=CompanionOp::Error; packet.size=1; packet.payload[0]=3;
        auto denial=encodeCompanion(packet,true);
        assert(refused.receive(9,denial.data.data(),denial.size,2)==Reply::Invalid);
        assert(refused.closeNotice(fallback)==fallback);
        assert(refused.receive(10,denial.data.data(),denial.size,2)==Reply::Error);
        assert(!refused.pump(2,send)&&!refused.model().companionReady);
        assert(std::strstr(refused.closeNotice(fallback),"SESSION REFUSED (3)"));
        refused.closing(11,3); assert(refused.lost(11,4));
        assert(std::strstr(refused.closeNotice(fallback),"STANDALONE"));
        assert(!refused.start(profile,emu,12,101,1603));
        assert(std::strstr(refused.closeNotice(fallback),"SESSION REFUSED"));
        assert(refused.start(profile,emu,12,101,1604));
        assert(refused.closeNotice(fallback)==fallback);
        assert(refused.ready(12,false,1605)); assert(refused.pump(1605,send));
        auto accepted=identity(sent,uint8_t(profile),2);
        assert(refused.receive(12,accepted.data.data(),accepted.size,1606)==Reply::Identity);
        assert(refused.pump(2106,send));
        assert(decodeCompanion(sent.data.data(),sent.size,packet,true));
        packet.op=CompanionOp::Error; packet.size=1; packet.payload[0]=3;
        denial=encodeCompanion(packet,true);
        assert(refused.receive(12,denial.data.data(),denial.size,2107)==Reply::Error);
        assert(!refused.pump(2107,send));
        assert(refused.closeNotice(fallback)==fallback);
    }
}
