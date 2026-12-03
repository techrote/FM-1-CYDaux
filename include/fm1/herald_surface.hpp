#pragma once
#include "fm1/model.hpp"
#include "fm1/population_session.hpp"
#include <algorithm>
#include <cstdio>

namespace fm1::population {
// Opt-in typed editor. Same CandidateSession, same UI hit-testing and transport
// seam as Chimeravox. Fields are local drafts, never observations. No retry.
class HeraldSurface {
public:
    explicit HeraldSurface(CandidateSession& session): session_(session) {
        model_.firmware="Semantic Herald"; model_.subtitle="Candidate typed events";
        model_.candidateHerald=model_.companionEnabled=true;
        model_.transport=TransportKind::Wifi; model_.profiles=1;
        model_.xyEnabled=model_.notesSupported=false;
        model_.heraldFields={{0,2,2,2,1,0,1,60,125,48}};
        status("CONNECT MATCHING CANDIDATE"); sync();
    }
    const UiModel& model() const { return model_; }
    static void action(void* context, UiAction a) {
        static_cast<HeraldSurface*>(context)->dispatch(a);
    }
    void tick(uint32_t now) {
        now_=now; session_.tick(now);
        const bool ready=matched();
        if (!ready || sessionId_!=session_.sessionId()) {
            if (wasReady_) {
                ++model_.interactionEpoch; status("SESSION RETIRED; NO REPLAY");
            }
            intent_=inflight_=Job::None; panic_=false; canonicalSeen_=false; readAll_=false;
        }
        if (ready && (!wasReady_ || sessionId_!=session_.sessionId())) {
            ++model_.interactionEpoch; status("MATCHED; DRAFT IS LOCAL");
        }
        if(wasReady_!=ready || sessionId_!=session_.sessionId()) ++model_.revision;
        sessionId_=session_.sessionId(); wasReady_=ready; sync();
    }
    void transportLost() {
        if(session_.profile()==CandidateProfile::Herald) session_.retire();
        tick(now_);
    }
    void dispatch(UiAction a) {
        tick(now_);
        ++model_.revision;
        switch(a.type) {
        case ActionType::SetPage:
            if(a.a>=0 && a.a<=3) model_.page=static_cast<Page>(a.a);
            break;
        case ActionType::SetControl: // Herald field index and signed local delta.
            if(a.a>=0 && a.a<10 && intent_==Job::None) {
                static constexpr int lo[]={0,0,0,0,1,0,0,36,50,36};
                static constexpr int hi[]={3,4,3,3,65535,65535,4,84,200,84};
                const auto i=unsigned(a.a);
                model_.heraldFields[i]=uint16_t(std::max(lo[i],std::min(hi[i],int(model_.heraldFields[i])+int(a.b))));
            }
            break;
        case ActionType::SetLevel: // Event and voice drafts; no wire mutation.
            if(a.b>=0 && a.b<=127 && intent_==Job::None) {
                if(a.a>=0 && a.a<4)
                    model_.heraldFields[unsigned(a.a)]=uint16_t(heraldEventValue(unsigned(a.a),unsigned(a.b)));
                else if(a.a>=6 && a.a<10)
                    model_.heraldFields[unsigned(a.a)]=uint16_t(heraldVoiceValue(unsigned(a.a)-6,unsigned(a.b)));
            }
            break;
        case ActionType::HeraldPrepareNext:
            if(canPrepare()) {
                auto& f=model_.heraldFields;
                const auto revision=session_.canonicalKnown()?session_.canonicalState().event.revision:0u;
                f[4]=uint16_t(revision+1u);
                f[5]=needsReference()?uint16_t(revision):0;
                status("IDS PREPARED; LOCAL DRAFT ONLY");
            } else status("READ SOURCE; CHECK KIND / REVISION");
            break;
        case ActionType::SpeechSubmit:
            if(idle() && valid(event())) {
                intent_=Job::Event; canonicalSeen_=false; status("LOCAL EVENT; WAIT FOR ADMISSION");
            } else status("NOT SENT: INVALID OR BUSY");
            break;
        case ActionType::Refresh:
            if(idle() && a.a>=0 && a.a<=3) {
                readAll_=a.a==3;
                intent_=(a.a==0 || readAll_)?Job::Canonical:a.a==1?Job::Current:Job::History;
                if(intent_==Job::Canonical) canonicalSeen_=false;
                if(readAll_) status("READ ALL: CANON / AUDIO / HISTORY");
            }
            break;
        case ActionType::Panic:
            if(matched()) { intent_=Job::None; panic_=true; canonicalSeen_=false; readAll_=false; status("PANIC REQUESTED"); }
            else status("NO LIVE SESSION");
            break;
        default: break;
        }
        sync();
    }
    MidiMessage take(uint32_t now) {
        tick(now);
        if(!matched() || session_.pending() || inflight_!=Job::None) return {};
        const auto job=panic_?Job::Panic:intent_;
        panic_=false; intent_=Job::None;
        MidiMessage m{};
        const auto& f=model_.heraldFields;
        switch(job) {
        case Job::Event: m=session_.herald(event(),f[6],f[7],f[8],f[9],now); break;
        case Job::Canonical:
            querySource_=uint8_t(f[0]); m=session_.canonical(querySource_,now); break;
        case Job::Current: m=session_.applied(0,now); break;
        case Job::History: m=session_.applied(1,now); break;
        case Job::Panic:
            canonicalSeen_=false; m=session_.panic(now); break;
        case Job::None: break;
        }
        if(m.size) { inflight_=job; ++model_.transmitted; ++model_.revision; }
        else if(job!=Job::None) { readAll_=false; status("REQUEST REFUSED; NO RETRY"); }
        sync(); return m;
    }
    Reply receive(const uint8_t* data,std::size_t size,uint32_t now) {
        tick(now);
        if(!matched() || inflight_==Job::None) return Reply::Invalid;
        const auto reply=session_.receive(data,size,now);
        if(reply!=Reply::Invalid) {
            const auto job=inflight_; inflight_=Job::None; ++model_.received; ++model_.revision;
            if(reply==Reply::Error) status("ENDPOINT REFUSED; NO RETRY");
            else if(reply==Reply::Admitted) {
                if(job==Job::Panic) status("PANIC ACCEPTED; READ TO VERIFY");
                else status(session_.admission()==Admission::Suppressed?
                    "SUPPRESSED; CANONICAL MAY ADVANCE":"QUEUED; AUDIO NOT YET OBSERVED");
            } else if(reply==Reply::Observed || reply==Reply::Unseen) {
                if(job==Job::Canonical && !panic_) canonicalSeen_=true;
                status(reply==Reply::Unseen?"CANONICAL SOURCE UNSEEN":"OBSERVATION RECEIVED");
            } else if(reply==Reply::NotReady) status("AUDIO OBSERVATION NOT READY");
            // A bounded sequential read, not an atomic device snapshot. No retry.
            if(readAll_) {
                if(reply==Reply::Error || panic_) readAll_=false;
                else if(job==Job::Canonical) intent_=Job::Current;
                else if(job==Job::Current) intent_=Job::History;
                else { readAll_=false; status("READ ALL DONE; CHECK OBSERVATIONS"); }
            }
        }
        tick(now); return reply;
    }
private:
    enum class Job {None,Event,Canonical,Current,History,Panic};
    CandidateSession& session_;
    UiModel model_{};
    Job intent_=Job::None,inflight_=Job::None;
    uint32_t now_=0,sessionId_=0;
    uint8_t querySource_=0;
    bool panic_=false,wasReady_=false,canonicalSeen_=false,readAll_=false;
    Event event() const {
        const auto& f=model_.heraldFields;
        return {1,uint8_t(f[0]),uint8_t(f[1]),uint8_t(f[2]),uint8_t(f[3]),f[4],f[5]};
    }
    bool matched() const { return session_.profile()==CandidateProfile::Herald && session_.ready(); }
    bool idle() const { return matched() && !session_.pending() && intent_==Job::None && inflight_==Job::None && !panic_; }
    bool needsReference() const {
        const auto k=model_.heraldFields[1]; return k==1 || k==3 || k==4;
    }
    bool canPrepare() const {
        if(!idle() || !canonicalSeen_ || querySource_!=model_.heraldFields[0]) return false;
        if(!session_.canonicalKnown()) return !needsReference();
        const auto& c=session_.canonicalState();
        return c.event.revision!=65535u && (!needsReference() || c.active);
    }
    void status(const char* s) { std::snprintf(model_.notice,sizeof model_.notice,"%s",s); }
    static const char* origin(Origin o) {
        switch(o) {case Origin::Standalone:return "LOCAL";case Origin::Current:return "SESSION";
        case Origin::Retired:return "RETIRED";default:return "ABSENT";}
    }
    void sync() {
        formatCurrentDetail(model_.candidateReceiptDetail,sizeof model_.candidateReceiptDetail,
                            matched() && session_.currentKnown()?&session_.current():nullptr);
        model_.companionReady=matched();
        model_.connection=matched()?ConnectionState::Connected:ConnectionState::Offline;
        model_.candidateBusy=!idle(); model_.heraldSubmitEnabled=idle()&&valid(event());
        model_.heraldPrepareEnabled=canPrepare();
        auto& c=model_.heraldCanonical; auto& a=model_.heraldApplied; auto& h=model_.heraldHistory;
        std::snprintf(c,sizeof c,"CANONICAL: READ SOURCE %u",unsigned(model_.heraldFields[0]));
        std::snprintf(a,sizeof a,"APPLIED: READ FOR AUDIO STATE");
        std::snprintf(h,sizeof h,"HISTORY: READ FOR STARTED EVENT");
        if(!matched()) return;
        if(canonicalSeen_ && querySource_==model_.heraldFields[0]) {
            if(session_.canonicalKnown()) {
                const auto& v=session_.canonicalState();
                std::snprintf(c,sizeof c,"CAN S%u K%u REV%u REF%u %s",unsigned(v.event.source),unsigned(v.event.kind),
                    unsigned(v.event.revision),unsigned(v.event.reference),v.active?"ACTIVE":"INACTIVE");
            } else std::snprintf(c,sizeof c,"CANONICAL SOURCE %u UNSEEN",unsigned(querySource_));
        }
        if(session_.currentKnown()) {
            const auto& v=session_.current();
            std::snprintf(a,sizeof a,"AUDIO %s %s P%u RATE%u N%u",origin(v.origin),v.muted?"MUTED":v.active?"ON":"OFF",
                unsigned(v.controls[6]),unsigned(v.controls[2]),unsigned(v.pending));
        }
        if(session_.historyKnown()) {
            const auto& v=session_.history();
            if(v.valid && v.hasEvent)
                std::snprintf(h,sizeof h,"START %s S%u K%u R%u F%u",origin(v.origin),unsigned(v.event.source),
                    unsigned(v.event.kind),unsigned(v.event.revision),unsigned(v.event.reference));
            else std::snprintf(h,sizeof h,"NO STARTED TYPED EVENT");
        }
    }
};
} // namespace fm1::population
