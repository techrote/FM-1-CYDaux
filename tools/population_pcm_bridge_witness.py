"""Real TCP bridge + exact #58 standalone foreground/FIFO/audio on a native host.
Actual native canonical/audio receipts and mixed local typed-origin/legacy TCP fault witness.\nIncludes a test-only CY1 lifecycle envelope bound to actual native speech leases.\nNo USB, UI, registered population profiles, typed wire semantics, target timing or independent QA claim.
Run: python tools/population_pcm_bridge_witness.py /path/to/VIBEWARE --cc gcc
"""
import argparse
import ctypes
import hashlib
import json
from pathlib import Path
import socket
import struct
import subprocess
import tempfile

from population_bridge_witness import ROOT, PINS as HISTORICAL_BRIDGE_PINS, blob, check, Endpoint

# The standalone ingress witness retains its immutable historical server pin.
# This cumulative paired PCM campaign explicitly authenticates the evolved
# shared bridge (speech + Ecophon); do not change the pinned target or relax
# the byte-for-byte check in main().
PINS = {**HISTORICAL_BRIDGE_PINS,
        "bridge/server.py": "635f7d744f04248e5564920ee943246a867382a5"}
from bridge.server import BridgeServer
from bridge.protocol import encode_frame

TARGET = {
    "instruments/voxform/voxform.c": "5733f00a82d889d63d409c43763485bfacb32fd1",
    "instruments/voxform/voxform.h": "f63cbd1df532a452e71e741f7ce8b20ba75a1d69",
    "instruments/tts_population/population.c": "648d23fd5ecfc6a2441a9db54129ced05bd4df55",
    "instruments/tts_population/population.h": "233dffb5bb70c203133a389ddfb23a9c358801df",
    "instruments/tts_population/fm1_app.h": "d221b3d71a1ab9dc4b3fcdcda58097af1c58694e",
    "platform/companion/population_endpoint.h": "d88e661cc2c8e61933afa075cee722419f68437e",
    "platform/companion/population_receipt.h": "ea5382b7dd956d349dd010c565b23fe2a50ae451",
    "platform/companion/population_origin.h": "0a41fc6a41868226aa1b37a3fefb978dbe6b755c",
    "platform/emulator/rate.h": "5f568b0e76df2f1082c5b6c037617674c95c5629",
    "platform/companion/cyd_endpoint.c": "3d127b44bc22a9e140452e5870cad4f586809d52",
    "platform/companion/cyd_endpoint.h": "ed235b069d15eb38f0c61b9910c5e3d23fb2add6",
}
REV = "e4ff7684d36edf996bb09b4f19a96f14286e7e60"
DRIVER = r'''
#include <stdint.h>
#include <string.h>
#include <assert.h>
#include "cyd_endpoint.h"
#include "population_endpoint.h"
#include "population_receipt.h"
#include "population_origin.h"
#include "rate.h"
/* Only sequential foreground/audio calls on the host. No timing/ISR claim. */
#define RING_PUBLISH() ((void)0)
static uint32_t fm1_ticks(void){return 0;}
#include "adapter.inc"
static uint8_t msg[3];static int pending;
static int midi_get(uint8_t *st,uint8_t *d1,uint8_t *d2){
    if(!pending)return 0;
    pending=0;*st=msg[0];*d1=msg[1];*d2=msg[2];return 1;
}
void init(void){
#ifdef POP_HERALD
    sh_init(&context);
#endif
}
void input(uint8_t a,uint8_t b,uint8_t c){
    uint8_t st,d1,d2;msg[0]=a;msg[1]=b;msg[2]=c;pending=1;
#include "ingress.inc"
}
void render(int32_t *out,uint32_t n){app_audio(out,n);}
/* Test-only native foreground calls. These are NOT decoded from TCP or MIDI. */
uint32_t typed_begin(void){return population_companion_begin();}
int typed_end(uint32_t token){return population_companion_end(token);}
int typed_panic(uint32_t token){return population_companion_panic(token);}
int typed_rate(uint32_t token,unsigned value){return population_companion_parameter(token,POP_RATE,value);}
int typed_parameter7(uint32_t token,unsigned id,unsigned value){
    return population_companion_parameter7(token,id,value);
}
int typed_parameter_exact(uint32_t token,unsigned id,unsigned value){
    return population_companion_parameter(token,id,value);
}
#ifdef POP_HERALD
unsigned legacy_certainty(void){return certainty;}
#endif
void parameter_snapshot(uint32_t *out){
    uint32_t v[]={wanted.version,slot,wr,wanted.controls.rate,wanted.mute};
    memcpy(out,v,sizeof v);
}
int typed_submit_note(uint32_t token,uint16_t revision,unsigned note,unsigned missing){
#ifdef POP_HERALD
    ShEvent e={SH_VERSION,1,SH_CONFLICT,2,1,revision,0};
    ShPolicy p={SH_ABSTRACT,60,100,0,0};
    return population_companion_submit_herald(token,missing==1?0:&e,missing==2?0:&p,note);
#else
    (void)revision;
    vf_plan p;
    if(vf_plan_phonemes(&p,"AA1 IY2 UW1")!=0)return POP_REFUSED;
    CvControls c=wanted.controls;c.pitch=60;
    return population_companion_submit_chimera(token,missing?0:&p,c,note);
#endif
}
/* Fault injection at the trusted native test boundary; not a wire codec.
 * Start from otherwise valid plans/events so each fault is isolated. */
unsigned structural_fault_count(void){
#ifdef POP_HERALD
    return 14;
#else
    return 7;
#endif
}
int typed_structural_fault(uint32_t token,uint16_t revision,unsigned fault){
#ifdef POP_HERALD
    ShEvent e={SH_VERSION,1,SH_CONFLICT,2,1,revision,0};
    ShPolicy p={SH_ABSTRACT,60,100,0,0};
    switch(fault){
    case 0:e.version=0;break;
    case 1:e.source=SH_SOURCES;break;
    case 2:e.kind=SH_KIND_COUNT;break;
    case 3:e.urgency=4;break;
    case 4:e.certainty=4;break;
    case 5:e.revision=0;break;
    case 6:e.reference=1;break;
    case 7:e.kind=SH_ACK;break;
    case 8:e.kind=SH_CHANGE;e.reference=e.revision;break;
    case 9:p.style=SH_STYLE_COUNT;break;
    case 10:p.pitch=35;break;
    case 11:p.rate=201;break;
    case 12:e.kind=SH_CANCEL;e.reference=e.revision+1;break;
    case 13:e.reference=1;return population_companion_submit_policy(token,&e,
        SH_ABSTRACT,60,100,60,POP_HERALD_DEFAULT,0,0);
    default:return -1;
    }
    return population_companion_submit_herald(token,&e,&p,60);
#else
    (void)revision;
    vf_plan p;
    if(vf_plan_phonemes(&p,"AA1 IY2 UW1")!=0)return -1;
    CvControls c=wanted.controls;c.pitch=60;c.rate=100;
    switch(fault){
    case 0:c.pitch=35;break;
    case 1:c.rate=201;break;
    case 2:p.truncated=1;break;
    case 3:p.count=0;break;
    case 4:p.count=VF_MAX_SEGMENTS+1u;break;
    case 5:p.segments[0].phoneme=VF_PH_COUNT;break;
    case 6:p.segments[0].duration_ms=0;break;
    default:return -1;
    }
    return population_companion_submit_chimera(token,&p,c,60);
#endif
}
int wire_scalar(unsigned id,unsigned value,unsigned *native){return pop_chimera_midi7_value(id,value,native);}
#ifdef POP_HERALD
int wire_submit(uint32_t token,const uint8_t *p,size_t n){
    ShEvent e;ShPolicy policy;uint8_t owner;
    if(!pop_wire_default_decode(p,n,&e,&policy,&owner))return POP_REFUSED;
    return population_companion_submit_herald(token,&e,&policy,owner);
}
int wire_canonical(uint32_t token,unsigned source,uint8_t *out){
    PopCanonicalReceipt r;
    if(!token||token!=companion_origin.live||source>=SH_SOURCES||!out)return -1;
    if(!population_companion_read_canonical(token,source,&r))return 0;
    return pop_wire_canonical_encode(out,POP_CANONICAL_BYTES,&r.event,r.active)?POP_CANONICAL_BYTES:-1;
}
int typed_policy(uint32_t token,uint16_t revision,unsigned style,unsigned pitch,
                 unsigned rate,unsigned note,unsigned mode,const char *data,size_t length){
    ShEvent e={SH_VERSION,1,SH_CONFLICT,2,1,revision,0};
    return population_companion_submit_policy(token,&e,style,pitch,rate,note,mode,data,length);
}
#else
int typed_text(uint32_t token,unsigned mode,const char *data,size_t length,unsigned note){
    return population_companion_submit_text(token,mode,data,length,note);
}
int typed_chunk(uint32_t token,unsigned mode,size_t offset,const char *data,size_t length){
    return population_companion_text_chunk(token,mode,offset,data,length);
}
int typed_commit(uint32_t token,unsigned mode,size_t total,unsigned note){
    return population_companion_text_commit(token,mode,total,note);
}
int typed_commit_current(uint32_t token,unsigned mode,size_t total){
    return population_companion_text_commit_current(token,mode,total);
}
#endif
int typed_submit(uint32_t token,uint16_t revision){
    return typed_submit_note(token,revision,60,0);
}
/* Named native fields only, not a wire ABI. */
static void receipt_fields(PopAppliedReceipt r,uint32_t *out){
    uint32_t v[]={r.event_valid,r.event_id,r.event_version,r.command_version,
        r.panic_serial,r.pending,r.active,r.owner,r.muted,
        r.event.version,r.event.source,r.event.kind,r.event.urgency,r.event.certainty,
        r.event.revision,r.event.reference,r.controls.pitch,r.controls.rate,
        r.controls.formant,r.controls.identity,r.controls.breath,r.controls.effort,r.controls.roughness,r.event_origin,r.active_origin,r.companion_epoch};
    memcpy(out,v,sizeof v);
}
int receipt_snapshot(uint32_t *out){
    PopAppliedReceipt r;
    if(!read_audio_receipt(&r))return 0;
    receipt_fields(r,out);return 1;
}
int lease_audio(uint32_t token,uint32_t *out){
    PopAppliedReceipt r; unsigned char before[sizeof r];
    memset(&r,0xa5,sizeof r);memcpy(before,&r,sizeof r);
    if(!population_companion_read_audio(token,&r))return memcmp(before,&r,sizeof r)?-1:0;
    receipt_fields(r,out);return 1;
}
int lease_audio_null(uint32_t token){return population_companion_read_audio(token,0);}
int lease_canonical(uint32_t token,unsigned src,uint32_t *out){
#ifdef POP_HERALD
    PopCanonicalReceipt r; unsigned char before[sizeof r];
    memset(&r,0xa5,sizeof r);memcpy(before,&r,sizeof r);
    if(!population_companion_read_canonical(token,src,&r))return memcmp(before,&r,sizeof r)?-1:0;
    uint32_t v[]={r.active,r.event.version,r.event.source,r.event.kind,r.event.urgency,r.event.certainty,r.event.revision,r.event.reference};
    memcpy(out,v,sizeof v);return 1;
#else
    (void)token;(void)src;(void)out;return 0;
#endif
}
int lease_canonical_null(uint32_t token){
#ifdef POP_HERALD
    return population_companion_read_canonical(token,0,0);
#else
    (void)token;return 0;
#endif
}
int canonical_snapshot(unsigned source_index,uint32_t *out){
#ifdef POP_HERALD
    if(source_index>=SH_SOURCES||!context.seen[source_index])return 0;
    PopCanonicalReceipt r=canonical_receipts[source_index];
    uint32_t v[]={r.active,r.event.version,r.event.source,r.event.kind,
        r.event.urgency,r.event.certainty,r.event.revision,r.event.reference};
    memcpy(out,v,sizeof v);return 1;
#else
    (void)source_index;(void)out;return 0;
#endif
}
/* Test-only envelope: existing Xenoresonator identity selects the decoder
 * lifecycle only. No population profile, parameter or note mapping, and
 * absolutely no synthetic State reply. Native events stay direct calls. */
static CydEndpoint lifecycle;
static uint32_t life_token,life_wire,life_opens,life_closes;
static int life_open(void *context,uint32_t wire){
    (void)context;
    uint32_t token=population_companion_begin();
    if(!token)return 0;
    assert(!life_token&&!life_wire);
    life_token=token;life_wire=wire;life_opens++;return 1;
}
static void life_close(void *context,uint32_t wire){
    (void)context;
    assert(life_wire==wire&&life_token);
    assert(population_companion_end(life_token));
    life_wire=0;life_token=0;life_closes++;
}
static int life_apply(void *context,uint8_t op,const uint8_t *payload){
    (void)context;(void)payload;
    return op==CYD_PANIC&&population_companion_panic(life_token);
}
int lifecycle_init(void){
    return cyd_endpoint_init_lifecycle(&lifecycle,CYD_XENORESONATOR,1,0,
                                      life_apply,0,life_open,life_close);
}
int lifecycle_receive(const uint8_t *data,size_t len,uint32_t now){
    uint8_t reply[CYD_ENDPOINT_MAX_FRAME];size_t n=0;
    if(!cyd_endpoint_receive(&lifecycle,data,len,now,reply,&n))return -1;
    if(!n)return 0;
    assert(n==15u+reply[13]);
    return reply[6]==CYD_ERROR?100+reply[14]:reply[6];
}
void lifecycle_tick(uint32_t now){cyd_endpoint_tick(&lifecycle,now);}
void lifecycle_disconnect(void){cyd_endpoint_disconnect(&lifecycle);}
void lifecycle_snapshot(uint32_t *out){
    uint32_t values[]={life_token,lifecycle.session,lifecycle.last_ms,
        lifecycle.reply_pending,life_opens,life_closes,lifecycle.expired};
    memcpy(out,values,sizeof values);
}
void snapshot(uint32_t *o){
    uint32_t s[]={wr,rd,overflow,event_id,applied_event,wanted.serial,applied_serial,
        active,owner,wanted.cutoff,
#ifdef POP_HERALD
        context.last[0].revision,applied_context_revision,
#else
        0,0,
#endif
    };
    memcpy(o,s,sizeof s);
}
'''
KEYS = "wr rd overflow event_id applied_event serial applied_serial active owner cutoff canonical applied_revision".split()


