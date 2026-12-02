// Recorded applied payloads from CYDAUX096's actual virtual USB route.
// Replaying them verifies presentation/invalidation, not new target execution.
#include "fm1/population_link.hpp"
#include "fm1/ui.hpp"
#include <algorithm>
#include <array>
#include <cassert>
#include <cstring>
using namespace fm1;
using namespace fm1::population;
struct Frame:Canvas {
    std::array<uint16_t,320*240> pixels{};
    int top=0,bottom=240;
    void fillRect(int x,int y,int w,int h,uint16_t c) override {
        assert(x>=0&&y>=0&&x+w<=320&&y+h<=240);
        for(int row=std::max(top,y);row<std::min(bottom,y+h);++row)
            std::fill_n(pixels.begin()+row*320+x,w,c);
    }
};
static MidiMessage reply(MidiMessage request,unsigned op,const uint8_t* data,std::size_t n) {
    CompanionPacket p;assert(decodeCompanion(request.data.data(),request.size,p,true));
    p.op=static_cast<CompanionOp>(op);p.size=uint8_t(n);
    std::copy_n(data,n,p.payload.begin());return encodeCompanion(p,true);
}
int main() {
    // Exact applied payloads from advance-05 speech in sprint 096, both profiles.
    const uint8_t chimera[]={0,0,1,0,1,100,0,0,0,52,1,0,0,84,1,84,0,0,8,0,0,0,0,1,0,0,0,0,2};
    const uint8_t herald[]={0,107,1,0,1,72,1,0,0,42,1,22,1,84,1,48,0,0,6,0,0,0,0,1,0,0,0,0,2};
    for(bool h:{false,true}) {
        CandidateLink link; Ui ui(CandidateLink::action,&link);
        assert(link.begin(h?CandidateProfile::Herald:CandidateProfile::Chimeravox,CompanionSource::EmulatedFirmware,1,123,10));
        auto q=link.take(10,false);const uint8_t id[]={uint8_t(h?7:6),1,0,uint8_t(h?0:2),uint8_t(h?6:3),2};
        auto rx=reply(q,2,id,sizeof id);assert(link.receive(1,rx.data.data(),rx.size,11)==Reply::Identity);
        auto tap=[&](int x,int y){ui.touch(TouchPhase::Down,x,y,link.model());ui.touch(TouchPhase::Up,x,y,link.model());};
        tap(h?280:130,220);tap(h?155:55,h?145:178);q=link.take(12,false);assert(q.size);
        assert(std::strstr(link.model().candidateReceiptDetail,"UNKNOWN"));
        rx=reply(q,17,h?herald:chimera,sizeof chimera);
        assert(link.receive(1,rx.data.data(),rx.size,13)==Reply::Observed);
        assert(std::strcmp(link.model().candidateReceiptDetail,h?"OWNER 48 CMD 6 PANIC 1":"OWNER 84 CMD 8 PANIC 1")==0);
        Frame full,strips;ui.render(full,link.model());
        for(int y=0;y<240;y+=40){strips.top=y;strips.bottom=y+40;ui.render(strips,link.model());}
        assert(full.pixels==strips.pixels);
        // Current read invalidates the prior value before the reply arrives.
        tap(h?155:55,h?145:178);q=link.take(14,false);assert(q.size);
        assert(std::strstr(link.model().candidateReceiptDetail,"UNKNOWN"));
        Frame unknown;ui.render(unknown,link.model());assert(full.pixels!=unknown.pixels);
        // Old sequence/generation cannot restore stale receipt.
        assert(link.receive(1,rx.data.data(),rx.size,15)==Reply::Invalid);
        assert(link.receive(0,rx.data.data(),rx.size,15)==Reply::Invalid);
        uint8_t muted[29];std::copy_n(h?herald:chimera,29,muted);muted[16]=1;
        for(int i=18;i<28;++i)muted[i]=(i==22||i==27)?15:127;
        rx=reply(q,17,muted,sizeof muted);assert(link.receive(1,rx.data.data(),rx.size,16)==Reply::Observed);
        assert(std::strstr(h?link.model().heraldApplied:link.model().candidateAudio,"MUTED"));
        assert(std::strstr(link.model().candidateReceiptDetail,"CMD 4294967295 PANIC 4294967295"));
        link.transportLost(1,17);assert(std::strstr(link.model().candidateReceiptDetail,"UNKNOWN"));
    }
}
