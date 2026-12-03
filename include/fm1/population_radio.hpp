#pragma once
#include "fm1/population_link.hpp"
namespace fm1::population {
// Loop-owned adapter. The radio worker authenticates TCP, reports readiness
// and generation, and owns delivery. Candidate frames are consumed once.
class CandidateRadio {
public:
    enum class Phase { Idle, Waiting, Active, Closing };
    Phase phase() const { return phase_; }
    // Error 3 is a session refusal, not a unique capacity diagnosis.
    const char* closeNotice(const char* fallback) const {
        return discoveryRefused_ ? "SESSION REFUSED (3): RECONNECT OR USE STANDALONE" : fallback;
    }
    bool canStart(uint32_t now) const {
        return phase_==Phase::Idle && (!guard_ || uint32_t(now-retiredAt_)>=1600u);
    }
    // Seed once at boot. A pre-ready radio failure never issues a Discovery.
    bool seedSessionSequence(uint32_t seed) {
        if(generation_ || seeded_) return false;
        lastReadySession_=seed&kCompanionSessionMask; seeded_=true; return true;
    }
    bool startNext(CandidateProfile profile, CompanionSource source, uint32_t generation,
                   uint32_t now) {
        if(!seeded_) return false;
        const auto next=(lastReadySession_+1u)&kCompanionSessionMask;
        return start(profile,source,generation,next?next:1u,now);
    }
    bool start(CandidateProfile profile, CompanionSource source, uint32_t generation,
               uint32_t session, uint32_t now) {
        if(!canStart(now) || !generation || generation==generation_ || !session ||
           session>kCompanionSessionMask || session==link_.session().sessionId() ||
           (profile!=CandidateProfile::Chimeravox && profile!=CandidateProfile::Herald) ||
           (source!=CompanionSource::EmulatedFirmware && source!=CompanionSource::PhysicalDevice)) return false;
        profile_=profile; source_=source; generation_=generation; session_=session;
        discoveryRefused_=false; phase_=Phase::Waiting; return true;
    }
    bool ready(uint32_t generation, bool mock, uint32_t now) {
        if(generation!=generation_ || phase_!=Phase::Waiting) return false;
        if(mock || !link_.begin(profile_,source_,generation_,session_,now)) return false;
        // Consume before any send is possible, even if later delivery is ambiguous.
        lastReadySession_=session_;
        phase_=Phase::Active; return true;
    }
    Reply receive(uint32_t generation,const uint8_t* bytes,std::size_t size,uint32_t now) {
        if(phase_!=Phase::Active || generation!=generation_) return Reply::Invalid;
        const bool discovering=!link_.session().ready();
        const auto result=link_.receive(generation,bytes,size,now);
        if(discovering && result==Reply::Error && link_.session().error()==3) discoveryRefused_=true;
        return result;
    }
    template<class Send> bool pump(uint32_t now,Send send) {
        if(phase_!=Phase::Active) return true;
        const auto frame=link_.take(now);
        if(frame.size && !send(frame)) link_.sendFailed(generation_,now);
        return !link_.needsClose();
    }
    void closing(uint32_t newGeneration,uint32_t now) {
        if(phase_==Phase::Idle || phase_==Phase::Closing) return;
        link_.transportLost(generation_,now); generation_=newGeneration; phase_=Phase::Closing;
    }
    bool lost(uint32_t generation,uint32_t now) {
        if(phase_==Phase::Idle || generation!=generation_) return false;
        link_.transportLost(generation_,now); phase_=Phase::Idle;
        guard_=true; retiredAt_=now; return true;
    }
    const UiModel& model() const { return link_.model(); }
    void dispatch(UiAction a) { if(phase_==Phase::Active) link_.dispatch(a); }
private:
    CandidateLink link_;
    Phase phase_=Phase::Idle;
    CandidateProfile profile_=CandidateProfile::Chimeravox;
    CompanionSource source_=CompanionSource::Unknown;
    uint32_t generation_=0,session_=0,retiredAt_=0;
    uint32_t lastReadySession_=0;
    bool guard_=false,discoveryRefused_=false,seeded_=false;
};
} // namespace fm1::population
