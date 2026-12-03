#pragma once
#include "fm1/model.hpp"
#include "fm1/population_session.hpp"
#include <algorithm>
#include <cstdio>
#include <cstring>

namespace fm1::population {
// Opt-in common Ui adapter. The owner of the transport establishes the
// candidate lease and sends take() frames once; no default profile activation.
// No allocation, blocking I/O, local synthesis, or automatic mutation retry.
class ChimeravoxSurface {
public:
    explicit ChimeravoxSurface(CandidateSession& session): session_(session) {
        model_.firmware="Chimeravox";
        model_.subtitle="Candidate speech surface";
        model_.candidateSpeech=true;
        model_.companionEnabled=model_.speechSupported=true;
        model_.transport=TransportKind::Wifi;
        model_.profiles=1;
        model_.xyEnabled=model_.notesSupported=false;
        status("CONNECT MATCHING CANDIDATE");
        sync();
    }
    const UiModel& model() const { return model_; }
    static void action(void* context, UiAction a) {
        static_cast<ChimeravoxSurface*>(context)->dispatch(a);
    }
    void tick(uint32_t now) {
        now_=now;
        session_.tick(now);
        if (!matched() || sessionId_!=session_.sessionId()) {
            if (wasReady_) {
                ++model_.interactionEpoch;
                status("SESSION RETIRED; NO REPLAY");
            }
            clearTransfer(); clearGesture(); out_={}; job_=Job::None; panic_=false; readBoth_=false;
            if(wasReady_ || sessionId_!=session_.sessionId()) model_.speechStoreArmed=false;
        }
        if (matched() && (!wasReady_ || sessionId_!=session_.sessionId())) {
            ++model_.interactionEpoch;
            model_.speechStoreArmed=false;
            status("MATCHED; READ FOR APPLIED STATE");
        }
        if(wasReady_!=matched() || sessionId_!=session_.sessionId()) ++model_.revision;
        sessionId_=session_.sessionId(); wasReady_=matched();
        sync();
    }
    void transportLost() { model_.speechStoreArmed=false; if(session_.profile()==CandidateProfile::Chimeravox) session_.retire(); tick(now_); }
    bool transferActive() const { return length_!=0; }
    void dispatch(UiAction a) {
        ++model_.revision;
        if(a.type!=ActionType::SpeechMemory) model_.speechStoreArmed=false;
        switch(a.type) {
        case ActionType::SetPage:
            if(a.a==int(Page::Play)||a.a==int(Page::Mix)||a.a==int(Page::XY))
                model_.page=static_cast<Page>(a.a);
            break;
        case ActionType::NextControlBank:
            model_.controlBank^=1u; break;
        case ActionType::SpeechToggleMode:
            model_.speechMode^=1u; break;
        case ActionType::SpeechKey:
            if ((a.a==' ' || (a.a>='A'&&a.a<='Z') ||
                 (model_.speechMode && a.a>='0'&&a.a<='2')) &&
                 model_.speechLength<kUiSpeechTextMax) {
                model_.speechText[model_.speechLength++]=static_cast<char>(a.a);
                model_.speechText[model_.speechLength]=0;
            }
            break;
        case ActionType::SpeechBackspace:
            if(model_.speechLength) model_.speechText[--model_.speechLength]=0;
            break;
        case ActionType::SpeechClear:
            model_.speechLength=0; model_.speechText[0]=0; break;
        case ActionType::SpeechMemory:
            if(model_.page!=Page::Mix) break;
            if(a.a==-1) {
                model_.speechStoreArmed=!model_.speechStoreArmed && model_.speechLength!=0;
                status(model_.speechStoreArmed?"STORE DRAFT: CHOOSE A OR B":"STORE CANCELLED");
            } else if(a.a>=0 && a.a<2) {
                auto& slot=memory_[unsigned(a.a)];
                if(model_.speechStoreArmed) {
                    model_.speechStoreArmed=false;
                    if(!model_.speechLength) break;
                    slot.length=model_.speechLength; slot.mode=model_.speechMode;
                    std::memcpy(slot.text.data(),model_.speechText,slot.length+1);
                    model_.speechMemoryMask|=uint8_t(1u<<a.a);
                    status("PHRASE STORED LOCALLY; NO TX");
                } else if(slot.length) {
                    model_.speechLength=slot.length; model_.speechMode=slot.mode;
                    std::memcpy(model_.speechText,slot.text.data(),slot.length+1);
                    status("PHRASE RECALLED; SEND EXPLICITLY");
                }
            }
            break;
        case ActionType::SpeechSubmit:
            if(!idle() || !model_.speechLength) { status("NOT SENT: EMPTY OR BUSY"); break; }
            length_=model_.speechLength; offset_=0; mode_=model_.speechMode;
            std::memcpy(text_.data(),model_.speechText,length_);
            status("TEXT STAGED; WAIT FOR ADMISSION");
            break;
        case ActionType::SetControl:
            if(a.a>=0 && a.a<4 && a.b>=0 && a.b<=127) {
                const auto selector=unsigned(model_.controlBank)*4u+unsigned(a.a);
                if(selector<7 && gestureAllowed(selector)) {
                    const auto bit=uint8_t(1u<<selector);
                    gestureValues_[selector]=uint8_t(a.b);
                    // One latest local intent per real control, even during a
                    // read. Returning to the in-flight value cancels that slot.
                    if(job_==Job::Parameter && selector==sentSelector_ && a.b==sentValue_)
                        gestureMask_&=uint8_t(~bit);
                    else gestureMask_|=bit;
                    status("GESTURE LOCAL; READ FOR APPLIED STATE");
                }
            }
            break;
        case ActionType::Refresh:
            if(idle() && a.a>=0 && a.a<=2) {
                const bool both=a.a==2;
                queue(session_.applied(uint8_t(both?0:a.a),now_),a.a==1?Job::History:Job::Read);
                readBoth_=both && out_.size;
                if(readBoth_) status("READ BOTH: APPLIED / HISTORY");
            }
            break;
        case ActionType::Panic:
            if(matched()) {
                clearTransfer(); clearGesture(); readBoth_=false; panic_=true;
                status("PANIC REQUESTED");
            } else status("NO LIVE SESSION");
            break;
        default: break; // No legacy MIDI, preset, sequencer or demo fallback.
        }
        sync();
    }
    MidiMessage take(uint32_t now) {
        tick(now);
        if (!matched()) return {};
        if (!out_.size && !session_.pending() && job_==Job::None) {
            if (panic_) {
                panic_=false; queue(session_.panic(now),Job::Panic);
            } else if(readBoth_) {
                // Finish one bounded observation pair before queued gestures.
                readBoth_=false;
                queue(session_.applied(1,now),Job::History);
                if(!out_.size) status("HISTORY REFUSED; NO RETRY");
            } else if(gestureMask_) {
                // Round-robin bounded selection prevents one moving knob from
                // starving another. Sequence numbers are allocated only here.
                for(unsigned i=0;i<7;++i) {
                    const unsigned selector=(nextGesture_+i)%7;
                    const auto bit=uint8_t(1u<<selector);
                    if(!(gestureMask_&bit)) continue;
                    gestureMask_&=uint8_t(~bit);
                    sentSelector_=uint8_t(selector); sentValue_=gestureValues_[selector];
                    nextGesture_=uint8_t((selector+1)%7);
                    queue(session_.parameter(sentSelector_,sentValue_,now),Job::Parameter);
                    break;
                }
                if(!out_.size) { clearGesture(); status("GESTURE REFUSED; NO RETRY"); }
            } else if(length_) {
                if(offset_<length_) {
                    lastCount_=uint8_t(std::min<std::size_t>(kCompanionTextChunk,length_-offset_));
                    queue(session_.chunk(mode_,offset_,text_.data()+offset_,lastCount_,now),Job::Chunk);
                } else queue(session_.commit(mode_,length_,now),Job::Commit);
                if(!out_.size) { clearTransfer(); status("TRANSFER REFUSED; NOT RETRIED"); }
            }
        }
        const auto frame=out_; out_={};
        if(frame.size) { ++model_.transmitted; ++model_.revision; }
        sync();
        return frame;
    }
    Reply receive(const uint8_t* data,std::size_t size,uint32_t now) {
        if(session_.profile()!=CandidateProfile::Chimeravox || job_==Job::None) return Reply::Invalid;
        const auto result=session_.receive(data,size,now);
        if(result!=Reply::Invalid) {
            ++model_.received; ++model_.revision;
            const auto completed=job_; job_=Job::None;
            if(result==Reply::Error) {
                clearTransfer(); clearGesture(); readBoth_=false; status("ENDPOINT REFUSED; NO RETRY");
            } else if(result==Reply::Admitted) {
                switch(completed) {
                case Job::Chunk:
                    if(length_) offset_=uint16_t(offset_+lastCount_);
                    break;
                case Job::Commit:
                    clearTransfer(); status("QUEUED; AUDIO NOT YET OBSERVED"); break;
                case Job::Panic: status("PANIC ACCEPTED; READ TO VERIFY"); break;
                case Job::Parameter:
                    status(gestureMask_?"GESTURE LOCAL; READ FOR APPLIED STATE":"ACCEPTED; READ FOR APPLIED STATE"); break;
                default: break;
                }
            } else if(result==Reply::Observed) {
                if(completed==Job::History) {
                    const auto& h=session_.history();
                    if(h.valid) std::snprintf(model_.notice,sizeof model_.notice,"START %s ID%lu V%lu",h.origin==Origin::Current?"SESSION":h.origin==Origin::Retired?"RETIRED":"LOCAL",static_cast<unsigned long>(h.eventId),static_cast<unsigned long>(h.eventVersion));
                    else status("NO AUDIO START OBSERVED");
                } else status(gestureMask_?"GESTURE LOCAL; READ FOR APPLIED STATE":"APPLIED STATE OBSERVED");
            }
            else if(result==Reply::NotReady) status("APPLIED STATE NOT READY");
        }
        tick(now);
        return result;
    }
private:
    enum class Job { None, Parameter, Read, History, Chunk, Commit, Panic };
    CandidateSession& session_;
    UiModel model_{};
    MidiMessage out_{};
    Job job_=Job::None;
    std::array<char,kUiSpeechTextMax> text_{};
    struct Phrase { std::array<char,kUiSpeechTextMax+1> text{}; uint16_t length=0; uint8_t mode=0; };
    std::array<Phrase,2> memory_{}; // Volatile local drafts, never queued or replayed.
    uint16_t length_=0,offset_=0;
    uint8_t mode_=0,lastCount_=0;
    uint32_t now_=0,sessionId_=0;
    bool panic_=false,wasReady_=false,readBoth_=false;
    std::array<uint8_t,7> gestureValues_{};
    uint8_t gestureMask_=0,nextGesture_=0,sentSelector_=0,sentValue_=0;
    void status(const char* s) { std::snprintf(model_.notice,sizeof model_.notice,"%s",s); }
    void clearTransfer() { length_=offset_=0; lastCount_=0; }
    bool matched() const { return session_.profile()==CandidateProfile::Chimeravox && session_.ready(); }
    bool idle() const {
        return matched() && !session_.pending() && job_==Job::None &&
               !out_.size && !length_ && !panic_ && !gestureMask_ && !readBoth_;
    }
    void clearGesture() { gestureMask_=0; nextGesture_=0; }
    bool gestureAllowed(unsigned selector) const {
        // Read-only work and serialized parameter writes are not performance
        // barriers. Text transfers and panic remain exclusive.
        return selector<7 && matched() && !panic_ && !length_ &&
               (job_==Job::None || job_==Job::Parameter || job_==Job::Read || job_==Job::History);
    }
    void queue(MidiMessage m,Job job) {
        if(m.size) { out_=m; job_=job; }
    }
    void sync() {
        formatCurrentDetail(model_.candidateReceiptDetail,sizeof model_.candidateReceiptDetail,
                            matched() && session_.currentKnown()?&session_.current():nullptr);
        model_.companionReady=matched();
        model_.connection=matched()?ConnectionState::Connected:ConnectionState::Offline;
        model_.candidateBusy=!idle();
        model_.sourceLabel=matched()?(session_.source()==CompanionSource::EmulatedFirmware?"EMULATED FM-1":"PHYSICAL ENDPOINT REPORT"):"NO MATCHED ENDPOINT";
        auto origin=[](Origin o) { return o==Origin::Current?"SESSION":o==Origin::Retired?"RETIRED":o==Origin::Standalone?"LOCAL":"ABSENT"; };
        std::snprintf(model_.candidateAudio,sizeof model_.candidateAudio,"APPLIED: READ FOR AUDIO STATE");
        std::snprintf(model_.candidateHistory,sizeof model_.candidateHistory,"HISTORY: READ FOR STARTED SPEECH");
        if(matched() && session_.currentKnown()) {
            const auto& v=session_.current();
            std::snprintf(model_.candidateAudio,sizeof model_.candidateAudio,"AUDIO %s %s P%u RATE%u N%u",origin(v.origin),v.muted?"MUTED":v.active?"ON":"OFF",unsigned(v.controls[6]),unsigned(v.controls[2]),unsigned(v.pending));
        }
        if(matched() && session_.historyKnown()) {
            const auto& h=session_.history();
            if(h.valid) std::snprintf(model_.candidateHistory,sizeof model_.candidateHistory,"START %s ID%lu V%lu",origin(h.origin),static_cast<unsigned long>(h.eventId),static_cast<unsigned long>(h.eventVersion));
            else std::snprintf(model_.candidateHistory,sizeof model_.candidateHistory,"NO STARTED SPEECH OBSERVED");
        }
        static constexpr const char* labels[]={"Identity","Formant","Rate %","Breath","Effort","Roughness","Pitch"};
        for(unsigned i=0;i<4;++i) {
            const unsigned selector=unsigned(model_.controlBank)*4+i;
            auto& c=model_.controls[i];
            c=ControlView{selector<7?labels[selector]:"",-1,ValueOrigin::Unknown,selector<7&&gestureAllowed(selector)};
            if(selector<7 && matched() && session_.currentKnown()) {
                const unsigned value=session_.current().controls[selector];
                // Knob geometry uses nearest normalized position; the text
                // retains exact native readback, including 255.
                unsigned best=0,delta=1000;
                for(unsigned n=0;n<128;++n) {
                    unsigned v=0; scalarValue(selector,n,v);
                    const unsigned d=v>value?v-value:value-v;
                    if(d<delta) { delta=d; best=n; }
                }
                c.value=int16_t(best); c.origin=ValueOrigin::Device;
                std::snprintf(c.display,sizeof c.display,"%u",value);
            }
        }
    }
};
} // namespace fm1::population
