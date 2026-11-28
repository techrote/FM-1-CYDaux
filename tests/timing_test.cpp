#include "fm1/timing.hpp"
#include <cassert>
#include <cstdint>
#include <iostream>

int main() {
    fm1::TimingSeries timings;
    assert(timings.count==0 && timings.mean()==0 && timings.maximum==0);
    timings.add(0); timings.add(100); timings.add(300);
    assert(timings.count==3 && timings.total==400 && timings.mean()==133 && timings.maximum==300);
    timings.reset();
    for(unsigned i=0;i<10000;++i) timings.add(1000000);
    assert(timings.total==10000000000ULL && timings.mean()==1000000 && timings.maximum==1000000);
    timings.reset(); assert(timings.count==0 && timings.total==0 && timings.maximum==0);
    fm1::PollTiming poll;
    poll.observe(UINT32_MAX-9); assert(poll.gaps.count==0);
    poll.observe(10); assert(poll.gaps.count==1 && poll.gaps.mean()==20);
    poll.observe(40); assert(poll.gaps.mean()==25 && poll.gaps.maximum==30);
    poll.resetWindow(); assert(poll.gaps.count==0);
    poll.observe(80); assert(poll.gaps.count==1 && poll.gaps.mean()==40);
    poll.suspend(); poll.observe(1000000); assert(poll.gaps.count==1);
    poll.observe(1000012); assert(poll.gaps.count==2 && poll.gaps.mean()==26 && poll.gaps.maximum==40);
    std::cout<<"PASS timing windows, wrap, calibration gap exclusion, 64-bit sums\n";
}
