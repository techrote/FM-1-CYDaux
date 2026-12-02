#pragma once
#include "fm1/population_surface.hpp"
#include "fm1/herald_surface.hpp"
namespace fm1::population {
// Shared candidate transport route. Caller owns authenticated transport,
// generation, fresh session ID and delivery. Close on any ambiguous send.
// No legacy registry changes, retries or local audio substitution.
class CandidateLink {
public:
    CandidateLink():chimera_(session_),herald_(session_) {}
    CandidateLink(const CandidateLink&)=delete;
    CandidateLink& operator=(const CandidateLink&)=delete;
    bool begin(CandidateProfile profile,CompanionSource expected,uint32_t generation,
               uint32_t sessionId,uint32_t now) {
        if(active_ || !generation || generation==generation_ ||
            (expected!=CompanionSource::EmulatedFirmware && expected!=CompanionSource::PhysicalDevice) ||
            !session_.begin(profile,sessionId)) return false;
        generation_=generation; expected_=expected; active_=true; close_=false;
        discovery_=false; last_=now; tick(now); return true;
    }
    bool needsClose() const { return close_; }
    bool active() const { return active_; }
    const CandidateSession& session() const { return session_; }
    const UiModel& model() const { return isHerald()?herald_.model():chimera_.model(); }
    static void action(void* ctx,UiAction a) { static_cast<CandidateLink*>(ctx)->dispatch(a); }
    void dispatch(UiAction a) { if(isHerald()) herald_.dispatch(a); else chimera_.dispatch(a); }
    void tick(uint32_t now) {
        session_.tick(now); chimera_.tick(now); herald_.tick(now);
        if(active_ && session_.retired()) close_=true;
    }
    MidiMessage take(uint32_t now,bool poll=true) {
        tick(now);
        if(!active_ || close_) return {};
        if(!discovery_) { discovery_=true; return session_.discover(now); }
        if(!session_.ready()) return {};
        auto frame=isHerald()?herald_.take(now):chimera_.take(now);
        // Prioritize user intent; bounded read-only lease refresh when idle.
        if(!frame.size && poll && !model().candidateBusy && uint32_t(now-last_)>=500u) {
            dispatch({ActionType::Refresh,int16_t(isHerald()?1:0)});
            frame=isHerald()?herald_.take(now):chimera_.take(now);
        }
        return frame;
    }
    Reply receive(uint32_t generation,const uint8_t* bytes,std::size_t size,uint32_t now) {
        tick(now);
        if(!active_ || close_ || generation!=generation_) return Reply::Invalid;
        Reply result;
        if(!session_.ready()) {
            result=session_.receive(bytes,size,now);
            if(result==Reply::Identity && session_.source()!=expected_) {
                retire(now); return Reply::Invalid;
            }
        } else result=isHerald()?herald_.receive(bytes,size,now):chimera_.receive(bytes,size,now);
        if(result!=Reply::Invalid) last_=now;
        tick(now); return result;
    }
    void sendFailed(uint32_t generation,uint32_t now) {
        if(active_ && generation==generation_) retire(now);
    }
    void transportLost(uint32_t generation,uint32_t now) {
        if(active_ && generation==generation_) { retire(now); active_=false; close_=false; }
    }
private:
    CandidateSession session_;
    ChimeravoxSurface chimera_;
    HeraldSurface herald_;
    CompanionSource expected_=CompanionSource::Unknown;
    uint32_t generation_=0,last_=0;
    bool active_=false,close_=false,discovery_=false;
    bool isHerald() const { return session_.profile()==CandidateProfile::Herald; }
    void retire(uint32_t now) { session_.retire(); close_=true; tick(now); }
};
} // namespace fm1::population