RECEIPT_KEYS = ("event_valid event_id event_version command_version panic_serial pending active owner muted "
                "version source kind urgency certainty revision reference pitch rate formant identity "
                "breath effort roughness event_origin active_origin companion_epoch").split()
CANONICAL_KEYS = "active version source kind urgency certainty revision reference".split()


class AudioEndpoint(Endpoint):
    detail = "native actual foreground and audio core (test only)"

    def __init__(self, library):
        super().__init__(library)
        self.lib.init.argtypes = []
        self.lib.init.restype = None
        self.lib.init()
        self.lib.typed_begin.argtypes = []
        self.lib.typed_begin.restype = ctypes.c_uint32
        self.lib.typed_end.argtypes = [ctypes.c_uint32]
        self.lib.typed_end.restype = ctypes.c_int
        self.lib.typed_panic.argtypes = [ctypes.c_uint32]
        self.lib.typed_panic.restype = ctypes.c_int
        self.lib.typed_rate.argtypes = [ctypes.c_uint32, ctypes.c_uint]
        self.lib.typed_rate.restype = ctypes.c_int
        self.lib.parameter_snapshot.argtypes = [ctypes.POINTER(ctypes.c_uint32)]
        self.lib.parameter_snapshot.restype = None
        if hasattr(self.lib, "typed_text"):
            self.lib.typed_text.argtypes = [ctypes.c_uint32, ctypes.c_uint, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint]
            self.lib.typed_text.restype = ctypes.c_int
            self.lib.typed_chunk.argtypes = [ctypes.c_uint32, ctypes.c_uint, ctypes.c_size_t,
                                             ctypes.c_void_p, ctypes.c_size_t]
            self.lib.typed_chunk.restype = ctypes.c_int
            self.lib.typed_commit.argtypes = [ctypes.c_uint32, ctypes.c_uint, ctypes.c_size_t, ctypes.c_uint]
            self.lib.typed_commit.restype = ctypes.c_int
            self.lib.typed_commit_current.argtypes = [ctypes.c_uint32, ctypes.c_uint, ctypes.c_size_t]
            self.lib.typed_commit_current.restype = ctypes.c_int
        if hasattr(self.lib, "typed_policy"):
            self.lib.typed_policy.argtypes = [ctypes.c_uint32, ctypes.c_uint16,
                ctypes.c_uint, ctypes.c_uint, ctypes.c_uint, ctypes.c_uint,
                ctypes.c_uint, ctypes.c_void_p, ctypes.c_size_t]
            self.lib.typed_policy.restype = ctypes.c_int
        self.lib.structural_fault_count.argtypes = []
        self.lib.structural_fault_count.restype = ctypes.c_uint
        self.lib.typed_structural_fault.argtypes = [ctypes.c_uint32, ctypes.c_uint16, ctypes.c_uint]
        self.lib.typed_structural_fault.restype = ctypes.c_int
        self.lib.typed_submit.argtypes = [ctypes.c_uint32, ctypes.c_uint16]
        self.lib.typed_submit.restype = ctypes.c_int
        self.lib.typed_submit_note.argtypes = [ctypes.c_uint32, ctypes.c_uint16, ctypes.c_uint, ctypes.c_uint]
        self.lib.typed_submit_note.restype = ctypes.c_int
        self.lib.render.argtypes = [ctypes.POINTER(ctypes.c_int32), ctypes.c_uint32]
        self.lib.render.restype = None
        self.lib.receipt_snapshot.argtypes = [ctypes.POINTER(ctypes.c_uint32)]
        self.lib.receipt_snapshot.restype = ctypes.c_int
        self.lib.canonical_snapshot.argtypes = [ctypes.c_uint, ctypes.POINTER(ctypes.c_uint32)]
        self.lib.canonical_snapshot.restype = ctypes.c_int
        self.lib.lease_audio.argtypes = [ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32)]
        self.lib.lease_audio.restype = ctypes.c_int
        self.lib.lease_canonical.argtypes = [ctypes.c_uint32, ctypes.c_uint, ctypes.POINTER(ctypes.c_uint32)]
        self.lib.lease_canonical.restype = ctypes.c_int
        for fn in (self.lib.lease_audio_null, self.lib.lease_canonical_null):
            fn.argtypes = [ctypes.c_uint32]
            fn.restype = ctypes.c_int

    def state(self):
        values = (ctypes.c_uint32 * len(KEYS))()
        self.lib.snapshot(values)
        return dict(zip(KEYS, values))

    def parameter_state(self):
        v = (ctypes.c_uint32 * 5)()
        self.lib.parameter_snapshot(v)
        return dict(zip(("version", "slot", "wr", "rate", "mute"), v))

    def receipt(self):
        v = (ctypes.c_uint32 * len(RECEIPT_KEYS))()
        return dict(zip(RECEIPT_KEYS, v)) if self.lib.receipt_snapshot(v) else None

    def canonical(self, source):
        v = (ctypes.c_uint32 * len(CANONICAL_KEYS))()
        return dict(zip(CANONICAL_KEYS, v)) if self.lib.canonical_snapshot(source, v) else None

    def leased_audio(self, token):
        v = (ctypes.c_uint32 * len(RECEIPT_KEYS))(*([0xa5a5a5a5] * len(RECEIPT_KEYS)))
        status = self.lib.lease_audio(token, v)
        check(status in (0,1), "native audio refusal modified output")
        if not status:
            check(all(x == 0xa5a5a5a5 for x in v), "audio refusal leaked output")
            return None
        return dict(zip(RECEIPT_KEYS, v))

    def leased_canonical(self, token, source):
        v = (ctypes.c_uint32 * len(CANONICAL_KEYS))(*([0xa5a5a5a5] * len(CANONICAL_KEYS)))
        status = self.lib.lease_canonical(token, source, v)
        check(status in (0,1), "native canonical refusal modified output")
        if not status:
            check(all(x == 0xa5a5a5a5 for x in v), "canonical refusal leaked output")
            return None
        return dict(zip(CANONICAL_KEYS, v))

    def pcm(self, blocks):
        samples = []
        for _ in range(blocks):
            out = (ctypes.c_int32 * 512)()
            self.lib.render(out, 256)
            check(list(out[::2]) == list(out[1::2]), "stereo mismatch")
            samples.extend(out)
        return {"frames": blocks * 256, "nonzero": sum(v != 0 for v in samples),
                "sha256": hashlib.sha256(struct.pack("<" + "i" * len(samples), *samples)).hexdigest()}


