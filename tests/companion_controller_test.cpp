#include "fm1/controller.hpp"
#include "virtual_instrument.hpp"
#include <algorithm>
#include <array>
#include <cassert>
#include <cstdio>
#include <cstring>

namespace {
struct Rig {
    fm1::Controller controller;
    fm1::VirtualInstrument engine;
    unsigned emitted=0;
    void drain() {
        fm1::MidiMessage message;
        unsigned guard=0;
        for (;;) {
            bool progress=false;
            while (controller.popMidi(message)) {
                assert(++guard<256);
                engine.receive(message);
                controller.didSend(message);
                ++emitted; progress=true;
            }
            while (engine.popReply(message)) {
                controller.receive(message.data.data(),message.size);
                progress=true;
            }
            if (!progress) break;
        }
    }
    void connect(const char* profile) {
        controller.setNativeAvailable(true);
        controller.selectProfile(static_cast<std::size_t>(fm1::profileIndex(profile)));
        controller.dispatch({fm1::ActionType::SelectTransport,3});
        fm1::UiAction action{fm1::ActionType::Disconnect};
        while (controller.takePlatformAction(action)) {}
        assert(engine.select(profile));
        controller.setConnection(fm1::ConnectionState::Connected);
        drain();
        assert(controller.model().companionReady);
        assert(controller.model().controls[0].origin==fm1::ValueOrigin::Native);
    }
};
void negotiatedAndUnavailable() {
    fm1::Controller device;
    device.selectProfile(static_cast<std::size_t>(fm1::profileIndex("zaaggenz-native")));
    device.dispatch({fm1::ActionType::SelectTransport,3});
    assert(device.model().transport==fm1::TransportKind::Demo); // No host engine on CYD.
    device.dispatch({fm1::ActionType::SelectTransport,2});
    device.setConnection(fm1::ConnectionState::Connected);
    assert(!device.model().controls[0].enabled && !device.model().notesSupported);
    device.dispatch({fm1::ActionType::NoteOn});
    device.dispatch({fm1::ActionType::SetXY,127,127});
    fm1::MidiMessage discover;
    assert(device.popMidi(discover)); device.didSend(discover);
    fm1::MidiMessage other;
    assert(!device.popMidi(other)); // Only discovery, never speculative physical CCs.
    device.tick(1001);
    assert(!device.model().companionReady && !device.model().controls[0].enabled);
}
void rapidInputAndBarriers() {
    Rig rig; rig.connect("zaaggenz-native");
    const auto before=rig.emitted;
    for (int i=0;i<100000;++i)
        rig.controller.dispatch({fm1::ActionType::SetXY,static_cast<int16_t>(i%128),static_cast<int16_t>((i+33)%128)});
    rig.drain();
    assert(rig.emitted-before==2); // Latest coordinates, bounded wire and sequence consumption.
    assert(rig.engine.rejected()==0);
    assert(rig.engine.snapshot().values[0]==99999%128);
    assert(rig.engine.snapshot().values[1]==(99999+33)%128);
    assert(rig.controller.model().controls[0].origin==fm1::ValueOrigin::Native);

    rig.controller.setControl(0,10);
    rig.controller.dispatch({fm1::ActionType::SelectPreset,2});
    rig.controller.setControl(0,127);
    rig.drain();
    assert(rig.engine.snapshot().preset==2);
    assert(rig.engine.snapshot().values[0]==127); // Edit remains after preset.
    assert(rig.engine.rejected()==0);
}
void releaseAndReconnect() {
    Rig rig; rig.connect("xenoresonator-native");
    rig.controller.dispatch({fm1::ActionType::NoteOn,60,100}); rig.drain();
    assert(rig.engine.snapshot().gate);
    for (int i=0;i<1000;++i) {
        rig.controller.dispatch({fm1::ActionType::SelectPreset,static_cast<int16_t>(i%4)});
        rig.controller.dispatch({fm1::ActionType::NoteOn,60,100});
    }
    rig.controller.dispatch({fm1::ActionType::Panic}); rig.drain();
    assert(!rig.engine.snapshot().gate && !rig.controller.model().noteHeld);
    rig.controller.dispatch({fm1::ActionType::ToggleSequence});
    rig.controller.tick(500); rig.drain();
    rig.engine.disconnect(); rig.controller.setConnection(fm1::ConnectionState::Offline);
    assert(!rig.controller.model().sequence.running && !rig.controller.model().companionReady);
    assert(!rig.controller.model().telemetryAvailable);
    rig.connect("xenoresonator-native");
    assert(!rig.engine.snapshot().gate && !rig.controller.model().sequence.running);
}
void speechSubmission() {
    using namespace fm1;
    Controller controller;
    const int index=profileIndex("voxform-native");assert(index>=0);
    controller.selectProfile(static_cast<std::size_t>(index));
    controller.dispatch({ActionType::SelectTransport,static_cast<int16_t>(TransportKind::Wifi)});
    UiAction platform{ActionType::Refresh};while(controller.takePlatformAction(platform)){}
    controller.setConnection(ConnectionState::Connected);
    MidiMessage message;assert(controller.popMidi(message));controller.didSend(message);
    CompanionPacket discover;assert(decodeCompanion(message.data.data(),message.size,discover));
    const auto* profile=companionProfileFor(CompanionInstrument::Voxform);assert(profile);
    auto identity=companionIdentity({CompanionInstrument::Voxform,1,0,profile->capabilities,CompanionSource::PhysicalDevice},
                                    discover.session,discover.sequence);
    controller.receive(identity.data.data(),identity.size);
    assert(controller.model().companionReady&&controller.model().speechSupported);
    assert(controller.popMidi(message));controller.didSend(message);
    CompanionPacket query;assert(decodeCompanion(message.data.data(),message.size,query)&&query.op==CompanionOp::GetState);
    CompanionSnapshot state;state.validMask=profile->parameterMask;state.note=60;state.preset=0;state.meterCount=2;
    auto stateMessage=companionState(state,discover.session,query.sequence);
    controller.receive(stateMessage.data.data(),stateMessage.size);
    assert(controller.model().telemetryAvailable);

    controller.dispatch({ActionType::SpeechClear});
    static constexpr char phrase[]=
        "THE QUICK BROWN MACHINE VOICE CROSSES THE SYNTHETIC VOWEL FIELD AND RETURNS WITH ARTICULATED SPEECH";
    for(const char ch:phrase)if(ch)controller.dispatch({ActionType::SpeechKey,static_cast<int16_t>(ch)});
    assert(controller.model().speechLength==std::strlen(phrase));
    controller.dispatch({ActionType::SpeechSubmit});
    std::size_t offset=0,chunks=0;uint16_t commitSequence=0;
    while(controller.popMidi(message)){
        CompanionPacket packet;assert(decodeCompanion(message.data.data(),message.size,packet));
        if(packet.op==CompanionOp::TextChunk){
            assert(packet.payload[0]==0);
            const uint16_t at=static_cast<uint16_t>(packet.payload[1]|(uint16_t(packet.payload[2])<<7u));
            assert(at==offset&&packet.payload[3]>=1&&packet.payload[3]<=kCompanionTextChunk);
            assert(!std::memcmp(packet.payload.data()+4,phrase+offset,packet.payload[3]));
            offset+=packet.payload[3];++chunks;
        }else{
            assert(packet.op==CompanionOp::TextCommit&&packet.payload[0]==0);
            const uint16_t total=static_cast<uint16_t>(packet.payload[1]|(uint16_t(packet.payload[2])<<7u));
            assert(total==std::strlen(phrase)&&offset==total);commitSequence=packet.sequence;
        }
    }
    assert(chunks==(std::strlen(phrase)+kCompanionTextChunk-1)/kCompanionTextChunk&&commitSequence);
    CompanionPacket busy;busy.op=CompanionOp::Error;busy.session=discover.session;busy.sequence=commitSequence;
    busy.size=1;busy.payload[0]=static_cast<uint8_t>(CompanionError::QueueFull);
    const auto busyMessage=encodeCompanion(busy);controller.receive(busyMessage.data.data(),busyMessage.size);
    assert(std::strstr(controller.model().notice,"queue full")!=nullptr&&controller.model().companionReady);

    controller.dispatch({ActionType::SpeechToggleMode});
    for(const char ch:"M AE1 SH IY N")if(ch)controller.dispatch({ActionType::SpeechKey,static_cast<int16_t>(ch)});
    assert(controller.model().speechMode==1);
    controller.dispatch({ActionType::SpeechSubmit});
    assert(controller.popMidi(message));
    CompanionPacket phonetic;assert(decodeCompanion(message.data.data(),message.size,phonetic));
    assert(phonetic.op==CompanionOp::TextChunk&&phonetic.payload[0]==1);
}
void boundsAndHonestReadback() {
    Rig rig; rig.connect("zaaggenz-native");
    rig.controller.dispatch({fm1::ActionType::NoteDelta,127});
    rig.controller.dispatch({fm1::ActionType::SetStepNote,0,127});
    rig.engine.disconnect(); rig.controller.setConnection(fm1::ConnectionState::Offline);
    rig.connect("xenoresonator-native");
    assert(rig.controller.model().note==84 && rig.controller.model().sequence.steps[0].note==84);
    rig.controller.dispatch({fm1::ActionType::StepNoteDelta,1000});
    assert(rig.controller.model().sequence.steps[0].note==84);
    rig.controller.dispatch({fm1::ActionType::StepNoteDelta,-1000});
    assert(rig.controller.model().sequence.steps[0].note==36);
    rig.controller.setControl(3,80); rig.drain();
    assert(std::strcmp(rig.controller.model().controls[3].display,"Alien metal")==0);
    rig.controller.tick(1600); // A read has been queued, but no reply has arrived.
    assert(!rig.controller.model().telemetryAvailable);
    rig.drain();
    assert(rig.controller.model().telemetryAvailable);
}
}
int main() {
    negotiatedAndUnavailable(); rapidInputAndBarriers(); releaseAndReconnect(); speechSubmission(); boundsAndHonestReadback();
    std::puts("companion controller: identity gates, speech chunks, 100000 XY samples, ordering, panic, reconnect, bounds PASS");
}
