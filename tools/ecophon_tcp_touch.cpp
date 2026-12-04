// SPDX-License-Identifier: MIT
// Companion-owned touch binding for the original pinned pair C ABI.
// No replacement target codec, transport, or production registry.
#include "fm1/ecophon_intervention.hpp"
using namespace fm1;
static EcoInterventionCapture capture;
static uint32_t generation=0;
extern "C" {
int pair_open(uint32_t,uint32_t,uint32_t);
void pair_close();
unsigned pair_flags();
int pair_begin(unsigned,unsigned,unsigned,unsigned,uint32_t);
int pair_touch_open(uint32_t g,uint32_t session,uint32_t now) {
    capture.cancel(); generation=0;
    if(!pair_open(g,session,now))return 0;
    generation=g; return 1;
}
void pair_touch_close() { capture.cancel(); generation=0; pair_close(); }
int pair_touch(unsigned phase,int x,int y,uint32_t g,uint32_t now) {
    if(!g || g!=generation)return 0;
    if(phase>3){capture.cancel();return 0;}
    auto gesture=capture.touch(static_cast<EcoInterventionCapture::Phase>(phase),x,y,g,(pair_flags()&7u)==7u);
    if(gesture==EcoIntervention::None)return 0;
    const auto& values=gesture==EcoIntervention::Dry?ecoDryValues:ecoRainValues;
    return pair_begin(values[0],values[1],values[2],1,now); // intentional TAKEOVER
}
}