def exercise(endpoint, herald, controller):
    server = BridgeServer(endpoint, "fixture-token", port=0, mode="midi", profile="sloop",
                          clock=lambda: 0.0)
    sock = None
    results = []

    def batch(*messages):
        frames = [{"type":"midi","data":list(m)} for m in messages]
        send(frames, [])

    def send(frames, expected):
        sock.sendall(b"".join(encode_frame(f) for f in frames) +
                     encode_frame({"type":"ping","id":7}))
        for _ in range(20):
            server.step(.01)
        data = b""
        while not data.endswith(b'"id":7}\n'):
            part = sock.recv(4096)
            check(part and len(data) + len(part) <= 8192, "unexpected bridge response")
            data += part
        replies = [json.loads(line) for line in data.splitlines()][:-1]
        check([r["type"] for r in replies] == expected, "bridge response types")

    def connect():
        nonlocal sock
        sock = socket.create_connection(server.address, timeout=2)
        sock.settimeout(2)
        server.step(.01)
        send([{"type":"hello","protocol":1,"token":"fixture-token"}], ["hello"])

    def drop():
        nonlocal sock
        sock.close()
        sock = None
        for _ in range(4):
            server.step(.01)
        check(server.client is None, "session not retired")

    def note(n):
        return (0x90,n,90)

    def record(label, pcm=None):
        state, r = endpoint.state(), endpoint.receipt()
        check(r is not None and r["event_valid"] == 1, "missing audio-owned event")
        check(r["event_id"] == state["applied_event"] and r["panic_serial"] == state["applied_serial"]
              and r["pending"] == state["wr"] - state["rd"] and r["active"] == state["active"]
              and r["owner"] == state["owner"], "snapshot inconsistent with audio publication")
        canonical = [endpoint.canonical(i) for i in range(4)]
        if herald:
            check(r["revision"] == state["applied_revision"], "audio revision readback")
        else:
            check(all(v is None for v in canonical), "Chimera has no Herald canonical state")
        results.append({"case":label, "state":state, "receipt":r, "canonical":canonical, "pcm":pcm})

    try:
        connect()
        check(endpoint.receipt() is None and endpoint.canonical(4) is None, "pre-audio/invalid source")
        check(all(endpoint.canonical(i) is None for i in range(4)), "unseen canonical source")
        # Legacy metadata is test-only raw MIDI, never a new profile registration.
        batch((0xc0,4 if herald else 0),note(60),(0x80,60,64))
        check(endpoint.state()["wr"] == 1 and endpoint.state()["applied_event"] == 0,
              "foreground admission must precede audio")
        if herald:
            batch(note(60))
            s = endpoint.state()
            check(s["canonical"] == 2 and s["wr"] == 1 and s["applied_revision"] == 0,
                  "suppressed canonical revision must not create an audio receipt")
        check(endpoint.receipt() is None, "foreground admission fabricated audio receipt")
        if herald:
            c = endpoint.canonical(0)
            check(c is not None and c["revision"] == 2 and c["reference"] == 0
                  and c["source"] == 0 and c["kind"] == 0, "stored canonical suppression receipt")
        pcm = endpoint.pcm(32)
        s = endpoint.state()
        check(pcm["nonzero"] > 64 and s["applied_event"] == 1, "first actual PCM")
        initial = endpoint.receipt()
        check(initial is not None and initial["event_id"] == 1 and initial["event_version"] > 0
              and initial["muted"] == 0 and initial["pending"] == 0, "initial receipt")
        if herald:
            check(initial["revision"] == 1 and initial["source"] == 0 and initial["kind"] == 0
                  and initial["reference"] == 0, "first Herald event receipt")
        else:
            check(initial["version"] == 0 and initial["pitch"] == 60, "Chimera receipt fields")
        if herald:
            check(s["canonical"] == 2 and s["applied_revision"] == 1, "receipt distinction")
        record("initial audio and optional suppression", pcm)

        # Four distinct conflicts (Herald) or notes (Chimera), then one overflow.
        batch(*(note(n) for n in (68,69,70,71,72)))
        s = endpoint.state()
        check(s["wr"] == 5 and s["rd"] == 1 and s["overflow"] == 1, "full FIFO")
        if herald:
            check(s["canonical"] == 3, "busy must not advance canonical context")
        check(endpoint.receipt() == initial, "queue mutated audio-owned receipt early")
        drop()
        check(endpoint.receipt() == initial, "disconnect fabricated applied panic receipt")
        check(endpoint.sent[-2:] == [(0xb0,64,0),(0xb0,123,0)], "release packet pair")
        check(endpoint.state()["cutoff"] == 5 and endpoint.state()["serial"] == 1,
              "disconnect cutoff before audio")
        connect()
        batch(note(68))
        check(endpoint.state()["wr"] == 5 and endpoint.state()["overflow"] == 2,
              "full pending cutoff refuses new note, no replay")
        pcm = endpoint.pcm(87)
        s = endpoint.state()
        check(pcm["nonzero"] == 0 and s["rd"] == 5 and s["applied_event"] == 1
              and s["applied_serial"] == 1, "pending cutoff must discard four stale events")
        muted = endpoint.receipt()
        check(muted["muted"] == 1 and muted["active"] == 0 and muted["owner"] == 0
              and muted["event_id"] == initial["event_id"] and muted["event_version"] == initial["event_version"]
              and muted["revision"] == initial["revision"] and muted["pending"] == 0,
              "panic preserves historical event, clears live state")
        record("full FIFO disconnect / reconnect before audio / silence", pcm)

        batch(note(68))
        pcm = endpoint.pcm(32)
        check(pcm["nonzero"] > 64 and endpoint.state()["applied_event"] == 6,
              "fresh event after cutoff")
        record("fresh audio after drain", pcm)

        # Partial FIFO: reconnect can enqueue before the audio sees the panic.
        batch(note(69))
        drop()
        check(endpoint.state()["cutoff"] == 7, "partial cutoff")
        connect()
        batch(note(70))
        check(endpoint.state()["wr"] == 8 and endpoint.state()["rd"] == 6,
              "new event queued after old cutoff")
        pcm = endpoint.pcm(32)
        s = endpoint.state()
        check(pcm["nonzero"] > 64 and s["rd"] == 8 and s["applied_event"] == 8
              and s["applied_serial"] == 2, "must apply only post-cutoff event")
        resumed = endpoint.receipt()
        check(resumed["event_id"] == 8 and resumed["panic_serial"] == 2 and resumed["muted"] == 0,
              "new session receipt identifies fresh event")
        record("partial FIFO disconnect / new session before audio", pcm)
        drop()
        pcm = endpoint.pcm(87)
        check(pcm["nonzero"] == 0 and endpoint.state()["applied_serial"] == 3,
              "final panic silence")
        final = endpoint.receipt()
        check(final["event_id"] == resumed["event_id"] and final["event_version"] == resumed["event_version"]
              and final["muted"] == 1 and final["owner"] == 0 and final["active"] == 0,
              "final panic receipt historical identity")
        record("final release", pcm)
        connect()
        batch((0xb0,16,100))
        check(endpoint.receipt() == final, "CC reported applied before audio")
        pcm = endpoint.pcm(4)
        changed = endpoint.receipt()
        check(pcm["nonzero"] == 0 and changed["command_version"] != final["command_version"]
              and changed["event_id"] == final["event_id"] and changed["muted"] == 1,
              "muted parameter command cannot create event")
        record("muted parameter command", pcm)
        batch(note(64))
        pcm = endpoint.pcm(32)
        after = endpoint.receipt()
        check(pcm["nonzero"] > 64 and after["event_id"] == 9 and after["muted"] == 0,
              "fresh note after muted control")
        if not herald:
            check(after["identity"] == 200 and after["pitch"] == 64, "actual Chimera control readback")
        record("fresh audio after muted control", pcm)

        # Deliberately combine actual legacy TCP ingress with the direct native
        # typed seam. No claim that the bridge binds a typed token on the wire.
        drop()
        check(endpoint.pcm(4)["nonzero"] == 0, "legacy release silence")
        connect()
        lib = endpoint.lib
        a = lib.typed_begin()
        check(a != 0 and lib.typed_begin() == 0, "single live native generation")
        check(lib.typed_submit(a, 16384) == 1, "native typed admission")
        pcm = endpoint.pcm(4)
        typed = endpoint.receipt()
        check(pcm["nonzero"] > 64 and typed["active_origin"] == a
              and typed["event_origin"] == a, "native typed audio receipt")
        if herald:
            check(typed["revision"] == 16384, "full-width typed revision")
        # CC-only TCP connection has no legacy note ownership. Its disconnect
        # must not global-panic the independently active typed origin.
        batch((0xb0,17,75))
        before = len(endpoint.sent)
        drop()
        check(len(endpoint.sent) == before, "CC-only drop emitted legacy panic")
        pcm = endpoint.pcm(4)
        r = endpoint.receipt()
        check(pcm["nonzero"] > 64 and r["active_origin"] == a
              and r["event_id"] == typed["event_id"]
              and r["panic_serial"] == typed["panic_serial"],
              "CC-only TCP loss disturbed typed speech")
        record("CC-only TCP loss preserves typed origin", pcm)
        check(lib.typed_end(a) == 1 and lib.typed_end(a) == 0, "native end once")
        before_state = endpoint.state()
        before_canonical = endpoint.canonical(1)
        check(lib.typed_submit(a, 16385) == 0
              and endpoint.state() == before_state
              and endpoint.canonical(1) == before_canonical, "stale typed origin mutated state")
        pcm = endpoint.pcm(4)
        r = endpoint.receipt()
        check(pcm["nonzero"] == 0 and r["event_origin"] == a
              and r["active_origin"] == 0 and r["active"] == 0,
              "typed retirement must clear live but retain historical origin")
        record("typed retirement and stale token refusal", pcm)

        # Retire queued typed generation B; put an actual TCP note and fresh
        # typed generation C behind it before any audio boundary.
        b = lib.typed_begin()
        check(b > a and lib.typed_submit(b, 16385) == 1, "old queued typed event")
        check(lib.typed_end(b) == 1, "retire queued generation")
        c = lib.typed_begin()
        check(c > b and lib.typed_end(b) == 0, "new token cannot be retired by old")
        connect()
        old_id = endpoint.state()["event_id"]
        batch(note(62)) # Herald source 2; not the direct typed source 1.
        legacy_id = endpoint.state()["event_id"]
        check(legacy_id == old_id + 1, "actual TCP note not admitted")
        check(lib.typed_submit(c, 16386) == 1, "fresh typed event")
        fresh_id = endpoint.state()["event_id"]
        check(fresh_id == legacy_id + 1, "typed admission identity")
        pcm = endpoint.pcm(1)
        r = endpoint.receipt()
        check(pcm["nonzero"] > 0 and r["event_id"] == legacy_id
              and r["event_origin"] == 0 and r["pending"] == 1,
              "old typed event not discarded before legacy audio")
        record("retired typed FIFO skips to actual TCP note", pcm)
        pcm = endpoint.pcm(4)
        r = endpoint.receipt()
        check(pcm["nonzero"] > 64 and r["event_id"] == fresh_id
              and r["event_origin"] == c and r["active_origin"] == c
              and r["pending"] == 0, "fresh typed FIFO ordering")
        if herald:
            check(r["revision"] == 16386, "fresh full-width event receipt")
        record("fresh typed generation follows legacy note", pcm)
        # Legacy note-owning disconnect retains global panic semantics. It is
        # intentionally not the selective native typed-generation end API.
        drop()
        pcm = endpoint.pcm(4)
        r = endpoint.receipt()
        check(pcm["nonzero"] == 0 and r["muted"] and r["active_origin"] == 0
              and r["event_origin"] == c and r["event_id"] == fresh_id,
              "legacy global panic must not falsify historical origin")
        check(lib.typed_end(c) == 1, "explicit typed end remains separate")
        record("legacy global panic with mixed origin history", pcm)
        # Cross-route parameter ownership: native calls are a test-only seam,
        # CC18 arrives via the actual legacy TCP bridge. This is not typed wire.
        connect()
        d = lib.typed_begin()
        check(d > c, "new parameter generation")
        check(endpoint.pcm(1)["nonzero"] == 0, "initial muted boundary")
        base = endpoint.receipt()
        state = endpoint.parameter_state()
        for token, value in ((0,150),(c,150),(d,49),(d,201),(d,256)):
            check(lib.typed_rate(token,value) == 0
                  and endpoint.parameter_state() == state
                  and endpoint.receipt() == base, "invalid/stale native rate side effect")
        check(lib.typed_rate(d,150) == 1, "native rate admission")
        check(endpoint.parameter_state()["rate"] == 150, "native desired rate")
        batch((0xb0,18,127))
        check(endpoint.parameter_state()["rate"] == 200, "actual TCP rate max")
        check(lib.typed_rate(d,175) == 1, "native rate after TCP")
        check(endpoint.parameter_state()["rate"] == 175
              and endpoint.parameter_state()["wr"] == state["wr"]
              and endpoint.parameter_state()["mute"] == 1
              and endpoint.receipt() == base, "mixed commands fabricated audio or event")
        pcm = endpoint.pcm(4)
        r = endpoint.receipt()
        check(pcm["nonzero"] == 0 and r["rate"] == 175 and r["muted"]
              and r["event_id"] == base["event_id"]
              and r["command_version"] == endpoint.parameter_state()["version"],
              "muted mixed-route last command not applied")
        record("muted native/TCP/native rate order", pcm)

        check(lib.typed_submit(d,16387) == 1, "new typed speech")
        pcm = endpoint.pcm(4)
        base = endpoint.receipt()
        check(pcm["nonzero"] > 64 and base["active_origin"] == d, "typed speech before mixed controls")
        check(lib.typed_rate(d,160) == 1, "active native rate")
        batch((0xb0,18,0))
        check(endpoint.parameter_state()["rate"] == 50
              and endpoint.receipt() == base, "active TCP rate not deferred")
        pcm = endpoint.pcm(4)
        r = endpoint.receipt()
        check(pcm["nonzero"] > 64 and r["rate"] == 50
              and r["event_id"] == base["event_id"] and r["event_version"] == base["event_version"]
              and r["active_origin"] == d
              and r["command_version"] == endpoint.parameter_state()["version"],
              "active mixed-route TCP last writer or event identity")
        record("active typed speech / TCP rate last writer", pcm)
        check(lib.typed_rate(d,180) == 1, "native rate before CC-only loss")
        before = len(endpoint.sent)
        drop()
        check(len(endpoint.sent) == before and endpoint.receipt() == r,
              "CC-only drop fabricated receipt or panic")
        pcm = endpoint.pcm(4)
        r = endpoint.receipt()
        check(pcm["nonzero"] > 64 and r["rate"] == 180 and r["active_origin"] == d
              and r["event_id"] == base["event_id"], "CC-only loss discarded live native control")
        record("CC-only loss preserves pending native rate", pcm)
        check(lib.typed_end(d) == 1, "retire parameter generation")
        connect()
        batch((0xb0,18,127))
        state = endpoint.parameter_state()
        check(lib.typed_rate(d,100) == 0 and endpoint.parameter_state() == state
              and endpoint.receipt() == r, "retired native token overwrote fresh TCP rate")
        pcm = endpoint.pcm(4)
        r = endpoint.receipt()
        check(pcm["nonzero"] == 0 and r["rate"] == 200 and r["active_origin"] == 0
              and r["event_id"] == base["event_id"] and r["event_origin"] == d
              and r["command_version"] == endpoint.parameter_state()["version"],
              "retired typed speech or fresh TCP rate incorrect")
        record("fresh TCP rate survives stale native generation", pcm)
        drop()

        # Consume the production transport-facing native read seam, not only
        # unrestricted diagnostic readback. Tokens are still test-only native calls.
        connect()
        history = endpoint.receipt()
        e = lib.typed_begin()
        check(e > d and endpoint.leased_audio(e) is None, "new lease read before audio epoch")
        check(endpoint.leased_audio(0) is None and endpoint.leased_audio(d) is None
              and lib.lease_audio_null(e) == 0, "invalid lease read")
        check(endpoint.leased_canonical(e,4) is None and endpoint.leased_canonical(d,1) is None
              and endpoint.leased_canonical(0,1) is None and lib.lease_canonical_null(e) == 0,
              "invalid canonical read")
        if herald:
            check(endpoint.leased_canonical(e,1) == endpoint.canonical(1)
                  and endpoint.leased_canonical(e,1)["revision"] == 16387,
                  "foreground canonical survives new lease before audio")
        check(lib.typed_end(e) == 1, "retire before audio")
        f = lib.typed_begin()
        check(f > e and endpoint.leased_audio(e) is None and endpoint.leased_audio(f) is None,
              "retired or not yet observed lease")
        batch((0xb0,18,0))
        check(endpoint.leased_audio(f) is None and endpoint.receipt() == history,
              "TCP command or lease begin fabricated audio readback")
        pcm = endpoint.pcm(4)
        current = endpoint.leased_audio(f)
        check(pcm["nonzero"] == 0 and current == endpoint.receipt()
              and current["companion_epoch"] == f and current["event_origin"] == d
              and current["event_id"] == history["event_id"] and current["rate"] == 50
              and current["active_origin"] == 0, "observed epoch not historical event origin")
        record("new read lease after TCP command and audio boundary", pcm)

        old_wr = endpoint.state()["wr"]
        batch(note(63))
        check(endpoint.state()["wr"] == old_wr + 1 and endpoint.leased_audio(f) == current,
              "legacy note admission must not fabricate readback")
        if herald:
            check(endpoint.leased_canonical(f,3) == endpoint.canonical(3),
                  "live canonical foreground receipt")
        pcm = endpoint.pcm(4)
        legacy = endpoint.leased_audio(f)
        check(pcm["nonzero"] > 64 and legacy == endpoint.receipt()
              and legacy["event_origin"] == 0 and legacy["active_origin"] == 0
              and legacy["companion_epoch"] == f and legacy["event_id"] != current["event_id"],
              "legacy audio receipt through live native read lease")
        record("actual TCP note observed under independent read lease", pcm)

        check(lib.typed_submit(f,16388) == 1 and endpoint.leased_audio(f) == legacy,
              "typed admission fabricated audio readback")
        if herald:
            check(endpoint.leased_canonical(f,1)["revision"] == 16388,
                  "canonical full-width revision before audio")
        pcm = endpoint.pcm(4)
        typed = endpoint.leased_audio(f)
        check(pcm["nonzero"] > 64 and typed == endpoint.receipt()
              and typed["companion_epoch"] == f and typed["active_origin"] == f
              and typed["event_origin"] == f and typed["event_id"] != legacy["event_id"],
              "typed audio receipt after actual audio boundary")
        record("fresh typed audio under live read lease", pcm)
        drop()
        check(endpoint.leased_audio(f) == typed, "TCP loss fabricated audio panic")
        pcm = endpoint.pcm(4)
        panic = endpoint.leased_audio(f)
        check(pcm["nonzero"] == 0 and panic == endpoint.receipt() and panic["muted"]
              and panic["companion_epoch"] == f and panic["event_origin"] == f
              and panic["active_origin"] == 0, "legacy global panic with live read lease")
        check(lib.typed_end(f) == 1 and endpoint.leased_audio(f) is None
              and endpoint.leased_canonical(f,1) is None and endpoint.receipt() == panic,
              "retired lease must immediately refuse even before audio")
        record("legacy panic then immediate read lease revocation", pcm)
        # Strict transport-facing ingress is distinct from the standalone
        # origin-zero helper. Test invalid inputs before and during FIFO pressure.
        connect()
        g = lib.typed_begin()
        check(g > f, "fresh strict ingress lease")
        pcm = endpoint.pcm(4)
        check(pcm["nonzero"] == 0, "muted before strict ingress")

        def reject_strict(revision):
            saved = (endpoint.state(), endpoint.parameter_state(), endpoint.receipt(),
                     [endpoint.canonical(i) for i in range(4)])
            bad = [(0,60,0),(f,60,0),(g,35,0),(g,85,0),(g,316,0),
                   (g,0xffffffff,0),(g,60,1)]
            if herald:
                bad.append((g,60,2))
            for token, n, missing in bad:
                check(lib.typed_submit_note(token,revision,n,missing) == 0,
                      "strict ingress accepted invalid lease/note/pointer")
                check((endpoint.state(), endpoint.parameter_state(), endpoint.receipt(),
                       [endpoint.canonical(i) for i in range(4)]) == saved,
                      "strict refusal changed FIFO/overflow/canonical/command/audio")
            return len(bad)

        def reject_structural(revision):
            # The actual TCP bridge also owns live entries in this FIFO.
            # Refusal must not touch them or counterfeit BUSY/overflow.
            snapshot = (endpoint.state(), endpoint.parameter_state(), endpoint.receipt(),
                        [endpoint.canonical(i) for i in range(4)])
            count = lib.structural_fault_count()
            check(count == (14 if herald else 7), "structural fault inventory")
            for fault in range(count):
                check(lib.typed_structural_fault(g,revision,fault) == 0,
                      "structural fault not REFUSED: "+str(fault))
                check((endpoint.state(), endpoint.parameter_state(), endpoint.receipt(),
                       [endpoint.canonical(i) for i in range(4)]) == snapshot,
                      "structural fault mutated mixed route: "+str(fault))
            return count

        refused = reject_strict(16389)
        structural_empty = reject_structural(16389)
        record("strict ingress refuses invalid inputs with empty FIFO", pcm)
        results[-1]["refusals"] = refused
        results[-1]["structural_refusals"] = structural_empty
        start_id = endpoint.state()["event_id"]
        check(lib.typed_submit_note(g,16389,36,0) == 1, "lower note boundary")
        batch(note(68))
        check(endpoint.state()["event_id"] == start_id + 2, "TCP note between typed events")
        check(lib.typed_submit_note(g,16390,84,0) == 1, "upper note boundary")
        check(lib.typed_submit_note(g,16391,60,0) == 1, "fourth FIFO entry")
        full = endpoint.state()
        check(full["wr"] - full["rd"] == 4, "mixed FIFO not full")
        refused = reject_strict(16392)
        structural_full = reject_structural(16392)
        saved_parameter = endpoint.parameter_state()
        saved_audio = endpoint.receipt()
        saved_canonical = [endpoint.canonical(i) for i in range(4)]
        check(lib.typed_submit_note(g,16392,60,0) == 3, "valid full FIFO not BUSY")
        check(endpoint.state() == dict(full,overflow=full["overflow"]+1)
              and endpoint.parameter_state() == saved_parameter
              and endpoint.receipt() == saved_audio
              and [endpoint.canonical(i) for i in range(4)] == saved_canonical,
              "BUSY changed more than overflow counter")

        for offset, (expected_note, origin) in enumerate(((36,g),(68,0),(84,g),(60,g)),1):
            pcm = endpoint.pcm(1)
            r = endpoint.leased_audio(g)
            check(pcm["nonzero"] > 0 and r is not None and r["event_id"] == start_id+offset
                  and r["owner"] == expected_note and r["event_origin"] == origin
                  and r["active_origin"] == origin and r["pending"] == 4-offset,
                  "mixed strict/legacy FIFO order or boundary owner")
            if herald and origin:
                check(r["revision"] == {1:16389,3:16390,4:16391}[offset],
                      "strict FIFO lost full-width revision")
            record("strict mixed FIFO audio step "+str(offset), pcm)
            if offset == 1:
                # With one actual queued event drained, the same malformed
                # inputs must still be REFUSED without altering remaining PCM.
                results[-1]["full_fifo_structural_refusals"] = structural_full
                results[-1]["partially_drained_structural_refusals"] = reject_structural(16392)
                results[-1]["full_fifo_refusals"] = refused
                results[-1]["valid_full_fifo_busy"] = True
        drop()
        pcm = endpoint.pcm(4)
        r = endpoint.leased_audio(g)
        check(pcm["nonzero"] == 0 and r["muted"] and r["active_origin"] == 0
              and r["event_id"] == start_id+4 and r["event_origin"] == g,
              "legacy panic after strict mixed FIFO")
        check(lib.typed_end(g) == 1 and endpoint.leased_audio(g) is None,
              "strict lease not revoked")
        record("strict mixed FIFO legacy panic and retirement", pcm)
        # The new native panic is global, but does not retire the native lease
        # or disconnect the real authenticated TCP client. Unlike the native
        # counter-wrap fixture, exercise the existing TCP parser and client.
        connect()
        h = lib.typed_begin()
        check(h > g and endpoint.pcm(4)["nonzero"] == 0, "fresh panic lease")
        # Herald note 63 is source 3 SIGNAL, already active from the
        # read-lease case. A repeated identical signal advances canonical
        # revision but deliberately does not enqueue audio. Panic does not
        # erase that canonical context.
        if herald:
            previous = endpoint.canonical(3)
            check(previous is not None and previous["active"] == 1
                  and previous["kind"] == 0, "Herald source 3 signal precondition")
            before = endpoint.state()
            historical = endpoint.leased_audio(h)
            batch(note(63))
            canonical = endpoint.leased_canonical(h,3)
            check(canonical == dict(previous,revision=previous["revision"]+1)
                  and endpoint.state() == before
                  and endpoint.leased_audio(h) == historical,
                  "repeated Herald signal must update canonical only")
            pcm = endpoint.pcm(4)
            check(pcm["nonzero"] == 0 and endpoint.leased_audio(h) == historical,
                  "suppressed Herald signal restarted muted audio")
            record("repeated TCP Herald signal preserves panic silence", pcm)
        # Note 67 selects source 3 CHANGE for Herald, with the current
        # revision as its reference; unlike another SIGNAL it must enqueue.
        before = endpoint.state()
        historical = endpoint.leased_audio(h)
        batch(note(67))
        admitted = endpoint.state()
        check(admitted["wr"] == before["wr"]+1
              and admitted["event_id"] == before["event_id"]+1
              and endpoint.leased_audio(h) == historical,
              "fresh TCP speech must enqueue before audio")
        if herald:
            canonical = endpoint.leased_canonical(h,3)
            check(canonical is not None and canonical["kind"] == 1
                  and canonical["reference"] == previous["revision"]+1
                  and canonical["revision"] == previous["revision"]+2,
                  "Herald CHANGE must reference suppressed canonical revision")
        pcm = endpoint.pcm(4)
        live = endpoint.leased_audio(h)
        check(pcm["nonzero"] > 0 and live is not None and live["owner"] == 67
              and live["event_id"] == admitted["event_id"]
              and live["active_origin"] == 0 and live["event_origin"] == 0,
              "legacy TCP speech before native panic: "+str(live)+" PCM "+str(pcm))
        if herald:
            check(live["revision"] == canonical["revision"]
                  and live["reference"] == canonical["reference"],
                  "Herald CHANGE audio receipt lost canonical reference")
        record("live authenticated TCP speech before native panic", pcm)

        def panic_snapshot():
            return (endpoint.state(), endpoint.parameter_state(), endpoint.receipt(),
                    [endpoint.canonical(j) for j in range(4)])

        saved = panic_snapshot()
        for stale in (0,g):
            check(lib.typed_panic(stale) == 0 and panic_snapshot() == saved,
                  "invalid native panic disturbed current TCP audio")
        check(lib.typed_panic(h) == 1, "live native global panic refused")
        stopped = endpoint.state()
        check(stopped["serial"] == saved[0]["serial"]+1
              and stopped["cutoff"] == saved[0]["wr"]
              and stopped["wr"] == saved[0]["wr"]
              and endpoint.receipt() == live and endpoint.leased_audio(h) == live
              and [endpoint.canonical(j) for j in range(4)] == saved[3],
              "native panic falsified audio receipt or canonical history")
        # A real TCP control arriving after panic must not itself restart sound.
        batch((0xb0,18,0))
        check(endpoint.parameter_state()["rate"] == 50
              and endpoint.parameter_state()["mute"] == 1
              and endpoint.receipt() == live, "post-panic TCP CC admission")
        pcm = endpoint.pcm(4)
        quiet = endpoint.leased_audio(h)
        check(pcm["nonzero"] == 0 and quiet is not None and quiet["muted"]
              and quiet["rate"] == 50 and quiet["panic_serial"] == stopped["serial"]
              and quiet["event_id"] == live["event_id"] and quiet["active_origin"] == 0
              and quiet["active"] == 0 and quiet["companion_epoch"] == h,
              "native panic plus TCP CC failed exact silence or lease retention")
        record("native global panic and same-socket TCP control remain silent", pcm)

        # The same TCP session can immediately play again without renegotiation.
        before = endpoint.state()
        batch(note(71))
        check(endpoint.state()["wr"] == before["wr"]+1
              and endpoint.state()["event_id"] == live["event_id"]+1
              and endpoint.leased_audio(h) == quiet,
              "same-socket fresh TCP note did not enqueue before audio")
        pcm = endpoint.pcm(4)
        fresh = endpoint.leased_audio(h)
        check(pcm["nonzero"] > 0 and fresh is not None and fresh["owner"] == 71
              and fresh["event_id"] == live["event_id"]+1
              and fresh["panic_serial"] == quiet["panic_serial"]
              and fresh["event_origin"] == 0 and fresh["active_origin"] == 0
              and not fresh["muted"], "same authenticated TCP session failed restart")
        record("same TCP session restarts after native global panic", pcm)

        # Delayed native panic must not cut the restarted legacy audio, even
        # in the foreground/audio gap during a fresh native lease transition.
        check(lib.typed_end(h) == 1, "retire panic lease")
        i = lib.typed_begin()
        check(i > h and endpoint.leased_audio(i) is None, "new panic lease boundary")
        saved = panic_snapshot()
        check(lib.typed_panic(h) == 0 and panic_snapshot() == saved,
              "retired native panic altered fresh lease or legacy note")
        pcm = endpoint.pcm(1)
        fresh_i = endpoint.leased_audio(i)
        check(pcm["nonzero"] > 0 and fresh_i is not None and fresh_i["owner"] == 71
              and fresh_i["event_id"] == fresh["event_id"]
              and fresh_i["panic_serial"] == fresh["panic_serial"]
              and fresh_i["active_origin"] == 0,
              "stale native panic cut legacy audio during lease rotation")
        record("retired native panic cannot cut recovered TCP audio", pcm)
        drop()
        pcm = endpoint.pcm(4)
        terminal = endpoint.leased_audio(i)
        check(pcm["nonzero"] == 0 and terminal is not None and terminal["muted"]
              and terminal["event_id"] == fresh_i["event_id"]
              and terminal["active_origin"] == 0 and lib.typed_end(i) == 1,
              "legacy disconnect after native panic failed release")
        record("TCP disconnect after native panic recovery", pcm)

        # Direct native text-commit seam interleaved with real authenticated
        # TCP MIDI. These calls are not a new transport or wire protocol.
        check(hasattr(lib,"typed_text") == (not herald), "fixture text availability")
        if not herald:
            connect()
            j = lib.typed_begin()
            check(j > i and endpoint.pcm(1)["nonzero"] == 0, "text lease precondition")

            def submit_text(token, mode, raw, owner):
                # Explicit byte count, no terminator, temporary caller storage.
                buf = (ctypes.c_char * len(raw)).from_buffer_copy(raw)
                result = lib.typed_text(token, mode, buf, len(raw), owner)
                ctypes.memset(buf, 0, len(raw))
                return result

            batch((0xb0,18,127))
            before = panic_snapshot()
            for token,mode,raw,owner in ((i,0,b"hello",60),(j,0,b"hel\x00lo",60),
                                        (j,2,b"AA1",60)):
                check(submit_text(token,mode,raw,owner) == 0 and panic_snapshot() == before,
                      "invalid text changed mixed-route state")
            start = endpoint.state()["event_id"]
            # TCP control sets rate 200; text snapshots it before a later
            # TCP control and note. Use a vowel-led phrase for early PCM.
            check(submit_text(j,0,b"a voice",57) == 1,
                  "valid length-delimited text refused")
            check(endpoint.state()["event_id"] == start+1
                  and endpoint.receipt() == before[2], "text fabricated audio receipt")
            batch((0xb0,18,0),note(69))
            check(endpoint.state()["wr"]-endpoint.state()["rd"] == 2,
                  "mixed text and TCP FIFO")
            pcm = endpoint.pcm(1)
            r = endpoint.leased_audio(j)
            check(pcm["nonzero"] > 0 and r is not None and r["event_id"] == start+1
                  and r["owner"] == 57 and r["pitch"] == 57 and r["rate"] == 200
                  and r["event_origin"] == j and r["active_origin"] == j
                  and r["pending"] == 1, "text admission snapshot lost across TCP control")
            record("native text captures TCP controls before subsequent legacy note", pcm)
            pcm = endpoint.pcm(1)
            r = endpoint.leased_audio(j)
            check(pcm["nonzero"] > 0 and r is not None and r["event_id"] == start+2
                  and r["owner"] == 69 and r["rate"] == 50
                  and r["event_origin"] == 0 and r["active_origin"] == 0,
                  "TCP note did not follow native text")
            record("legacy TCP note follows native text in FIFO", pcm)
            check(submit_text(j,1,b"AA1 IY2 UW1",74) == 1, "phoneme commit refused")
            pcm = endpoint.pcm(1)
            r = endpoint.leased_audio(j)
            check(pcm["nonzero"] > 0 and r is not None and r["owner"] == 74
                  and r["pitch"] == 74 and r["event_origin"] == j
                  and r["active_origin"] == j, "native phoneme commit did not produce PCM")
            record("native phoneme commit after TCP note", pcm)
            drop()
            pcm = endpoint.pcm(4)
            # TCP owned a note; disconnect must globally panic, even though
            # the native phoneme event is the currently sounding owner.
            r = endpoint.leased_audio(j)
            check(pcm["nonzero"] == 0 and r is not None and r["muted"]
                  and r["active_origin"] == 0, "text exchange disconnect not silent")
            check(lib.typed_end(j) == 1, "text lease retirement")
            before = panic_snapshot()
            check(submit_text(j,0,b"hello",60) == 0 and panic_snapshot() == before,
                  "retired text lease changed state")
            record("text exchange disconnect and retired lease refusal", pcm)

            # Exercise staged native text against real authenticated TCP MIDI,
            # not a wire codec or new profile. Staging does not reserve FIFO
            # space; commit samples the controls then in force.
            connect()
            k = lib.typed_begin()
            check(k > j and endpoint.pcm(1)["nonzero"] == 0, "staging lease precondition")

            def chunk(token, mode, offset, raw):
                buf = (ctypes.c_char * len(raw)).from_buffer_copy(raw)
                result = lib.typed_chunk(token, mode, offset, buf, len(raw))
                ctypes.memset(buf, 0, len(raw))
                return result

            saved = panic_snapshot()
            check(chunk(k,1,0,b"AA1 ") == 1 and panic_snapshot() == saved,
                  "first chunk published a command or event")
            batch((0xb0,18,127),note(60),note(61),note(62),note(63))
            full = endpoint.state()
            check(full["wr"]-full["rd"] == 4, "TCP notes did not fill staging FIFO")
            saved = panic_snapshot()
            for token, mode, offset, raw in ((j,1,4,b"IY2"),(k,0,4,b"IY2"),
                                             (k,1,5,b"IY2"),(k,1,0,b"A\x00")):
                check(chunk(token,mode,offset,raw) == 0 and panic_snapshot() == saved,
                      "invalid staged chunk changed mixed-route state")
            check(chunk(k,1,4,b"IY2 UW1") == 1 and panic_snapshot() == saved,
                  "valid continuation published a command or event")
            for token, mode, total, owner in ((j,1,11,74),(k,0,11,74),
                                              (k,1,10,74),(k,1,11,85)):
                check(lib.typed_commit(token,mode,total,owner) == 0 and panic_snapshot() == saved,
                      "invalid staged commit touched full FIFO")
            check(lib.typed_commit(k,1,11,74) == 3, "valid staged commit not BUSY")
            busy = panic_snapshot()
            check(busy[0] == dict(full,overflow=full["overflow"]+1) and busy[1:] == saved[1:],
                  "staged BUSY changed more than overflow accounting")
            pcm = endpoint.pcm(1)
            r = endpoint.leased_audio(k)
            check(pcm["nonzero"] > 0 and r is not None and r["owner"] == 60
                  and r["event_origin"] == 0 and r["pending"] == 3,
                  "first TCP note did not free staged commit capacity")
            record("staged commit BUSY behind four actual TCP notes", pcm)

            # Retry the exact same staged bytes after changing a TCP control.
            # No retransmission is needed. Later queued notes precede the
            # newly admitted staged event.
            batch((0xb0,18,0))
            start = endpoint.state()["event_id"]
            before = endpoint.receipt()
            check(lib.typed_commit(k,1,11,74) == 1 and endpoint.receipt() == before
                  and endpoint.state()["event_id"] == start+1
                  and endpoint.state()["wr"]-endpoint.state()["rd"] == 4,
                  "staged retry did not admit exactly one event")
            saved = panic_snapshot()
            check(lib.typed_commit(k,1,11,74) == 0 and panic_snapshot() == saved,
                  "successful staged commit replayed")
            for expected_owner in (61,62,63,74):
                pcm = endpoint.pcm(1)
                r = endpoint.leased_audio(k)
                origin = k if expected_owner == 74 else 0
                check(pcm["nonzero"] > 0 and r is not None and r["owner"] == expected_owner
                      and r["event_origin"] == origin and r["active_origin"] == origin,
                      "staged retry disrupted mixed FIFO ordering")
                if expected_owner == 74:
                    check(r["event_id"] == start+1 and r["pitch"] == 74 and r["rate"] == 50
                          and r["pending"] == 0, "staged commit lost retry-time controls")
                record("staged retry FIFO owner "+str(expected_owner), pcm)

            # Existing note-less TextCommit binding: BUSY does not latch
            # pitch; an explicit retry samples current desired controls.
            # Real TCP CC22 changes pitch independently of queued note owners.
            batch((0xb0,22,0),note(64),note(65),note(66),note(67))
            check(chunk(k,1,0,b"AA1 IY2") == 1, "note-less stage refused")
            saved = panic_snapshot()
            full = endpoint.state()
            check(full["wr"]-full["rd"] == 4, "note-less FIFO not full")
            for lease, mode, length in ((j,1,7),(k,0,7),(k,1,6)):
                check(lib.typed_commit_current(lease,mode,length) == 0
                      and panic_snapshot() == saved, "malformed note-less commit changed state")
            check(lib.typed_commit_current(k,1,7) == 3, "note-less commit not BUSY")
            busy = panic_snapshot()
            check(busy[0] == dict(full,overflow=full["overflow"]+1) and busy[1:] == saved[1:],
                  "note-less BUSY changed more than overflow accounting")
            pcm = endpoint.pcm(1)
            r = endpoint.leased_audio(k)
            check(pcm["nonzero"] > 0 and r is not None and r["owner"] == 64
                  and r["event_origin"] == 0 and r["pending"] == 3,
                  "note-less BUSY disturbed TCP queue")
            record("note-less BUSY leaves first TCP note intact", pcm)
            batch((0xb0,22,127),(0xb0,18,127))
            before = endpoint.receipt()
            start = endpoint.state()["event_id"]
            check(lib.typed_commit_current(k,1,7) == 1 and endpoint.receipt() == before
                  and endpoint.state()["event_id"] == start+1
                  and endpoint.state()["wr"]-endpoint.state()["rd"] == 4,
                  "note-less retry did not admit one event")
            saved = panic_snapshot()
            check(lib.typed_commit_current(k,1,7) == 0 and panic_snapshot() == saved,
                  "note-less successful commit replayed")
            for expected_owner in (65,66,67,84):
                pcm = endpoint.pcm(1)
                r = endpoint.leased_audio(k)
                origin = k if expected_owner == 84 else 0
                check(pcm["nonzero"] > 0 and r is not None and r["owner"] == expected_owner
                      and r["event_origin"] == origin and r["active_origin"] == origin,
                      "note-less retry changed mixed FIFO ownership")
                if expected_owner == 84:
                    check(r["event_id"] == start+1 and r["pitch"] == 84
                          and r["rate"] == 200 and r["pending"] == 0,
                          "note-less commit latched old pitch or controls")
                record("note-less retry FIFO owner "+str(expected_owner), pcm)

            # A real bridge disconnect emits global panic while another
            # staged utterance is incomplete. It must clear staging, even
            # while the native lease remains live, and prohibit old replay.
            check(chunk(k,1,0,b"AA1 ") == 1, "second stage refused")
            drop()
            saved = panic_snapshot()
            check(chunk(k,1,4,b"IY2 UW1") == 0 and lib.typed_commit(k,1,4,74) == 0
                  and panic_snapshot() == saved, "TCP disconnect left staged bytes live")
            pcm = endpoint.pcm(4)
            r = endpoint.leased_audio(k)
            check(pcm["nonzero"] == 0 and r is not None and r["muted"]
                  and r["active_origin"] == 0, "staged route disconnect not silent")
            record("actual TCP disconnect clears partial stage before audio panic", pcm)
            check(lib.typed_end(k) == 1, "staging lease retirement")
            connect()
            m = lib.typed_begin()
            check(m > k and endpoint.pcm(1)["nonzero"] == 0, "fresh staging lease")
            saved = panic_snapshot()
            check(chunk(k,1,0,b"AA1") == 0 and lib.typed_commit(k,1,3,74) == 0
                  and chunk(m,1,4,b"IY2") == 0 and panic_snapshot() == saved,
                  "retired or missing staged generation admitted")
            check(chunk(m,1,0,b"AA1 IY2") == 1 and lib.typed_commit(m,1,7,72) == 1,
                  "fresh stage after TCP reconnect refused")
            pcm = endpoint.pcm(1)
            r = endpoint.leased_audio(m)
            check(pcm["nonzero"] > 0 and r is not None and r["owner"] == 72
                  and r["event_origin"] == m and r["active_origin"] == m,
                  "fresh stage after TCP reconnect did not sound")
            record("fresh staged speech after TCP reconnect", pcm)
            # No TCP note is needed in the fresh session: explicitly retire
            # the native origin and observe its release at the audio boundary.
            check(lib.typed_end(m) == 1, "fresh staging lease retirement")
            pcm = endpoint.pcm(4)
            check(pcm["nonzero"] == 0 and endpoint.receipt()["active_origin"] == 0,
                  "native origin retirement failed staged speech release")
            record("staged speech retired without requiring TCP note ownership", pcm)
            drop()

        # Herald length-delimited policy is a separate native seam, not a
        # TCP opcode. Interleave it with actual authenticated legacy MIDI.
        check(hasattr(lib,"typed_policy") == herald, "fixture policy availability")
        if herald:
            connect()
            j = lib.typed_begin()
            check(j > i and endpoint.pcm(1)["nonzero"] == 0, "policy lease precondition")

            def submit_policy(token, revision, mode, raw, style=0, pitch=62, rate=125, owner=64):
                buf = (ctypes.c_char * len(raw)).from_buffer_copy(raw) if raw else None
                result = lib.typed_policy(token, revision, style, pitch, rate, owner,
                                          mode, buf, len(raw))
                if buf is not None:
                    ctypes.memset(buf, 0, len(raw))
                return result

            batch((0xb0,18,127))
            before = panic_snapshot()
            for token,mode,raw in ((i,1,b"$s $e"),(j,1,b"$q"),(j,1,b"$"),
                                   (j,1,b"A\x00A"),(j,2,b"ZZZ"),(j,0,b"A")):
                check(submit_policy(token,16700,mode,raw) == 0 and panic_snapshot() == before,
                      "invalid policy changed mixed-route state")
            start = endpoint.state()["event_id"]
            # Queue a custom phoneme policy with independent pitch and owner;
            # subsequent legacy CC/note must not rewrite that queued plan.
            check(submit_policy(j,16700,2,b"AA1 IY2 UW1",pitch=62,rate=125,owner=64) == 1,
                  "valid Herald phoneme policy refused")
            check(endpoint.leased_canonical(j,1)["revision"] == 16700
                  and endpoint.receipt() == before[2], "policy fabricated audio receipt")
            batch((0xb0,18,0),note(71))
            check(endpoint.state()["wr"]-endpoint.state()["rd"] == 2,
                  "mixed policy and TCP FIFO")
            pcm = endpoint.pcm(1)
            r = endpoint.leased_audio(j)
            check(pcm["nonzero"] > 0 and r is not None and r["event_id"] == start+1
                  and r["revision"] == 16700 and r["owner"] == 64
                  and r["pitch"] == 62 and r["rate"] == 125
                  and r["event_origin"] == j and r["active_origin"] == j
                  and r["pending"] == 1, "policy snapshot lost across TCP control")
            record("Herald native phoneme policy survives later TCP control", pcm)
            pcm = endpoint.pcm(4)
            r = endpoint.leased_audio(j)
            check(pcm["nonzero"] > 0 and r is not None and r["event_id"] == start+2
                  and r["owner"] == 71 and r["rate"] == 50
                  and r["event_origin"] == 0, "legacy TCP note did not follow policy")
            record("legacy TCP note follows Herald policy in FIFO", pcm)
            check(submit_policy(j,16701,1,b"$s $e") == 1, "valid Herald rule policy refused")
            pcm = endpoint.pcm(4)
            r = endpoint.leased_audio(j)
            check(pcm["nonzero"] > 0 and r is not None and r["revision"] == 16701
                  and r["owner"] == 64 and r["event_origin"] == j,
                  "Herald rule policy did not produce owned PCM")
            record("native Herald rule policy after TCP note", pcm)
            drop()
            pcm = endpoint.pcm(4)
            r = endpoint.leased_audio(j)
            check(pcm["nonzero"] == 0 and r is not None and r["muted"]
                  and r["active_origin"] == 0, "policy exchange disconnect not silent")
            check(lib.typed_end(j) == 1, "policy lease retirement")
            before = panic_snapshot()
            check(submit_policy(j,16702,1,b"$s $e") == 0 and panic_snapshot() == before,
                  "retired policy lease changed state")
            record("Herald policy disconnect and retired lease refusal", pcm)

        # Bind the actual new shared CY1 decoder to native generation acquire,
        # retirement and panic, while leaving all musical payloads native/TCP.
        # The existing profile identity is a test envelope ONLY. No state read
        # callback or registered population profile is supplied.
        connect()
        lib.lifecycle_init.argtypes = []
        lib.lifecycle_init.restype = ctypes.c_int
        lib.lifecycle_receive.argtypes = [ctypes.c_void_p,ctypes.c_size_t,ctypes.c_uint32]
        lib.lifecycle_receive.restype = ctypes.c_int
        lib.lifecycle_tick.argtypes = [ctypes.c_uint32]
        lib.lifecycle_tick.restype = None
        lib.lifecycle_disconnect.argtypes = []
        lib.lifecycle_disconnect.restype = None
        lib.lifecycle_snapshot.argtypes = [ctypes.POINTER(ctypes.c_uint32)]
        lib.lifecycle_snapshot.restype = None

        def lifecycle_state():
            v = (ctypes.c_uint32 * 7)()
            lib.lifecycle_snapshot(v)
            return tuple(v)

        def cy(op, wire, seq, now, payload=()):
            raw = bytes([0xf0,0x7d,ord("C"),ord("Y"),1,0,op]
                        + [(wire >> (7*x)) & 127 for x in range(4)]
                        + [seq & 127,(seq >> 7) & 127,len(payload)]
                        + list(payload) + [0xf7])
            return lib.lifecycle_receive(raw,len(raw),now)

        check(lib.lifecycle_init() == 1, "test lifecycle init")
        blocker = lib.typed_begin()
        check(blocker and cy(1,101,0,10,(2,)) == 103
              and lifecycle_state() == (0,0,0,0,0,0,0),
              "discovery must refuse an occupied native lease")
        check(lib.typed_end(blocker) == 1, "retire external blocker")
        check(cy(1,101,0,20,(99,)) == 104 and lifecycle_state()[4] == 0,
              "mismatched profile acquired native lease")
        check(cy(1,101,0,100,(2,)) == 2, "identity after actual native acquire")
        generation = lifecycle_state()[0]
        check(generation > blocker and generation != 101
              and endpoint.leased_audio(generation) is None,
              "wire session must not be native generation or fabricate receipt")
        check(cy(1,101,0,1200,(2,)) == 2
              and lifecycle_state() == (generation,101,100,0,1,0,0),
              "duplicate discovery reacquired or renewed lease")
        check(lib.typed_submit(generation,17000) == 1, "lifecycle-owned native speech")
        pcm = endpoint.pcm(1)
        r = endpoint.leased_audio(generation)
        check(pcm["nonzero"] > 0 and r is not None and r["active_origin"] == generation,
              "lifecycle lease did not own actual PCM")
        record("CY1 test envelope acquires native speech ownership", pcm)
        check(cy(3,101,1,1201) == 0 and lifecycle_state()[3] == 1,
              "accepted GET_STATE did not queue pending reply")
        lib.lifecycle_tick(2700)
        check(lifecycle_state()[0] == generation, "early expiry")
        lib.lifecycle_tick(2701)
        lib.lifecycle_disconnect()
        check(lifecycle_state() == (0,0,1201,0,1,1,1)
              and endpoint.leased_audio(generation) is None,
              "expiry failed single retirement or pending reply discard")
        pcm = endpoint.pcm(4)
        check(pcm["nonzero"] == 0 and endpoint.receipt()["active_origin"] == 0,
              "expiry did not retire native speech")
        record("CY1 expiry retires native speech and pending reply", pcm)

        check(cy(1,102,0,2800,(2,)) == 2, "fresh lifecycle discovery")
        fresh_generation = lifecycle_state()[0]
        check(fresh_generation > generation and endpoint.leased_audio(fresh_generation) is None,
              "fresh wire session did not rotate native lease")
        # A distinct real TCP note remains standalone origin zero.
        batch(note(68))
        pcm = endpoint.pcm(1)
        r = endpoint.leased_audio(fresh_generation)
        check(pcm["nonzero"] > 0 and r is not None and r["active_origin"] == 0
              and r["owner"] == 68, "TCP standalone note under lifecycle lease")
        historical = endpoint.receipt()
        before = panic_snapshot()
        check(cy(8,101,2,2801) == 103 and panic_snapshot() == before
              and lib.typed_panic(generation) == 0 and panic_snapshot() == before,
              "stale wire/native panic changed fresh standalone audio")
        lib.lifecycle_disconnect()
        lib.lifecycle_disconnect()
        pcm = endpoint.pcm(1)
        r = endpoint.receipt()
        check(pcm["nonzero"] > 0 and r["active_origin"] == 0
              and r["event_id"] == historical["event_id"]
              and r["panic_serial"] == historical["panic_serial"]
              and lifecycle_state()[4:6] == (2,2),
              "opt-in disconnect globally cut unrelated TCP audio")
        record("CY1 disconnect preserves independent TCP speech", pcm)

        check(cy(1,103,0,3000,(2,)) == 2, "third lifecycle discovery")
        third = lifecycle_state()[0]
        check(third > fresh_generation and cy(8,103,1,3001) == 0,
              "explicit CY1 panic not admitted")
        pcm = endpoint.pcm(4)
        r = endpoint.leased_audio(third)
        check(pcm["nonzero"] == 0 and r is not None and r["muted"]
              and lifecycle_state()[0] == third and lifecycle_state()[5] == 2,
              "explicit panic must silence without retiring lease")
        record("explicit CY1 panic is global but retains native lease", pcm)
        lib.lifecycle_disconnect()
        check(lifecycle_state()[4:6] == (3,3) and endpoint.leased_audio(third) is None,
              "final lifecycle retirement")

        # Receive-before-tick regression: a delayed foreground loop cannot
        # turn an expired wire panic into a global cutoff of standalone TCP
        # audio. Exercise both ordinary and uint32-wrapped deadlines.
        for index, start in enumerate((4000, 0xffffff00)):
            wire = 104 + index * 2
            clock = lambda offset: (start + offset) & 0xffffffff
            check(cy(1,wire,0,clock(0),(2,)) == 2, "deadline discovery")
            token = lifecycle_state()[0]
            check(token > third, "deadline native generation")
            # Herald intentionally suppresses identical canonical signals:
            # change certainty from the last source-0 event before note 68.
            previous = endpoint.canonical(0)
            if herald:
                check(previous is not None, "missing earlier TCP canonical event")
                batch((0xb0,22,(previous["certainty"] + 1) % 4))
            batch(note(68))
            pcm = endpoint.pcm(1)
            live = endpoint.leased_audio(token)
            check(pcm["nonzero"] > 0 and live is not None
                  and live["active_origin"] == 0 and live["owner"] == 68,
                  "deadline standalone TCP audio absent")
            check(cy(3,wire,1,clock(1)) == 0 and lifecycle_state()[3] == 1,
                  "deadline pending state request")
            check(cy(1,wire,0,clock(1500),(2,)) == 2
                  and lifecycle_state()[:4] == (token,wire,clock(1),1),
                  "duplicate discovery at deadline minus one renewed lease")
            before = endpoint.state()
            check(cy(8,wire,2,clock(1501)) == 103,
                  "expired wire panic admitted before foreground tick")
            check(lifecycle_state() == (0,0,clock(1),0,4+index*2,4+index*2,2+index)
                  and endpoint.leased_audio(token) is None
                  and endpoint.state()["serial"] == before["serial"]
                  and endpoint.state()["cutoff"] == before["cutoff"],
                  "deadline retirement/pending reply/global cutoff")
            pcm = endpoint.pcm(1)
            current = endpoint.receipt()
            check(pcm["nonzero"] > 0 and current is not None
                  and current["active_origin"] == 0 and current["owner"] == 68
                  and current["event_id"] == live["event_id"]
                  and current["panic_serial"] == live["panic_serial"],
                  "expired CY1 panic interrupted actual standalone TCP PCM")
            record("late CY1 panic preserves TCP speech at " +
                   ("wrapped" if index else "ordinary") + " deadline", pcm)
            check(cy(1,wire+1,0,clock(1502),(2,)) == 2,
                  "fresh discovery after receive-driven expiry")
            fresh = lifecycle_state()[0]
            check(fresh > token and endpoint.leased_audio(fresh) is None,
                  "fresh generation reused retired receipt")
            saved = panic_snapshot()
            check(cy(8,wire,3,clock(1503)) == 103 and panic_snapshot() == saved,
                  "retired wire panic disturbed fresh generation")
            lib.lifecycle_disconnect()
            lib.lifecycle_tick(clock(5000))
            check(lifecycle_state()[4:6] == (5+index*2,5+index*2),
                  "deadline close repeated")
        drop()

        # Paired candidate MIDI7 scalar ingress: real authenticated TCP CC
        # versus direct lease-checked native selector, not registered CY1 IDs.
        connect()
        lib.typed_parameter7.argtypes = [ctypes.c_uint32, ctypes.c_uint, ctypes.c_uint]
        lib.typed_parameter7.restype = ctypes.c_int
        lib.typed_parameter_exact.argtypes = lib.typed_parameter7.argtypes
        lib.typed_parameter_exact.restype = ctypes.c_int
        token = lib.typed_begin()
        check(token and endpoint.pcm(1)["nonzero"] == 0, "scalar muted lease")
        fields = ("identity", "formant", "rate", "breath", "effort", "roughness", "pitch")
        values = (0,1,63,64,126,127)
        parity = []
        for selector, field in enumerate(fields):
            if herald and field == "pitch":
                continue  # Herald CC22 controls certainty, NOT pitch.
            for v in values:
                expected = 50 + v*150//127 if field == "rate" else (
                    36 + v*48//127 if field == "pitch" else v*2)
                before = endpoint.receipt()
                batch((0xb0,16+selector,v))
                check(endpoint.receipt() == before, "TCP scalar fabricated applied state")
                check(endpoint.pcm(1)["nonzero"] == 0, "TCP scalar unmuted speech")
                tcp = endpoint.leased_audio(token)
                check(tcp is not None and tcp[field] == expected and tcp["muted"],
                      "TCP scalar disagrees with legacy mapping: "+field)
                # Deliberately change the value first so a no-op native binding
                # cannot pass merely because the TCP route set the same value.
                # Adjacent MIDI7 positions can quantize to the same native
                # pitch. Choose the opposite *native* endpoint, not merely a
                # different wire value; retain the no-op detection assertion.
                minimum = 50 if field == "rate" else 36 if field == "pitch" else 0
                alternate_v = 127 if expected == minimum else 0
                check(lib.typed_parameter7(token,selector,alternate_v) == 1,
                      "native alternate scalar refused")
                check(endpoint.pcm(1)["nonzero"] == 0, "alternate scalar unmuted")
                alternate = endpoint.leased_audio(token)
                check(alternate is not None and alternate[field] != expected,
                      "alternate scalar did not change applied field")
                check(lib.typed_parameter7(token,selector,v) == 1
                      and endpoint.leased_audio(token) == alternate,
                      "native scalar refused or fabricated readback")
                pcm = endpoint.pcm(1)
                native = endpoint.leased_audio(token)
                check(pcm["nonzero"] == 0 and native is not None and native["muted"]
                      and all(native[f] == tcp[f] for f in fields)
                      and native["event_id"] == tcp["event_id"]
                      and native["panic_serial"] == tcp["panic_serial"],
                      "native/TCP scalar parity or historical receipt: "+field)
                parity.append({"field":field,"midi7":v,"native":native[field]})
        record("paired TCP/native scalar boundary parity remains muted", pcm)

        # Preserve exact native byte precision; a 7-bit max must read 254,
        # not 255 or a quantized echo. Test both domains on both instruments.
        for selector in (0,1,3,4,5):
            field = fields[selector]
            check(lib.typed_parameter_exact(token,selector,255) == 1, "exact byte refused")
            check(endpoint.pcm(1)["nonzero"] == 0
                  and endpoint.leased_audio(token)[field] == 255, "exact byte lost")
            check(lib.typed_parameter7(token,selector,127) == 1, "7-bit byte max refused")
            pcm = endpoint.pcm(1)
            check(pcm["nonzero"] == 0 and endpoint.leased_audio(token)[field] == 254,
                  "7-bit max masquerades as exact 255")
        record("native exact byte precision and MIDI7 maximum remain distinct", pcm)

        if herald:
            lib.legacy_certainty.argtypes = []
            lib.legacy_certainty.restype = ctypes.c_uint
            check(lib.typed_parameter7(token,6,127) == 1, "Herald native pitch refused")
            check(endpoint.pcm(1)["nonzero"] == 0 and endpoint.leased_audio(token)["pitch"] == 84,
                  "Herald native pitch not applied")
            for v in (0,1,2,3,127):
                batch((0xb0,22,v))
                pcm = endpoint.pcm(1)
                check(pcm["nonzero"] == 0 and lib.legacy_certainty() == v%4
                      and endpoint.leased_audio(token)["pitch"] == 84,
                      "Herald CC22 certainty aliased native pitch")
            record("Herald legacy certainty independent of native pitch", pcm)

        saved = panic_snapshot()
        for lease, selector, value in ((0,0,64),(third,0,64),(token,7,64),
                                        (token,0,128),(token,2,65535),(token,6,0xffffffff)):
            check(lib.typed_parameter7(lease,selector,value) == 0 and panic_snapshot() == saved,
                  "invalid scalar changed state")
        pcm = endpoint.pcm(1)
        check(pcm["nonzero"] == 0 and endpoint.leased_audio(token) == saved[2],
              "invalid scalar modified applied controls")
        record("invalid scalar preserves muted audio and historical state", pcm)

        # The native scalar route must also act on live TCP-owned audio,
        # without transferring note ownership or admitting a new event.
        if herald:
            previous = endpoint.canonical(0)
            check(previous is not None, "missing TCP canonical history")
            batch((0xb0,22,(previous["certainty"]+1)%4))
        batch((0xb0,18,64),note(68))
        pcm = endpoint.pcm(1)
        live = endpoint.leased_audio(token)
        check(pcm["nonzero"] > 0 and live is not None and live["active_origin"] == 0
              and live["owner"] == 68 and not live["muted"], "scalar live TCP precondition")
        check(lib.typed_parameter7(token,2,0) == 1 and endpoint.leased_audio(token) == live,
              "live scalar admission or premature readback")
        pcm = endpoint.pcm(1)
        applied = endpoint.leased_audio(token)
        check(pcm["nonzero"] > 0 and applied is not None and applied["rate"] == 50
              and applied["event_id"] == live["event_id"] and applied["active_origin"] == 0
              and applied["owner"] == 68 and applied["panic_serial"] == live["panic_serial"],
              "native rate update disrupted TCP speech ownership")
        record("native scalar applies to live independent TCP speech", pcm)
        drop()
        pcm = endpoint.pcm(4)
        check(pcm["nonzero"] == 0 and lib.typed_end(token) == 1, "scalar teardown")
        saved = panic_snapshot()
        check(lib.typed_parameter7(token,2,127) == 0 and panic_snapshot() == saved,
              "retired scalar lease accepted")
        record("scalar disconnect silence and retired lease refusal", pcm)

        # Actual C++ controller helper versus exact target C scalar seam.
        lib.wire_scalar.argtypes = [ctypes.c_uint,ctypes.c_uint,ctypes.POINTER(ctypes.c_uint)]
        lib.wire_scalar.restype = ctypes.c_int
        for selector in range(7):
            for value in range(128):
                actual, display = ctypes.c_uint(999), ctypes.c_uint(999)
                check(lib.wire_scalar(selector,value,ctypes.byref(actual)) == 1
                      and controller.controller_scalar(selector,value,ctypes.byref(display)) == 1
                      and actual.value == display.value, "controller scalar mapping disagrees with target")
        for selector,value in ((7,0),(0,128)):
            actual, display = ctypes.c_uint(999), ctypes.c_uint(999)
            check(lib.wire_scalar(selector,value,ctypes.byref(actual)) == 0
                  and controller.controller_scalar(selector,value,ctypes.byref(display)) == 0
                  and actual.value == display.value == 999, "invalid scalar changed output")

        if herald:
            # Candidate payload pairing, not a registered opcode/USB route.
            lib.wire_submit.argtypes = [ctypes.c_uint32,ctypes.c_void_p,ctypes.c_size_t]
            lib.wire_submit.restype = ctypes.c_int
            lib.wire_canonical.argtypes = [ctypes.c_uint32,ctypes.c_uint,ctypes.c_void_p]
            lib.wire_canonical.restype = ctypes.c_int
            connect()
            lease = lib.typed_begin()
            check(lease != 0, "payload lease acquisition")
            # The cumulative TCP campaign has already touched all four
            # sources. Select one whose canonical revision can still advance
            # to the test boundary; do not reset the actual planner.
            prior = [endpoint.canonical(i) for i in range(4)]
            src = next((i for i,v in enumerate(prior) if v is None or v["revision"] < 16384),None)
            check(src is not None, "payload witness needs a nonterminal canonical source")
            reply = (ctypes.c_uint8*12)()
            decoded = (ctypes.c_uint32*8)(*[999]*8)
            check(controller.controller_canonical(reply,0,src,decoded) == 0
                  and list(decoded) == [999]*8, "unseen canonical misrepresented")
            n = lib.wire_canonical(lease,src,reply)
            if prior[src] is None:
                check(n == 0, "unseen target source returned data")
            else:
                check(n == 12 and controller.controller_canonical(reply,n,src,decoded) == 1
                      and list(decoded) == [prior[src][k] for k in CANONICAL_KEYS],
                      "existing target canonical observation changed")
            request = (ctypes.c_uint8*16)()
            def encode(kind,rev,ref):
                check(controller.controller_default(src,kind,rev,ref,4,84,200,36,request) == 1,
                      "controller payload encode")
            def observe(rev,ref,kind):
                check(lib.wire_canonical(lease,src,reply) == 12
                      and controller.controller_canonical(reply,12,src,decoded) == 1,
                      "actual canonical reply decode")
                check(list(decoded) == [1,1,src,kind,2,1,rev,ref], "canonical exact fields")
                check(controller.controller_canonical(reply,12,(src+1)%4,decoded) == -1
                      and list(decoded) == [1,1,src,kind,2,1,rev,ref], "wrong source reply accepted")
            encode(2,16384,0)
            before = endpoint.receipt()
            check(lib.wire_submit(lease,request,16) == 1, "controller conflict admission")
            observe(16384,0,2)
            check(endpoint.receipt() == before, "canonical observation confused with applied audio")
            pcm = endpoint.pcm(1)
            applied = endpoint.leased_audio(lease)
            check(pcm["nonzero"] > 0 and applied["revision"] == 16384
                  and applied["owner"] == 36 and applied["pitch"] == 84
                  and applied["rate"] == 200, "controller payload actual PCM/ownership")
            record("controller default payload to real Herald core and exact canonical response",pcm)
            saved = panic_snapshot()
            for index in range(16):
                old=request[index]
                request[index]=255
                check(lib.wire_submit(lease,request,16) == 0 and panic_snapshot() == saved,
                      "malformed controller payload changed target state")
                request[index]=old
            old=reply[7]
            reply[7]=4
            check(controller.controller_canonical(reply,12,src,decoded) == -1
                  and list(decoded) == [1,1,src,2,2,1,16384,0], "malformed reply mutated display")
            reply[7]=old
            check(lib.typed_panic(lease) == 1 and endpoint.pcm(4)["nonzero"] == 0,
                  "payload panic failed")
            batch((0xb0,18,0))
            encode(3,65535,16384)
            check(lib.wire_submit(lease,request,16) == 1, "terminal ACK admission")
            observe(65535,16384,3)
            pcm=endpoint.pcm(1)
            applied=endpoint.leased_audio(lease)
            check(pcm["nonzero"] > 0 and applied["revision"] == 65535
                  and applied["reference"] == 16384 and applied["rate"] == 200
                  and applied["pitch"] == 84 and applied["owner"] == 36,
                  "terminal ACK lost full width or policy")
            record("controller terminal ACK retains reference and audio-owned identity",pcm)
            saved=panic_snapshot()
            check(lib.wire_submit(lease,request,16) == 0 and panic_snapshot() == saved,
                  "terminal replay mutated target")
            # This socket carries CC only, not ownership of the direct typed
            # lease. Its loss must preserve independently admitted speech.
            before_sent=len(endpoint.sent)
            drop()
            check(len(endpoint.sent) == before_sent, "payload CC-only drop emitted panic")
            pcm=endpoint.pcm(1)
            live=endpoint.leased_audio(lease)
            check(pcm["nonzero"] > 0 and live is not None
                  and live["active_origin"] == lease and live["event_origin"] == lease
                  and live["event_id"] == applied["event_id"]
                  and live["panic_serial"] == applied["panic_serial"],
                  "payload CC-only drop disturbed independent speech")
            record("controller payload survives independent CC-only disconnect",pcm)
            check(lib.typed_end(lease) == 1 and lib.typed_end(lease) == 0,
                  "payload native lease retirement exactly once")
            pcm=endpoint.pcm(4)
            retired=endpoint.receipt()
            check(pcm["nonzero"] == 0 and retired["active_origin"] == 0
                  and retired["active"] == 0 and retired["event_origin"] == lease
                  and retired["event_id"] == live["event_id"],
                  "payload native retirement silence and historical ownership")
            saved=panic_snapshot()
            check(lib.wire_submit(lease,request,16) == 0
                  and lib.wire_canonical(lease,src,reply) == -1
                  and endpoint.leased_audio(lease) is None
                  and panic_snapshot() == saved, "retired payload lease")
            record("controller payload retirement silence and retired read refusal",pcm)

        return {"scalar_parity":parity,"instrument":"semantic_herald" if herald else "chimeravox",
                "cases":results,"forwarded":len(endpoint.sent)}
    finally:
        if sock is not None:
            sock.close()
        server.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--cc", default="gcc")
    args = parser.parse_args()
    source = args.source.resolve()
    for root, pins in ((ROOT,PINS),(source,TARGET)):
        for path, expected in pins.items():
            check(blob((root/path).read_bytes()) == expected, "changed source: "+path)
    data = (source/"instruments/tts_population/fm1_app.h").read_bytes()
    start = data.index(b"enum { CAP=4 };")
    end = data.index(b"static unsigned adjust",start)
    begin = data.index(b"        while(midi_get(&st,&d1,&d2)){")
    finish = data.index(b"\n        }",begin) + len(b"\n        }\n")
    with tempfile.TemporaryDirectory() as name:
        d = Path(name)
        (d/"adapter.inc").write_bytes(data[start:end])
        (d/"ingress.inc").write_bytes(data[begin:finish])
        (d/"driver.c").write_text(DRIVER,encoding="utf-8")
        controller_path = d/"controller.so"
        cxx = {"gcc":"g++","clang":"clang++"}.get(args.cc)
        check(cxx is not None, "paired controller compiler must be gcc or clang")
        subprocess.run([cxx,"-std=c++17","-O2","-Wall","-Wextra","-Wpedantic","-Werror",
                        "-shared","-fPIC","-fsanitize=undefined","-fsanitize-undefined-trap-on-error",
                        "-I"+str(ROOT/"include"),str(ROOT/"tools/population_payload_driver.cpp"),
                        "-o",str(controller_path)],check=True)
        controller = ctypes.CDLL(str(controller_path))
        controller.controller_scalar.argtypes = [ctypes.c_uint,ctypes.c_uint,ctypes.POINTER(ctypes.c_uint)]
        controller.controller_scalar.restype = ctypes.c_int
        controller.controller_default.argtypes = [ctypes.c_uint]*8+[ctypes.c_void_p]
        controller.controller_default.restype = ctypes.c_int
        controller.controller_canonical.argtypes = [ctypes.c_void_p,ctypes.c_size_t,ctypes.c_uint,
                                                    ctypes.POINTER(ctypes.c_uint32)]
        controller.controller_canonical.restype = ctypes.c_int
        results = []
        for herald in (False,True):
            library = d/("herald.so" if herald else "chimera.so")
            subprocess.run([args.cc,"-std=c11","-O2","-Wall","-Wextra","-Werror","-shared","-fPIC",
                            "-fsanitize=undefined","-fsanitize-undefined-trap-on-error",
                            *(["-DPOP_HERALD"] if herald else []),
                            "-I"+str(source/"platform/companion"),"-I"+str(source/"platform/emulator"),
                            str(d/"driver.c"),str(source/"instruments/voxform/voxform.c"),
                            str(source/"instruments/tts_population/population.c"),
                            str(source/"platform/companion/cyd_endpoint.c"),"-o",str(library)],check=True)
            results.append(exercise(AudioEndpoint(library),herald,controller))
        check(results[0]["cases"][0]["pcm"]["sha256"] != results[1]["cases"][0]["pcm"]["sha256"],
              "instrument audio alias")
        print(json.dumps({"target_revision":REV,"target_blobs":TARGET,"bridge_blobs":PINS,
                          "scope":"localhost TCP legacy MIDI plus direct native typed/read lease fixture and actual CY1 test-only lifecycle envelope; actual foreground/FIFO/PCM plus candidate C++ payload to C decoder and canonical reply; no registered population profile/USB/UI/ISR",
                          "results":results},sort_keys=True,indent=2))


if __name__ == "__main__":
    main()
