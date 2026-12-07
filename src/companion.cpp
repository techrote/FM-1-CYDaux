#include "fm1/companion.hpp"
#include "fm1/ecophon_candidate_wire.h"
#include <algorithm>
#include <cstdio>
#include <cstring>

namespace fm1 {
namespace {
constexpr uint16_t kCapabilities = CompanionNotes | CompanionParameters | CompanionPresets |
                                  CompanionXY | CompanionTelemetry;
constexpr uint16_t kSpeechCapabilities = kCapabilities | CompanionText;
const char* const kCharacters[] = {"Bloom Bark", "Formant Snarl", "Upper Chop", "Split Maul", "Crushed Teeth", "Harmonic Rip"};
const char* const kZaagPresets[] = {"Native Bark", "Throat Walk", "Flea Circuit", "Iron Bellows", "Crushed Teeth Native", "Wire Lattice"};
const char* const kOrbitRites[] = {"Amber", "Iron", "Abyss"};
const char* const kMaterials[] = {"Ceramic", "Woodglass", "Alien metal", "Membrane"};
const char* const kVoxPresets[] = {"Machine Voice", "Formant Instrument", "Artificial Language", "Cyber Sand"};
const char* const kGlossModes[] = {"Generate", "Text Derived", "Phonetic"};
const char* const kPitchScales[] = {"Open Fifths", "Minor", "Whole Tone", "Chromatic"};
const char* const kPhoneticInventories[] = {"Balanced", "Sonorant", "Fricative", "Plosive"};
constexpr CompanionParameter continuous(const char* id, const char* label, uint8_t cc, int16_t initial) {
    return {id, label, ParameterKind::Continuous, 0, 127, initial, cc, "", nullptr, 0, true};
}
constexpr CompanionParameter unused() {
    return {"", "", ParameterKind::ReadOnly, 0, 0, 0, 0, "", nullptr, 0, false};
}
const CompanionProfile kProfiles[] = {
    {CompanionInstrument::ZaaggenZ, "zaaggenz-native", "1.0", 1, 0, kCapabilities,
     {{continuous("grit", "Grit", 16, 90), continuous("vowel", "Vowel", 17, 60),
       continuous("motion", "Motion", 18, 42),
       {"character", "Character", ParameterKind::Enumeration, 0, 5, 0, 19, "", kCharacters, 6, true},
       continuous("attack", "Attack", 20, 5), continuous("release", "Release", 21, 35),
       continuous("body", "Body", 22, 20), continuous("sub", "Sub", 23, 40)}},
     0xff, kZaagPresets, 6, 0, 127, "ac21d089e7afce6bc7adc555deb0ce90b56a39cd", false},
    {CompanionInstrument::Xenoresonator, "xenoresonator-native", "1.0", 1, 0, kCapabilities,
     {{continuous("excitation", "Excite", 16, 76), continuous("damping", "Damping", 17, 38),
       continuous("coupling", "Coupling", 18, 48),
       {"material", "Material", ParameterKind::Enumeration, 0, 3, 0, 19, "", kMaterials, 4, true},
       unused(), unused(), unused(), unused()}},
     0x0f, kMaterials, 4, 36, 84, "fa27a317bb116f2afb62a710876f96314756f814", false},
    {CompanionInstrument::Grimoire, "grimoire-native", "1.0", 1, 0, kCapabilities,
     {{continuous("pitch_x", "Pitch X", 16, 48), continuous("material_y", "Material Y", 17, 70),
       unused(), unused(), unused(), unused(), unused(), unused()}},
     0x03, kOrbitRites, 3, 36, 59, "ca1b83a5f6c8f1e87dea671f93f7e2a6d3bc432f", false},
    {CompanionInstrument::Voxform, "voxform-native", "1.0", 1, 0, kSpeechCapabilities,
     {{{"morph", "Vowel space", ParameterKind::Continuous, 0, 254, 128, 16, "", nullptr, 0, true},
       {"articulation", "Articulation", ParameterKind::Continuous, 0, 254, 190, 17, "", nullptr, 0, true},
       {"rate", "Speech rate", ParameterKind::Continuous, 50, 200, 100, 18, "%", nullptr, 0, true},
       {"whisper", "Whisper", ParameterKind::Continuous, 0, 254, 0, 19, "", nullptr, 0, true},
       {"tilt", "Spectral tilt", ParameterKind::Continuous, 0, 254, 170, 20, "", nullptr, 0, true},
       unused(), unused(), unused()}},
     0x1f, kVoxPresets, 4, 36, 84, "fa98e104325ffb140e8a896c53fe45aa2799d61f", false},
    {CompanionInstrument::Glossolalia, "glossolalia-native", "1.0", 1, 0, kSpeechCapabilities,
     {{{"syllables", "Syllables", ParameterKind::Continuous, 1, 32, 13, 16, "", nullptr, 0, true},
       {"complexity", "Complexity", ParameterKind::Continuous, 0, 254, 160, 17, "", nullptr, 0, true},
       {"mutation", "Mutation", ParameterKind::Continuous, 0, 254, 40, 18, "", nullptr, 0, true},
       {"density", "Density", ParameterKind::Continuous, 0, 254, 160, 19, "", nullptr, 0, true},
       {"bpm", "Quantise BPM", ParameterKind::Continuous, 40, 240, 120, 20, "BPM", nullptr, 0, true},
       {"scale", "Pitch scale", ParameterKind::Enumeration, 0, 3, 0, 21, "", kPitchScales, 4, true},
       {"seed", "Seed", ParameterKind::Continuous, 0, 127, 17, 22, "", nullptr, 0, true},
       {"inventory", "Inventory", ParameterKind::Enumeration, 0, 3, 0, 23, "", kPhoneticInventories, 4, true}}},
     0xff, kGlossModes, 3, 36, 84, "fa98e104325ffb140e8a896c53fe45aa2799d61f", false},
};
bool textValid(const char* s, std::size_t maximum, bool allowEmpty = false) {
    if (!s || (!allowEmpty && !s[0])) return false;
    for (std::size_t i = 0; i <= maximum; ++i) {
        const unsigned char ch = static_cast<unsigned char>(s[i]);
        if (!ch) return true;
        if (ch < 32 || ch > 126) return false;
    }
    return false;
}
bool operationValid(CompanionOp op, uint8_t size, CompanionFrameScope scope) {
    if (scope == CompanionFrameScope::EcophonCandidate) {
        switch (static_cast<uint8_t>(op)) {
            case 1: case 9: return size == 1;
            case 2: return size == 6;
            case CYD_ECO_WIRE_SUBMIT: return size == 12;
            case CYD_ECO_WIRE_POLL: case CYD_ECO_WIRE_ACK: return size == 5;
            case CYD_ECO_WIRE_SUBMIT_REPLY: case CYD_ECO_WIRE_POLL_REPLY:
            case CYD_ECO_WIRE_ACK_REPLY: return size == 6;
            default: return false;
        }
    }
    // Explicitly opted-in speech candidate frames; legacy callers still reject these.
    if (scope == CompanionFrameScope::SpeechCandidate) {
        switch (static_cast<uint8_t>(op)) {
            case 12: return size == 16;
            case 13: case 14: case 16: return size == 1;
            case 15: return size == 0 || size == 12;
            case 17: return size == 1 || size == 24 || size == 29;
            default: break;
        }
    }
    switch (op) {
        case CompanionOp::Discover: return size == 1;
        case CompanionOp::Identity: return size == 6;
        case CompanionOp::GetState: case CompanionOp::Panic: return size == 0;
        case CompanionOp::State: return size == 23;
        case CompanionOp::SetParameter: case CompanionOp::Note: return size == 2;
        case CompanionOp::SetPreset: case CompanionOp::Error: return size == 1;
        case CompanionOp::TextChunk: return size >= 5 && size <= kCompanionMaxPayload;
        case CompanionOp::TextCommit: return size == 3;
    }
    return false;
}
bool instrumentValid(CompanionInstrument instrument) { return companionProfileFor(instrument) != nullptr; }
uint16_t read14(const uint8_t* p) { return static_cast<uint16_t>(p[0] | (uint16_t(p[1]) << 7u)); }
void write14(uint8_t* p, uint16_t value) { p[0] = value & 127u; p[1] = (value >> 7u) & 127u; }
CompanionPacket packetFor(CompanionOp op, uint32_t session, uint16_t sequence) {
    CompanionPacket packet;
    packet.op = op; packet.session = session; packet.sequence = sequence;
    return packet;
}
bool speechPayloadValid(const CompanionPacket& packet) {
    if (packet.op == CompanionOp::TextChunk) {
        if (packet.payload[0] > 1 || packet.payload[3] < 1 || packet.payload[3] > kCompanionTextChunk ||
            packet.size != uint8_t(4u + packet.payload[3])) return false;
        const uint16_t offset = read14(packet.payload.data()+1);
        if (offset > kCompanionTextMax || offset + packet.payload[3] > kCompanionTextMax) return false;
        for (unsigned i=0;i<packet.payload[3];++i)
            if (packet.payload[4+i] < 32 || packet.payload[4+i] > 126) return false;
    } else if (packet.op == CompanionOp::TextCommit) {
        const uint16_t total=read14(packet.payload.data()+1);
        if (packet.payload[0] > 1 || !total || total > kCompanionTextMax) return false;
    }
    return true;
}
}

const CompanionProfile* companionProfileFor(const char* id) {
    if (!id) return nullptr;
    for (const auto& profile : kProfiles) if (std::strcmp(id, profile.id) == 0) return &profile;
    return nullptr;
}
const CompanionProfile* companionProfileFor(CompanionInstrument instrument) {
    for (const auto& profile : kProfiles) if (profile.instrument == instrument) return &profile;
    return nullptr;
}
bool validateCompanionProfile(const CompanionProfile& profile) {
    if (!instrumentValid(profile.instrument) || !textValid(profile.id, 31) ||
        !textValid(profile.version, 15) || !textValid(profile.sourceRevision, 40) ||
        profile.major != kCompanionMajor || profile.minor > 127 || !profile.parameterMask ||
        (profile.capabilities & ~uint16_t(255)) || profile.noteMinimum > profile.noteMaximum ||
        profile.noteMaximum > 127 || !profile.presetNames || !profile.presetCount || profile.presetCount > kCompanionPresets)
        return false;
    for (unsigned i = 0; i < profile.presetCount; ++i)
        if (!textValid(profile.presetNames[i], 31)) return false;
    for (std::size_t i = 0; i < profile.parameters.size(); ++i) {
        if (!(profile.parameterMask & (1u << i))) continue;
        const auto& p = profile.parameters[i];
        if (!textValid(p.id, 31) || !textValid(p.label, 15) || !textValid(p.unit, 11, true) ||
            p.minimum > p.maximum || p.initial < p.minimum || p.initial > p.maximum || p.cc > 119 ||
            static_cast<unsigned>(p.kind) > static_cast<unsigned>(ParameterKind::ReadOnly) ||
            (p.kind == ParameterKind::ReadOnly && p.writable)) return false;
        if (p.kind == ParameterKind::Enumeration) {
            if (!p.choices || !p.choiceCount || p.choiceCount > 32 || p.minimum != 0 ||
                p.maximum != p.choiceCount - 1) return false;
            for (unsigned k = 0; k < p.choiceCount; ++k) if (!textValid(p.choices[k], 31)) return false;
        } else if (p.choiceCount || p.choices) return false;
        if (p.kind == ParameterKind::Switch && (p.minimum != 0 || p.maximum != 1)) return false;
        for (std::size_t k = 0; k < i; ++k) if (profile.parameterMask & (1u << k)) {
            if (!std::strcmp(p.id, profile.parameters[k].id) || p.cc == profile.parameters[k].cc) return false;
        }
    }
    return true;
}
int companionParameterValue(const CompanionParameter& p, int normalized) {
    normalized = std::max(0, std::min(127, normalized));
    if (p.minimum >= p.maximum) return p.minimum;
    return p.minimum + ((int32_t(p.maximum) - p.minimum) * normalized + 63) / 127;
}
uint8_t companionParameterNormalized(const CompanionParameter& p, int semantic) {
    if (p.minimum >= p.maximum) return 0;
    semantic = std::max(int(p.minimum), std::min(int(p.maximum), semantic));
    const int32_t range = int32_t(p.maximum) - p.minimum;
    return static_cast<uint8_t>(((semantic - p.minimum) * 127 + range / 2) / range);
}
void formatCompanionParameter(const CompanionParameter& p, int normalized, char* out, std::size_t size) {
    if (!out || !size) return;
    if (normalized < 0) { std::snprintf(out, size, "?"); return; }
    const int value = companionParameterValue(p, normalized);
    if (p.kind == ParameterKind::Enumeration && p.choices && value >= 0 && value < p.choiceCount)
        std::snprintf(out, size, "%s", p.choices[value]);
    else if (p.kind == ParameterKind::Switch) std::snprintf(out, size, "%s", value ? "On" : "Off");
    else std::snprintf(out, size, "%d%s%s", value, p.unit && p.unit[0] ? " " : "", p.unit ? p.unit : "");
}

MidiMessage encodeCompanion(const CompanionPacket& packet, bool typedCandidate) {
    return encodeCompanion(packet, typedCandidate ? CompanionFrameScope::SpeechCandidate : CompanionFrameScope::Legacy);
}
MidiMessage encodeCompanion(const CompanionPacket& packet, CompanionFrameScope scope) {
    MidiMessage message;
    if (!packet.session || packet.session > kCompanionSessionMask || packet.sequence > kCompanionSequenceMask ||
        packet.major > 127 || packet.minor > 127 || packet.size > kCompanionMaxPayload ||
        !operationValid(packet.op, packet.size, scope) || !speechPayloadValid(packet)) return message;
    if (scope == CompanionFrameScope::EcophonCandidate && packet.op != CompanionOp::Discover &&
        packet.op != CompanionOp::Identity && packet.op != CompanionOp::Error &&
        !cyd_eco_wire_valid(static_cast<uint8_t>(packet.op), packet.payload.data(), packet.size)) return message;
    for (std::size_t i = 0; i < packet.size; ++i) if (packet.payload[i] > 127) return message;
    auto& d = message.data;
    d[0] = 0xf0; d[1] = 0x7d; d[2] = 'C'; d[3] = 'Y';
    d[4] = packet.major; d[5] = packet.minor; d[6] = static_cast<uint8_t>(packet.op);
    for (unsigned i = 0; i < 4; ++i) d[7+i] = (packet.session >> (i*7u)) & 127u;
    write14(d.data()+11, packet.sequence); d[13] = packet.size;
    std::copy_n(packet.payload.begin(), packet.size, d.begin()+14);
    d[14+packet.size] = 0xf7;
    message.size = static_cast<uint16_t>(15+packet.size);
    return message;
}
bool decodeCompanion(const uint8_t* data, std::size_t size, CompanionPacket& output, bool typedCandidate) {
    return decodeCompanion(data, size, output, typedCandidate ? CompanionFrameScope::SpeechCandidate : CompanionFrameScope::Legacy);
}
bool decodeCompanion(const uint8_t* data, std::size_t size, CompanionPacket& output, CompanionFrameScope scope) {
    if (!data || size < 15 || size > 15+kCompanionMaxPayload || data[0] != 0xf0 ||
        data[1] != 0x7d || data[2] != 'C' || data[3] != 'Y' || data[size-1] != 0xf7 ||
        size != std::size_t(15+data[13])) return false;
    for (std::size_t i = 1; i+1 < size; ++i) if (data[i] > 127) return false;
    CompanionPacket packet;
    packet.major = data[4]; packet.minor = data[5]; packet.op = static_cast<CompanionOp>(data[6]);
    packet.size = data[13];
    if (!operationValid(packet.op, packet.size, scope)) return false;
    for (unsigned i = 0; i < 4; ++i) packet.session |= uint32_t(data[7+i]) << (i*7u);
    if (!packet.session) return false;
    packet.sequence = read14(data+11);
    std::copy_n(data+14, packet.size, packet.payload.begin());
    if (!speechPayloadValid(packet)) return false;
    if (scope == CompanionFrameScope::EcophonCandidate && packet.op != CompanionOp::Discover &&
        packet.op != CompanionOp::Identity && packet.op != CompanionOp::Error &&
        !cyd_eco_wire_valid(static_cast<uint8_t>(packet.op), packet.payload.data(), packet.size)) return false;
    output = packet;
    return true;
}
MidiMessage companionDiscover(CompanionInstrument instrument, uint32_t session, uint16_t sequence) {
    if (!instrumentValid(instrument)) return {};
    auto packet = packetFor(CompanionOp::Discover, session, sequence);
    packet.payload[0] = static_cast<uint8_t>(instrument); packet.size = 1;
    return encodeCompanion(packet);
}
MidiMessage companionIdentity(const CompanionIdentity& identity, uint32_t session, uint16_t sequence) {
    if (!instrumentValid(identity.instrument) || identity.profileMajor > 127 || identity.profileMinor > 127 ||
        identity.capabilities > kCompanionSequenceMask || identity.source == CompanionSource::Unknown ||
        static_cast<unsigned>(identity.source) > static_cast<unsigned>(CompanionSource::PhysicalDevice)) return {};
    auto packet = packetFor(CompanionOp::Identity, session, sequence); packet.size = 6;
    packet.payload[0] = static_cast<uint8_t>(identity.instrument); packet.payload[1] = identity.profileMajor;
    packet.payload[2] = identity.profileMinor; write14(packet.payload.data()+3, identity.capabilities);
    packet.payload[5] = static_cast<uint8_t>(identity.source);
    return encodeCompanion(packet);
}
bool parseCompanionIdentity(const CompanionPacket& packet, CompanionIdentity& output) {
    if (packet.op != CompanionOp::Identity || packet.size != 6) return false;
    CompanionIdentity identity;
    identity.instrument = static_cast<CompanionInstrument>(packet.payload[0]);
    identity.profileMajor = packet.payload[1]; identity.profileMinor = packet.payload[2];
    identity.capabilities = read14(packet.payload.data()+3);
    identity.source = static_cast<CompanionSource>(packet.payload[5]);
    if (!instrumentValid(identity.instrument) || identity.source == CompanionSource::Unknown ||
        static_cast<unsigned>(identity.source) > static_cast<unsigned>(CompanionSource::PhysicalDevice)) return false;
    output = identity;
    return true;
}
MidiMessage companionState(const CompanionSnapshot& state, uint32_t session, uint16_t sequence) {
    if (state.meterCount > kCompanionMeters || state.preset > 127 || state.note > 127 ||
        state.revision > kCompanionSequenceMask) return {};
    auto packet = packetFor(CompanionOp::State, session, sequence); packet.size = 23;
    write14(packet.payload.data(), state.validMask);
    std::copy(state.values.begin(), state.values.end(), packet.payload.begin()+2);
    packet.payload[10] = state.preset; packet.payload[11] = state.note;
    packet.payload[12] = (state.gate ? 1 : 0) | (state.playing ? 2 : 0);
    packet.payload[13] = state.meterCount;
    std::copy(state.meters.begin(), state.meters.end(), packet.payload.begin()+14);
    packet.payload[20] = state.outputPeak;
    write14(packet.payload.data()+21, state.revision);
    return encodeCompanion(packet);
}
bool parseCompanionState(const CompanionPacket& packet, CompanionSnapshot& output) {
    if (packet.op != CompanionOp::State || packet.size != 23 || packet.payload[1] > 1 ||
        packet.payload[12] > 3 || packet.payload[13] > kCompanionMeters) return false;
    CompanionSnapshot state;
    state.validMask = static_cast<uint8_t>(read14(packet.payload.data()));
    std::copy_n(packet.payload.begin()+2, state.values.size(), state.values.begin());
    state.preset = packet.payload[10]; state.note = packet.payload[11];
    state.gate = (packet.payload[12] & 1) != 0; state.playing = (packet.payload[12] & 2) != 0;
    state.meterCount = packet.payload[13];
    std::copy_n(packet.payload.begin()+14, state.meters.size(), state.meters.begin());
    state.outputPeak = packet.payload[20];
    state.revision = read14(packet.payload.data()+21);
    output = state;
    return true;
}
bool companionSequenceAfter(uint16_t newer, uint16_t older) {
    if (newer > kCompanionSequenceMask || older > kCompanionSequenceMask) return false;
    const uint16_t delta = (newer-older) & kCompanionSequenceMask;
    return delta != 0 && delta < 0x2000;
}
void CompanionSession::reset() { *this = CompanionSession{}; }
void CompanionSession::begin(CompanionInstrument instrument, uint32_t session, uint32_t now) {
    reset();
    if (!instrumentValid(instrument) || !session || session > kCompanionSessionMask) return;
    instrument_ = instrument; session_ = session; requestAt_ = now;
}
MidiMessage CompanionSession::discover(uint32_t now) {
    if (!session_ || pending_ || ready_) return {};
    pending_ = true; requestSent_ = false; timedOut_ = false; requestAt_ = now;
    pendingOp_ = CompanionOp::Discover; requestSequence_ = sequence_;
    return companionDiscover(instrument_, session_, sequence_);
}
MidiMessage CompanionSession::command(CompanionOp op, const uint8_t* data, uint8_t size) {
    if (!ready_ || size > kCompanionMaxPayload) return {};
    sequence_ = (sequence_+1) & kCompanionSequenceMask;
    if (!sequence_) sequence_ = 1;
    auto packet = packetFor(op, session_, sequence_); packet.size = size;
    if (size) std::copy_n(data, size, packet.payload.begin());
    return encodeCompanion(packet);
}
MidiMessage CompanionSession::requestState(uint32_t now) {
    if (!ready_ || pending_) return {};
    auto message = command(CompanionOp::GetState, nullptr, 0);
    if (message.size) {
        pending_ = true; requestSent_ = false; pendingOp_ = CompanionOp::GetState; requestSequence_ = sequence_;
        requestAt_ = now; timedOut_ = false;
    }
    return message;
}
MidiMessage CompanionSession::setParameter(uint8_t parameter, uint8_t value) {
    const auto* profile = companionProfileFor(instrument_);
    if (!profile || !(identity_.capabilities & CompanionParameters) || parameter >= kCompanionParameters ||
        !(profile->parameterMask & (1u << parameter)) || !profile->parameters[parameter].writable || value > 127) return {};
    const uint8_t data[] = {parameter, value};
    return command(CompanionOp::SetParameter, data, 2);
}
MidiMessage CompanionSession::setPreset(uint8_t preset) {
    const auto* profile = companionProfileFor(instrument_);
    if (!profile || !(identity_.capabilities & CompanionPresets) || preset >= profile->presetCount) return {};
    return command(CompanionOp::SetPreset, &preset, 1);
}
MidiMessage CompanionSession::note(uint8_t noteNumber, uint8_t velocity) {
    const auto* profile = companionProfileFor(instrument_);
    if (!profile || !(identity_.capabilities & CompanionNotes) || velocity > 127 ||
        noteNumber < profile->noteMinimum || noteNumber > profile->noteMaximum) return {};
    const uint8_t data[] = {noteNumber, velocity};
    return command(CompanionOp::Note, data, 2);
}
MidiMessage CompanionSession::textChunk(uint8_t mode,uint16_t offset,const char* text,uint8_t count) {
    const auto* profile=companionProfileFor(instrument_);
    if (!profile || !(identity_.capabilities & CompanionText) || mode>1 || !text || !count ||
        count>kCompanionTextChunk || offset>kCompanionTextMax || offset+count>kCompanionTextMax) return {};
    uint8_t data[kCompanionMaxPayload]{};data[0]=mode;write14(data+1,offset);data[3]=count;
    for(unsigned i=0;i<count;++i) {
        const unsigned char ch=static_cast<unsigned char>(text[i]);
        if(ch<32||ch>126)return {};
        data[4+i]=ch;
    }
    return command(CompanionOp::TextChunk,data,static_cast<uint8_t>(4u+count));
}
MidiMessage CompanionSession::textCommit(uint8_t mode,uint16_t total) {
    const auto* profile=companionProfileFor(instrument_);
    if (!profile || !(identity_.capabilities & CompanionText) || mode>1 || !total || total>kCompanionTextMax) return {};
    uint8_t data[3]={mode,static_cast<uint8_t>(total&127u),static_cast<uint8_t>((total>>7)&127u)};
    return command(CompanionOp::TextCommit,data,3);
}
MidiMessage CompanionSession::panic() { return command(CompanionOp::Panic, nullptr, 0); }
bool CompanionSession::receive(const uint8_t* data, std::size_t size, uint32_t now) {
    CompanionPacket packet;
    if (!decodeCompanion(data, size, packet) || !session_ || packet.session != session_ ||
        packet.major != kCompanionMajor || packet.minor > kCompanionMinor) { ++rejected_; return false; }
    if (packet.op == CompanionOp::Identity) {
        CompanionIdentity identity;
        const auto* profile = companionProfileFor(instrument_);
        if (!pending_ || pendingOp_ != CompanionOp::Discover || packet.sequence != requestSequence_ ||
            !parseCompanionIdentity(packet, identity) || identity.instrument != instrument_ || !profile ||
            identity.profileMajor != profile->major || identity.profileMinor > profile->minor ||
            (identity.capabilities & ~profile->capabilities)) { ++rejected_; return false; }
        identity_ = identity; ready_ = true; pending_ = false; timedOut_ = false;
        lastReply_ = packet.sequence; hasReply_ = true;
        return true;
    }
    if (!ready_ || packet.sequence != sequence_ ||
        (hasReply_ && !companionSequenceAfter(packet.sequence, lastReply_))) { ++rejected_; return false; }
    if (packet.op == CompanionOp::State) {
        CompanionSnapshot state;
        const auto* profile = companionProfileFor(instrument_);
        if (!parseCompanionState(packet, state) || !profile || (state.validMask & ~profile->parameterMask) ||
            state.preset >= profile->presetCount || state.note < profile->noteMinimum || state.note > profile->noteMaximum ||
            (!(identity_.capabilities & CompanionTelemetry) && state.meterCount) ||
            (!(identity_.capabilities & CompanionTransport) && state.playing)) { ++rejected_; return false; }
        snapshot_ = state; receivedAt_ = now; hasSnapshot_ = true;
        lastReply_ = packet.sequence; hasReply_ = true; pending_ = false; timedOut_ = false;
        return true;
    }
    if (packet.op == CompanionOp::Error && packet.payload[0] >= 1 && packet.payload[0] <= 7) {
        lastReply_ = packet.sequence; hasReply_ = true; pending_ = false; requestSent_ = false;
        if (packet.payload[0] == static_cast<uint8_t>(CompanionError::Version) ||
            packet.payload[0] == static_cast<uint8_t>(CompanionError::Session)) {
            // An endpoint that retired the lease no longer supports mutations
            // in this session. Explicit rediscovery owns recovery; nothing is
            // replayed, and cached telemetry cannot keep the UI operational.
            ready_ = false; hasSnapshot_ = false; timedOut_ = false;
            identity_ = CompanionIdentity{}; snapshot_ = CompanionSnapshot{};
        }
        ++rejected_; return false;
    }
    ++rejected_; return false;
}
void CompanionSession::sent(const MidiMessage& message, uint32_t now) {
    CompanionPacket packet;
    if (pending_ && !requestSent_ && decodeCompanion(message.data.data(), message.size, packet) &&
        packet.session == session_ && packet.sequence == requestSequence_ && packet.op == pendingOp_) {
        requestSent_ = true; requestAt_ = now;
    }
}
void CompanionSession::cancelPending() { pending_ = false; requestSent_ = false; }
void CompanionSession::tick(uint32_t now) {
    if (pending_ && requestSent_ && uint32_t(now-requestAt_) >= kCompanionTimeoutMs) {
        pending_ = false; timedOut_ = true;
        if (pendingOp_ == CompanionOp::Discover) ready_ = false;
    }
}
bool CompanionSession::stateFresh(uint32_t now, uint32_t maximumAge) const {
    return ready_ && hasSnapshot_ && uint32_t(now-receivedAt_) <= maximumAge;
}
void CompanionReleaseTracker::reset() { *this = CompanionReleaseTracker{}; }
void CompanionReleaseTracker::sent(const MidiMessage& message) {
    CompanionPacket packet;
    if (!decodeCompanion(message.data.data(), message.size, packet) ||
        packet.major != kCompanionMajor || packet.minor != kCompanionMinor) return;
    if (packet.op == CompanionOp::Discover && !session_) {
        session_ = packet.session; sequence_ = packet.sequence;
    }
    if (packet.session != session_) return;
    // An equal-sequence mutation is rejected by the endpoint, just like an
    // older mutation. In particular, a replayed Panic must not erase our
    // responsibility for the Note that actually consumed that sequence.
    if (!companionSequenceAfter(packet.sequence, sequence_)) return;
    sequence_ = packet.sequence;
    // Speech staging and commit need the same epoch-owned emergency release
    // as a Note: Panic retires partial text and sounding speech.
    if ((packet.op == CompanionOp::Note && packet.payload[1]) ||
        packet.op == CompanionOp::TextChunk || packet.op == CompanionOp::TextCommit) notesTouched_ = true;
    else if (packet.op == CompanionOp::Panic) notesTouched_ = false;
}
MidiMessage CompanionReleaseTracker::panicMessage() const {
    if (!session_ || !notesTouched_) return {};
    uint16_t sequence = (sequence_ + 1) & kCompanionSequenceMask;
    if (!sequence) sequence = 1;
    return encodeCompanion(packetFor(CompanionOp::Panic, session_, sequence));
}
} // namespace fm1
