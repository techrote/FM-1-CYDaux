#pragma once
#include <cstdint>

namespace fm1 {
// Fixed-size, allocation-free statistics for a short diagnostic window.
// Durations use unsigned subtraction at the micros() call site.
struct TimingSeries {
    uint32_t count=0, maximum=0;
    uint64_t total=0;
    void add(uint32_t duration) {
        ++count;
        total+=duration;
        if(duration>maximum) maximum=duration;
    }
    uint32_t mean() const { return count ? static_cast<uint32_t>(total/count) : 0; }
    void reset() { *this={}; }
};

struct PollTiming {
    TimingSeries gaps;
    uint32_t previous=0;
    bool seen=false;
    void observe(uint32_t now) {
        if(seen) gaps.add(now-previous);
        previous=now;
        seen=true;
    }
    // Preserve the last observation so the gap crossing a report boundary
    // is counted in the following window. Suspend explicitly for calibration.
    void resetWindow() { gaps.reset(); }
    void suspend() { seen=false; }
};
}
