#pragma once
#include <array>
#include <cstdint>

namespace fm1 {
// Common local/remote Ecophon intervention geometry and exact native values.
enum class EcoIntervention : uint8_t { None, Dry, Rain };
struct EcoInterventionRect {
    int x,y,w,h;
    constexpr bool contains(int px,int py) const {
        return px>=x && py>=y && px<x+w && py<y+h;
    }
};
inline constexpr EcoInterventionRect ecoDryRect{70,209,57,24}, ecoRainRect{192,209,57,24};
inline constexpr std::array<unsigned,3> ecoDryValues{0,0,255}, ecoRainValues{255,220,0};
constexpr EcoIntervention ecoInterventionAt(int x,int y) {
    return ecoDryRect.contains(x,y)?EcoIntervention::Dry:
           ecoRainRect.contains(x,y)?EcoIntervention::Rain:EcoIntervention::None;
}
// Foreground single-touch capture. Eligibility is checked on every event;
// the transport owner supplies a fresh generation and cancels on close/open.
// No queued gesture, no automatic replay, no optimistic application state.
class EcoInterventionCapture {
public:
    enum class Phase : uint8_t { Down, Move, Up, Cancel };
    void cancel() { held_=EcoIntervention::None; generation_=0; }
    EcoIntervention touch(Phase phase,int x,int y,uint32_t generation,bool idle) {
        if(!idle || !generation || phase==Phase::Cancel) { cancel(); return EcoIntervention::None; }
        if(phase==Phase::Down) {
            held_=ecoInterventionAt(x,y); generation_=generation;
            return EcoIntervention::None;
        }
        if(generation!=generation_ || ecoInterventionAt(x,y)!=held_) {
            cancel(); return EcoIntervention::None;
        }
        if(phase==Phase::Up) { const auto result=held_; cancel(); return result; }
        return EcoIntervention::None;
    }
private:
    uint32_t generation_=0;
    EcoIntervention held_=EcoIntervention::None;
};
} // namespace fm1
