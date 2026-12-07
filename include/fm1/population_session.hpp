#pragma once
#include "fm1/companion.hpp"
#include "fm1/population_observation.hpp"

namespace fm1::population {
// Explicit candidate-only client, shared by future simulator/target bindings.
// The common legacy profile registry remains unchanged. Caller owns transport,
// selects a fresh session ID on each connection and sends returned frames once.
// A lost/ambiguous mutation is never retried automatically.
enum class CandidateProfile : uint8_t { Chimeravox=6, Herald=7 };
enum class Reply { Invalid, Identity, Admitted, Error, NotReady, Unseen, Observed };
class CandidateSession {
public:
    bool begin(CandidateProfile p, uint32_t id) {
        if (!id || id>kCompanionSessionMask || id==id_ ||
            (p!=CandidateProfile::Chimeravox && p!=CandidateProfile::Herald)) return false;
        *this=CandidateSession{};
        profile_=p; id_=id;
        return true;
    }
    void retire() {
        ready_=pending_=currentKnown_=historyKnown_=canonicalKnown_=false;
        retired_=true;
    }
    void tick(uint32_t now) {
        if ((pending_ && uint32_t(now-started_)>=kCompanionTimeoutMs) ||
            (ready_ && uint32_t(now-lastAccepted_)>=1500u)) retire();
    }
    MidiMessage discover(uint32_t now) {
        if (!id_ || ready_ || retired_ || pending_) return {};
        uint8_t p=static_cast<uint8_t>(profile_);
        return issue(1,&p,1,2,now);
    }
    MidiMessage parameter(uint8_t selector,uint8_t value,uint32_t now) {
        unsigned mapped;
        if (profile_!=CandidateProfile::Chimeravox || !scalarValue(selector,value,mapped)) return {};
        const uint8_t p[]={selector,value};
        return command(5,p,2,13,now);
    }
    MidiMessage chunk(uint8_t mode,uint16_t offset,const char* text,uint8_t count,uint32_t now) {
        if (profile_!=CandidateProfile::Chimeravox || !text || mode>1 || !count ||
            count>kCompanionTextChunk || offset>kCompanionTextMax ||
            unsigned(offset)+count>kCompanionTextMax) return {};
        uint8_t p[kCompanionMaxPayload]={mode,uint8_t(offset&127),uint8_t(offset>>7),count};
        for (unsigned i=0;i<count;++i) {
            const auto c=static_cast<unsigned char>(text[i]);
            if(c<32 || c>126) return {};
            p[4+i]=c;
        }
        return command(10,p,uint8_t(4+count),13,now);
    }
    MidiMessage commit(uint8_t mode,uint16_t total,uint32_t now) {
        if (profile_!=CandidateProfile::Chimeravox || mode>1 || !total ||
            total>kCompanionTextMax) return {};
        const uint8_t p[]={mode,uint8_t(total&127),uint8_t(total>>7)};
        return command(11,p,3,13,now);
    }
    MidiMessage herald(const Event& e,unsigned style,unsigned pitch,unsigned rate,unsigned owner,uint32_t now) {
        DefaultPayload p{};
        if (profile_!=CandidateProfile::Herald || !encodeDefault(e,style,pitch,rate,owner,p)) return {};
        return command(12,p.data(),uint8_t(p.size()),13,now);
    }
    MidiMessage canonical(uint8_t source,uint32_t now) {
        if (profile_!=CandidateProfile::Herald || source>=4) return {};
        return command(14,&source,1,15,now);
    }
    MidiMessage applied(uint8_t selector,uint32_t now) {
        if (selector>1) return {};
        return command(16,&selector,1,17,now);
    }
    MidiMessage panic(uint32_t now) { return command(8,nullptr,0,13,now); }
    Reply receive(const uint8_t* d,std::size_t n,uint32_t now) {
        tick(now);
        CompanionPacket packet;
        if (!pending_ || !decodeCompanion(d,n,packet,true) || packet.major!=1 ||
            packet.minor!=0 || packet.session!=id_ || packet.sequence!=sequence_) return Reply::Invalid;
        const auto op=static_cast<uint8_t>(packet.op);
        const auto* p=packet.payload.data();
        Reply result=Reply::Invalid;
        if (op==9) {
            if (p[0]<1 || p[0]>7) return result;
            error_=p[0]; pending_=false;
            if (expected_==2 || error_==2 || error_==3 || error_==6) retire();
            return Reply::Error;
        }
        if (op!=expected_) return result;
        switch(op) {
        case 2: {
            const unsigned caps=p[3]+128u*p[4];
            const unsigned required=profile_==CandidateProfile::Chimeravox?386u:768u;
            if (p[0]!=static_cast<uint8_t>(profile_) || p[1]!=1 || p[2]!=0 ||
                caps!=required || p[5]<1 || p[5]>3) return result;
            source_=static_cast<CompanionSource>(p[5]); ready_=true; result=Reply::Identity; break;
        }
        case 13: {
            Admission a;
            if (!decodeAdmission(p,packet.size,a)) return result;
            if ((request_==11 && a!=Admission::Queued) ||
                (request_==12 && a==Admission::Accepted) ||
                (request_!=11 && request_!=12 && a!=Admission::Accepted)) return result;
            admission_=a; result=Reply::Admitted; break;
        }
        case 15: {
            const auto state=decodeCanonical(p,packet.size,selector_,canonical_);
            if (state==CanonicalResult::Invalid) return result;
            canonicalKnown_=state==CanonicalResult::Present;
            result=canonicalKnown_?Reply::Observed:Reply::Unseen; break;
        }
        case 17: {
            const auto state=selector_?decodeHistory(p,packet.size,history_):
                                       decodeCurrent(p,packet.size,current_);
            if (state==ObservationResult::Invalid) return result;
            const bool known=state==ObservationResult::Present;
            if (selector_) historyKnown_=known; else currentKnown_=known;
            result=known?Reply::Observed:Reply::NotReady; break;
        }
        default: return result;
        }
        pending_=false; error_=0; lastAccepted_=now;
        return result;
    }
    bool ready() const { return ready_; }
    bool retired() const { return retired_; }
    uint32_t sessionId() const { return id_; }
    CandidateProfile profile() const { return profile_; }
    bool pending() const { return pending_; }
    bool currentKnown() const { return currentKnown_; }
    bool historyKnown() const { return historyKnown_; }
    bool canonicalKnown() const { return canonicalKnown_; }
    CompanionSource source() const { return source_; }
    const CurrentObservation& current() const { return current_; }
    const HistoryObservation& history() const { return history_; }
    const Canonical& canonicalState() const { return canonical_; }
    Admission admission() const { return admission_; }
    uint8_t error() const { return error_; }
private:
    CandidateProfile profile_=CandidateProfile::Chimeravox;
    uint32_t id_=0, started_=0,lastAccepted_=0;
    uint16_t sequence_=0;
    uint8_t expected_=0,request_=0,selector_=0,error_=0;
    bool ready_=false,pending_=false,retired_=false,currentKnown_=false,
         historyKnown_=false,canonicalKnown_=false;
    CompanionSource source_=CompanionSource::Unknown;
    Admission admission_=Admission::Accepted;
    CurrentObservation current_{};
    HistoryObservation history_{};
    Canonical canonical_{};
    MidiMessage command(uint8_t op,const uint8_t* p,uint8_t n,uint8_t reply,uint32_t now) {
        tick(now);
        if (!ready_ || pending_) return {};
        return issue(op,p,n,reply,now);
    }
    MidiMessage issue(uint8_t op,const uint8_t* p,uint8_t n,uint8_t reply,uint32_t now) {
        CompanionPacket f; f.op=static_cast<CompanionOp>(op);
        f.session=id_; f.sequence=op==1?0:uint16_t((sequence_+1)&kCompanionSequenceMask);
        f.size=n;
        for(unsigned i=0;i<n;++i) f.payload[i]=p[i];
        const auto m=encodeCompanion(f,true);
        if(m.size) {
            sequence_=f.sequence; expected_=reply; request_=op;
            selector_=n?p[0]:0; pending_=true; started_=now;
            // A request must not keep old observation marked current while in flight.
            if(op==14) canonicalKnown_=false;
            if(op==16) { if(selector_) historyKnown_=false; else currentKnown_=false; }
            if(reply==13) currentKnown_=historyKnown_=canonicalKnown_=false;
        }
        return m;
    }
};
} // namespace fm1::population
