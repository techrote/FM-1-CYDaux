#pragma once
#include "fm1/population_payload.hpp"
#include <cstdio>

namespace fm1::population {
// Candidate receipt decoder for PLATFORM cb3c87664141 population_wire.h.
// No registry allocation or session binding. Caller must correlate a live
// query's session, sequence, operation and selector before accepting data.
enum class Origin : uint8_t { Absent, Standalone, Current, Retired };
enum class ObservationResult { Invalid=-1, NotReady=0, Present=1 };
enum class Admission : uint8_t { Queued=1, Suppressed=2, Accepted=3 };
struct CurrentObservation {
    std::array<uint8_t,7> controls{}; // exact native selector order
    bool active=false, muted=false;
    uint8_t owner=0, pending=0;
    uint32_t commandVersion=0, panicSerial=0;
    Origin origin=Origin::Absent;
};
// Shared presentation of the exact applied receipt, not a local draft or meter.
inline void formatCurrentDetail(char* out, std::size_t size, const CurrentObservation* v) {
    if(!v) { std::snprintf(out,size,"OWNER / CMD / PANIC: UNKNOWN"); return; }
    std::snprintf(out,size,"OWNER %u CMD %lu PANIC %lu",unsigned(v->owner),
        static_cast<unsigned long>(v->commandVersion),static_cast<unsigned long>(v->panicSerial));
}
struct HistoryObservation {
    bool valid=false, hasEvent=false;
    Event event{};
    uint32_t eventId=0, eventVersion=0;
    Origin origin=Origin::Absent;
};
inline bool readByte(const uint8_t* p, uint8_t& v) {
    if (p[0]>127 || p[1]>1) return false;
    v=uint8_t(p[0] | (unsigned(p[1])<<7)); return true;
}
inline bool read32(const uint8_t* p, uint32_t& v) {
    if (p[4]>15) return false;
    uint32_t n=0;
    for (unsigned i=0;i<5;++i) {
        if (p[i]>127) return false;
        n |= uint32_t(p[i])<<(7*i);
    }
    v=n; return true;
}
inline bool decodeAdmission(const uint8_t* p, std::size_t n, Admission& out) {
    if (!p || n!=1 || p[0]<1 || p[0]>3) return false;
    out=static_cast<Admission>(p[0]); return true;
}
inline ObservationResult decodeCurrent(const uint8_t* p, std::size_t n,
                                       CurrentObservation& out) {
    if (!p || !n || p[0]!=0) return ObservationResult::Invalid;
    if (n==1) return ObservationResult::NotReady;
    if (n!=29) return ObservationResult::Invalid;
    CurrentObservation q;
    for (unsigned i=0;i<6;++i)
        if (!readByte(p+1+2*i,q.controls[i])) return ObservationResult::Invalid;
    q.controls[6]=p[13];
    if (q.controls[2]<50 || q.controls[2]>200 || p[13]<36 || p[13]>84 ||
        p[14]>1 || p[15]>127 || p[16]>1 || p[17]>127 || p[28]>3 ||
        ((p[14]!=0)!=(p[28]!=0)) ||
        !read32(p+18,q.commandVersion) || !read32(p+23,q.panicSerial))
        return ObservationResult::Invalid;
    q.active=p[14]!=0; q.owner=p[15]; q.muted=p[16]!=0; q.pending=p[17];
    q.origin=static_cast<Origin>(p[28]);
    out=q; return ObservationResult::Present;
}
inline ObservationResult decodeHistory(const uint8_t* p, std::size_t n,
                                       HistoryObservation& out) {
    if (!p || !n || p[0]!=1) return ObservationResult::Invalid;
    if (n==1) return ObservationResult::NotReady;
    if (n!=24 || p[1]>1 || p[23]>3) return ObservationResult::Invalid;
    HistoryObservation q;
    q.valid=p[1]!=0;
    if (!q.valid) {
        for (unsigned i=2;i<24;++i)
            if (p[i]) return ObservationResult::Invalid;
    } else {
        if (!p[23] || !read32(p+13,q.eventId) || !read32(p+18,q.eventVersion))
            return ObservationResult::Invalid;
        q.origin=static_cast<Origin>(p[23]);
        if (p[2]) {
            Event e{p[2],p[3],p[4],p[5],p[6],0,0};
            if (!get16(p+7,e.revision) || !get16(p+10,e.reference) || !valid(e))
                return ObservationResult::Invalid;
            q.event=e; q.hasEvent=true;
        } else {
            // Chimeravox may have an audio-started receipt without a Herald event.
            for (unsigned i=3;i<13;++i)
                if (p[i]) return ObservationResult::Invalid;
        }
    }
    out=q; return ObservationResult::Present;
}
} // namespace fm1::population
