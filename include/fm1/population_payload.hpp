#pragma once
#include <array>
#include <cstddef>
#include <cstdint>

namespace fm1::population {
// Candidate payload seam for PLATFORM e4ff7684d36e. No profile or opcode
// allocation. Canonical state is not an applied-audio observation.
struct Event {
    uint8_t version, source, kind, urgency, certainty;
    uint16_t revision, reference;
};
struct Canonical { Event event; bool active; };
using DefaultPayload = std::array<uint8_t,16>;
enum class CanonicalResult { Invalid = -1, Unseen = 0, Present = 1 };

// Native-selector order: identity, formant, rate, breath, effort, roughness,
// pitch. Display actual floor-mapped values; native readback stays separate.
inline bool scalarValue(unsigned selector, unsigned midi7, unsigned& native) {
    if (selector > 6 || midi7 > 127) return false;
    native = selector == 2 ? 50 + 150*midi7/127 :
             selector == 6 ? 36 + 48*midi7/127 : 2*midi7;
    return true;
}
// Herald event draft sliders use the validated Event domains. Like voice
// sliders they only edit local fields until explicit submission.
inline constexpr std::array<unsigned,4> heraldEventMax{{3,4,3,3}};
inline unsigned heraldEventValue(unsigned index,unsigned normalized) {
    return (normalized*heraldEventMax[index]+63u)/127u;
}
inline unsigned heraldEventPosition(unsigned index,unsigned value) {
    const auto hi=heraldEventMax[index];
    return ((value>hi?hi:value)*127u+hi/2u)/hi;
}
// Herald voice draft sliders use the same native ranges as encodeDefault.
inline constexpr std::array<unsigned,4> heraldVoiceMin{{0,36,50,36}};
inline constexpr std::array<unsigned,4> heraldVoiceMax{{4,84,200,84}};
inline unsigned heraldVoiceValue(unsigned index,unsigned normalized) {
    const auto lo=heraldVoiceMin[index], hi=heraldVoiceMax[index];
    return lo+(normalized*(hi-lo)+63u)/127u;
}
inline unsigned heraldVoicePosition(unsigned index,unsigned value) {
    const auto lo=heraldVoiceMin[index], hi=heraldVoiceMax[index];
    const auto bounded=value<lo?lo:value>hi?hi:value;
    return ((bounded-lo)*127u+(hi-lo)/2u)/(hi-lo);
}
inline bool valid(const Event& e) {
    if (e.version != 1 || e.source >= 4 || e.kind >= 5 ||
        e.urgency > 3 || e.certainty > 3 || !e.revision) return false;
    const bool reference = e.kind == 1 || e.kind == 3 || e.kind == 4;
    return reference ? e.reference && e.reference < e.revision : !e.reference;
}
inline void put16(uint8_t* p, uint16_t v) {
    p[0] = uint8_t(v & 127); p[1] = uint8_t((v >> 7) & 127);
    p[2] = uint8_t(v >> 14);
}
inline bool get16(const uint8_t* p, uint16_t& v) {
    if (p[0] > 127 || p[1] > 127 || p[2] > 3) return false;
    v = uint16_t(uint32_t(p[0]) | (uint32_t(p[1]) << 7) | (uint32_t(p[2]) << 14));
    return true;
}
inline bool encodeDefault(const Event& e, unsigned style, unsigned pitch,
                          unsigned rate, unsigned owner, DefaultPayload& output) {
    if (!valid(e) || style >= 5 || pitch < 36 || pitch > 84 ||
        rate < 50 || rate > 200 || owner < 36 || owner > 84) return false;
    DefaultPayload p{{e.version,e.source,e.kind,e.urgency,e.certainty}};
    put16(p.data()+5,e.revision); put16(p.data()+8,e.reference);
    p[11]=uint8_t(style); p[12]=uint8_t(pitch);
    p[13]=uint8_t(rate & 127); p[14]=uint8_t(rate >> 7); p[15]=uint8_t(owner);
    output=p; return true;
}
// Caller must first correlate session, sequence, opcode and live query.
// Empty is explicitly unseen. Clear displayed state on Unseen; never replay
// feedback. Invalid and unseen leave the output unchanged.
inline CanonicalResult decodeCanonical(const uint8_t* p, std::size_t n,
                                       unsigned expectedSource, Canonical& output) {
    if (expectedSource >= 4) return CanonicalResult::Invalid;
    if (!n) return CanonicalResult::Unseen;
    if (!p || n != 12 || p[11] > 1) return CanonicalResult::Invalid;
    Event e{p[0],p[1],p[2],p[3],p[4],0,0};
    if (!get16(p+5,e.revision) || !get16(p+8,e.reference) ||
        !valid(e) || e.source != expectedSource) return CanonicalResult::Invalid;
    output={e,p[11]!=0}; return CanonicalResult::Present;
}
} // namespace fm1::population
