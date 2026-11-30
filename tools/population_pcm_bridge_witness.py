"""Real TCP bridge + exact #58 standalone foreground/FIFO/audio on a native host.
No USB, UI, registered profiles, CY1, target timing or independent QA claim.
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

from population_bridge_witness import ROOT, PINS, blob, check, Endpoint
from bridge.server import BridgeServer
from bridge.protocol import encode_frame

TARGET = {
    "instruments/voxform/voxform.c": "5733f00a82d889d63d409c43763485bfacb32fd1",
    "instruments/voxform/voxform.h": "f63cbd1df532a452e71e741f7ce8b20ba75a1d69",
    "instruments/tts_population/population.c": "648d23fd5ecfc6a2441a9db54129ced05bd4df55",
    "instruments/tts_population/population.h": "233dffb5bb70c203133a389ddfb23a9c358801df",
    "instruments/tts_population/fm1_app.h": "2c5edab03117a6a60045f0a085e4e6ca79f18fc9",
    "platform/companion/population_endpoint.h": "4c52d507ce319dd6956c33e870cb64f805ca44c7",
    "platform/emulator/rate.h": "5f568b0e76df2f1082c5b6c037617674c95c5629",
}
REV = "d8c3b070f6b19e30c7d1986d62ef0e85abfd46f7"
DRIVER = r'''
#include <stdint.h>
#include <string.h>
#include "population_endpoint.h"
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


class AudioEndpoint(Endpoint):
    detail = "native actual foreground and audio core (test only)"

    def __init__(self, library):
        super().__init__(library)
        self.lib.init.argtypes = []
        self.lib.init.restype = None
        self.lib.init()
        self.lib.render.argtypes = [ctypes.POINTER(ctypes.c_int32), ctypes.c_uint32]
        self.lib.render.restype = None

    def state(self):
        values = (ctypes.c_uint32 * len(KEYS))()
        self.lib.snapshot(values)
        return dict(zip(KEYS, values))

    def pcm(self, blocks):
        samples = []
        for _ in range(blocks):
            out = (ctypes.c_int32 * 512)()
            self.lib.render(out, 256)
            check(list(out[::2]) == list(out[1::2]), "stereo mismatch")
            samples.extend(out)
        return {"frames": blocks * 256, "nonzero": sum(v != 0 for v in samples),
                "sha256": hashlib.sha256(struct.pack("<" + "i" * len(samples), *samples)).hexdigest()}


def exercise(endpoint, herald):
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
        results.append({"case":label, "state":endpoint.state(), "pcm":pcm})

    try:
        connect()
        # Legacy metadata is test-only raw MIDI, never a new profile registration.
        batch((0xc0,4 if herald else 0),note(60),(0x80,60,64))
        check(endpoint.state()["wr"] == 1 and endpoint.state()["applied_event"] == 0,
              "foreground admission must precede audio")
        if herald:
            batch(note(60))
            s = endpoint.state()
            check(s["canonical"] == 2 and s["wr"] == 1 and s["applied_revision"] == 0,
                  "suppressed canonical revision must not create an audio receipt")
        pcm = endpoint.pcm(32)
        s = endpoint.state()
        check(pcm["nonzero"] > 64 and s["applied_event"] == 1, "first actual PCM")
        if herald:
            check(s["canonical"] == 2 and s["applied_revision"] == 1, "receipt distinction")
        record("initial audio and optional suppression", pcm)

        # Four distinct conflicts (Herald) or notes (Chimera), then one overflow.
        batch(*(note(n) for n in (68,69,70,71,72)))
        s = endpoint.state()
        check(s["wr"] == 5 and s["rd"] == 1 and s["overflow"] == 1, "full FIFO")
        if herald:
            check(s["canonical"] == 3, "busy must not advance canonical context")
        drop()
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
        record("partial FIFO disconnect / new session before audio", pcm)
        drop()
        pcm = endpoint.pcm(87)
        check(pcm["nonzero"] == 0 and endpoint.state()["applied_serial"] == 3,
              "final panic silence")
        record("final release", pcm)
        return {"instrument":"semantic_herald" if herald else "chimeravox",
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
        results = []
        for herald in (False,True):
            library = d/("herald.so" if herald else "chimera.so")
            subprocess.run([args.cc,"-std=c11","-O2","-Wall","-Wextra","-Werror","-shared","-fPIC",
                            "-fsanitize=undefined","-fsanitize-undefined-trap-on-error",
                            *(["-DPOP_HERALD"] if herald else []),
                            "-I"+str(source/"platform/companion"),"-I"+str(source/"platform/emulator"),
                            str(d/"driver.c"),str(source/"instruments/voxform/voxform.c"),
                            str(source/"instruments/tts_population/population.c"),"-o",str(library)],check=True)
            results.append(exercise(AudioEndpoint(library),herald))
        check(results[0]["cases"][0]["pcm"]["sha256"] != results[1]["cases"][0]["pcm"]["sha256"],
              "instrument audio alias")
        print(json.dumps({"target_revision":REV,"target_blobs":TARGET,"bridge_blobs":PINS,
                          "scope":"localhost TCP and actual native foreground/FIFO/PCM; no USB/CY1/UI/ISR",
                          "results":results},sort_keys=True,indent=2))


if __name__ == "__main__":
    main()
