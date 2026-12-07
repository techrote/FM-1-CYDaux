#include "fm1/population_radio.hpp"
#include "fm1/ui.hpp"
#include <cassert>
#include <cstring>
#include <iostream>
#include <iomanip>
#include <string>
using namespace fm1;
using namespace fm1::population;
int main(int argc,char**argv) {
    assert(argc==2); const bool herald=std::string(argv[1])=="semantic_herald";
    CandidateRadio radio; uint32_t now=0,g=1;
    assert(bool(std::cin>>now));
    auto profile=herald?CandidateProfile::Herald:CandidateProfile::Chimeravox;
    auto pump=[&](){MidiMessage tx{}; assert(radio.pump(now,[&](const MidiMessage& m){tx=m;return true;})); return tx;};
    auto exchange=[&](Reply expected){
        const auto tx=pump(); assert(tx.size);
        std::cout<<"MIDI "; for(unsigned i=0;i<tx.size;++i)std::cout<<std::hex<<std::setw(2)<<std::setfill('0')<<unsigned(tx.data[i]);
        std::cout<<std::dec<<std::endl;
        std::string hex; assert(bool(std::cin>>now>>hex));
        MidiMessage rx{};assert(hex.size()%2==0&&hex.size()/2<=rx.data.size());
        for(unsigned i=0;i<hex.size();i+=2)rx.data[rx.size++]=uint8_t(std::stoul(hex.substr(i,2),nullptr,16));
        assert(radio.receive(g,rx.data.data(),rx.size,now)==expected);
        assert(radio.receive(g-1,rx.data.data(),rx.size,now)==Reply::Invalid);
    };
    auto advance=[&](unsigned ms){std::cout<<"ADVANCE "<<ms<<std::endl;unsigned n,nz,tail;assert(bool(std::cin>>now>>n>>nz>>tail));assert(n>0&&nz<=n&&tail<=nz);return std::array<unsigned,2>{nz,tail};};
    Ui ui([](void* p,UiAction a){static_cast<CandidateRadio*>(p)->dispatch(a);},&radio);
    auto tap=[&](int x,int y){ui.touch(TouchPhase::Down,x,y,radio.model());ui.touch(TouchPhase::Up,x,y,radio.model());};
    auto start=[&](uint32_t id){assert(radio.start(profile,CompanionSource::EmulatedFirmware,g,id,now));assert(!pump().size);assert(radio.ready(g,false,now));exchange(Reply::Identity);assert(radio.model().companionReady);};
    auto speak=[&](bool fresh){
        if(herald){
            tap(40,220);if(fresh)tap(280,48); // fresh source
            if(!fresh){tap(280,110);tap(280,141);tap(200,220);for(int i=0;i<3;++i)tap(280,48);for(int i=0;i<24;++i)tap(280,79);for(int i=0;i<75;++i)tap(280,110);}
            tap(80,180);exchange(Reply::Admitted);tap(280,220);
        }else{
            tap(25,220);if(!fresh)tap(289,42);tap(150,125);exchange(Reply::Admitted);
            tap(75,220);if(!fresh)tap(25,180);else tap(233,180);
            const char* rows[]={"QWERTYUIOP","ASDFGHJKL","ZXCVBNM012"};
            for(char c:std::string(fresh?"IY2 UW1 OW2 AA1 IY2 UW1":"AA1 IY2 UW1 OW2 AA1 IY2 UW1")){
                if(c==' '){tap(100,180);continue;}
                bool found=false;for(int row=0;row<3;++row)if(auto p=std::strchr(rows[row],c)){tap((row==1?20:5)+int(p-rows[row])*31+14,99+row*25);found=true;break;}assert(found);
            }
            tap(289,180);exchange(Reply::Admitted);exchange(Reply::Admitted);tap(130,220);
        }
        assert(advance(160)[0]>256);
        tap(herald?155:55,herald?145:178);exchange(Reply::Observed);
        const auto& m=radio.model();assert(std::strstr(herald?m.heraldApplied:m.candidateAudio,"AUDIO SESSION"));
        assert(std::strstr(herald?m.heraldApplied:m.candidateAudio,"P84"));
        tap(herald?260:155,herald?145:178);exchange(Reply::Observed);
        assert(std::strstr(herald?m.heraldHistory:m.candidateHistory,"START SESSION"));
        tap(herald?240:260,180);exchange(Reply::Admitted);assert(advance(150)[1]==0);
    };
    start(123);speak(false);
    // Explicitly close the actual TCP connection before expiring target lease.
    radio.closing(++g,now);std::cout<<"DROP 0"<<std::endl;assert(bool(std::cin>>now));assert(radio.lost(g,now));assert(!radio.canStart(now));assert(!pump().size);
    assert(advance(1600)[0]==0);assert(radio.canStart(now));
    std::cout<<"CONNECT 0"<<std::endl;assert(bool(std::cin>>now));++g;start(124);assert(!pump().size);assert(advance(100)[0]==0);speak(true);
    std::cout<<"PASS "<<argv[1]<<std::endl;
}
