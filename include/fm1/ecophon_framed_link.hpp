#pragma once
#include "fm1/companion.hpp"
#include "fm1/ecophon_candidate_session.h"
#include <algorithm>

namespace fm1 {
// Foreground adapter for the explicit emulated Ecophon candidate. Only the
// caller's authenticated readiness callback may open it. No wire-derived peer,
// implicit reconnect, hardware-source claim, or optimistic state publication.
class EcophonFramedLink {
public:
    struct Receipt {
        uint32_t generation = 0, session = 0, ticket = 0;
        uint8_t outcome = CYD_ECO_INVALID;
        bool acknowledged = false;
    };
    static constexpr uint32_t kSendIntervalMs = 20;
    bool open(uint32_t generation, uint32_t peer, uint32_t session, bool mock, uint32_t now) {
        if (mock || !cyd_eco_link_open(&link_,generation,peer,session,2,now)) return false;
        sent_ = false; receipt_ = {}; return true;
    }
    void close() { cyd_eco_link_close(&link_); }
    bool active() const { return link_.edit.phase != CYD_ECO_OFFLINE; }
    bool ready() const { return active() && link_.ready; }
    bool idle() const { return ready() && !link_.waiting_op && link_.edit.phase == CYD_ECO_IDLE; }
    const Receipt& receipt() const { return receipt_; } // historical, never live telemetry
    bool begin(unsigned f, unsigned s, unsigned p, unsigned intent, uint32_t now) {
        if (!cyd_eco_link_begin(&link_,f,s,p,intent,now)) return false;
        receipt_ = {}; return true;
    }
    // One frame per call and at most 50 frames/s, including BUSY and polls.
    // A failed/ambiguous send retires the whole link. Caller closes transport.
    // Send must not reenter the adapter; readiness/receive are foreground events.
    template<class Send> bool pump(uint32_t now, Send send) {
        cyd_eco_link_tick(&link_,now);
        if (!active()) return false;
        if (sent_ && uint32_t(now-lastSend_) < kSendIntervalMs) return true;
        CydEcoLinkFrame frame{};
        if (!cyd_eco_link_next(&link_,&frame,now)) return active();
        CompanionPacket packet{};
        packet.session=frame.session; packet.sequence=frame.sequence;
        packet.major=frame.major; packet.minor=frame.minor;
        packet.op=static_cast<CompanionOp>(frame.op); packet.size=frame.size;
        std::copy_n(frame.payload,frame.size,packet.payload.begin());
        const auto message=encodeCompanion(packet,CompanionFrameScope::EcophonCandidate);
        if (!message.size || !send(message)) { close(); return false; }
        sent_=true; lastSend_=now; return true;
    }
    bool receive(uint32_t generation, uint32_t peer, const uint8_t* data, std::size_t size, uint32_t now) {
        CompanionPacket packet{};
        if (!active() || !decodeCompanion(data,size,packet,CompanionFrameScope::EcophonCandidate)) return false;
        CydEcoLinkFrame frame{};
        if (packet.size>sizeof frame.payload) return false;
        frame.session=packet.session; frame.sequence=packet.sequence;
        frame.major=packet.major; frame.minor=packet.minor;
        frame.op=static_cast<uint8_t>(packet.op); frame.size=packet.size;
        std::copy_n(packet.payload.begin(),packet.size,frame.payload);
        if (!cyd_eco_link_receive(&link_,generation,peer,&frame,now)) return false;
        if (link_.edit.phase==CYD_ECO_ACK_WAIT) {
            receipt_={generation,frame.session,link_.edit.edit.ticket,link_.edit.terminal,false};
        } else if (frame.op==CYD_ECO_WIRE_ACK_REPLY && receipt_.ticket==link_.edit.edit.ticket) {
            receipt_.acknowledged=true;
        }
        return true;
    }
private:
    CydEcoLink link_{};
    Receipt receipt_{};
    uint32_t lastSend_=0;
    bool sent_=false;
};
} // namespace fm1
