"""Paired localhost bridge / TTS standalone-ingress witness (no CY1 admission).
Run from CYDaux root: python tools/population_bridge_witness.py PATH --cc gcc
PATH is the pinned VIBEWARE fm1_app.h or closure-059 ingress.inc. No USB/audio,
controller UI, endpoint negotiation or independent QA is exercised here.
"""
import argparse
import ctypes
import hashlib
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from bridge.server import BridgeServer  # noqa: E402
from bridge.midi_io import EndpointUnavailable  # noqa: E402
from bridge.protocol import encode_frame  # noqa: E402

PINS = {
    "bridge/server.py": "6536e977d7d0156b9def749d9de0e8c3bbdb1bbe",
    "bridge/midi_io.py": "a5d1c6427dc075c57649f6be19f7889a46e95565",
    "bridge/protocol.py": "5c12073880018b18b24484dc9b7f5a2c762c1fcc",
}
APP = "0b69dcfb5fbc305f530b1c41b09711d2089ceff4"
INGRESS = "f7c928dc89d904c920c875c0cff1954a456ebba1"
DRIVER = r'''
#include <stdint.h>
#include <string.h>
typedef struct { uint8_t pitch, rate, formant, identity, breath, effort, roughness; } CvControls;
static struct { CvControls controls; uint32_t version; } wanted;
static unsigned publications,triggers,panics,note,bank,source,kind,certainty,style,trigger_rate,trigger_identity;
enum {SH_SOURCES=4, SH_KIND_COUNT=5, SH_STYLE_COUNT=5};
static uint8_t msg[3]; static int pending;
static int midi_get(uint8_t *st,uint8_t *d1,uint8_t *d2){if(!pending)return 0;pending=0;*st=msg[0];*d1=msg[1];*d2=msg[2];return 1;}
static void trigger(unsigned n){triggers++;note=n;trigger_rate=wanted.controls.rate;trigger_identity=wanted.controls.identity;}
static void panic_now(void){panics++;}
static void publish(void){publications++;}
void input(uint8_t a,uint8_t b,uint8_t c){uint8_t st,d1,d2;msg[0]=a;msg[1]=b;msg[2]=c;pending=1;
#include "ingress.inc"
}
void snapshot(uint32_t *o){uint32_t s[]={wanted.controls.pitch,wanted.controls.rate,wanted.controls.formant,wanted.controls.identity,wanted.controls.breath,wanted.controls.effort,wanted.controls.roughness,wanted.version,publications,triggers,panics,note,bank,source,kind,certainty,style,trigger_rate,trigger_identity};memcpy(o,s,sizeof s);}
'''
KEYS = "pitch rate formant identity breath effort roughness version publications triggers panics note bank source kind certainty style trigger_rate trigger_identity".split()


def check(value, description):
    if not value:
        raise AssertionError(description)


def blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


def extract(path):
    data = path.read_bytes()
    if blob(data) == APP:
        start = data.index(b"        while(midi_get(&st,&d1,&d2)){")
        end = data.index(b"\n        }", start) + len(b"\n        }\n")
        data = data[start:end]
    check(blob(data) == INGRESS, "unrecognized target ingress source")
    return data


class Endpoint:
    """Only a callback-counting adapter to the real ingress branch, never audio."""
    connected = True
    detail = "fixture: production standalone ingress; no device readback"

    def __init__(self, library):
        self.lib = ctypes.CDLL(str(library))
        self.lib.input.argtypes = [ctypes.c_uint8] * 3
        self.lib.input.restype = None
        self.lib.snapshot.argtypes = [ctypes.POINTER(ctypes.c_uint32)]
        self.lib.snapshot.restype = None
        self.sent = []

    def tick(self, now):
        pass

    def receive(self):
        return []

    def send(self, data):
        if not self.connected:
            raise EndpointUnavailable("fixture disconnected")
        self.sent.append(tuple(data))
        check(len(data) in (2, 3), "unexpected non-basic MIDI reached fixture")
        self.lib.input(*(list(data) + [0] * (3 - len(data))))

    def state(self):
        values = (ctypes.c_uint32 * len(KEYS))()
        self.lib.snapshot(values)
        return dict(zip(KEYS, values))


def witness(endpoint, herald):
    now = [0.0]
    # Existing legacy metadata is required by BridgeServer. Test-only raw
    # MIDI path: no legacy UI is selected and neither new profile is admitted.
    server = BridgeServer(endpoint, "fixture-token", port=0, mode="midi", profile="sloop", clock=lambda: now[0])
    sock = None
    receipt = []

    def connect():
        nonlocal sock
        sock = socket.create_connection(server.address, timeout=2)
        sock.settimeout(2)
        server.step(.01)

    def batch(*frames):
        # Ping is an ordering barrier, NOT a target acknowledgement.
        sock.sendall(b"".join(encode_frame(f) for f in frames) + encode_frame({"type": "ping", "id": 7}))
        for _ in range(20):
            server.step(.01)
        data = b""
        while not data.endswith(b'"id":7}\n'):
            part = sock.recv(4096)
            check(part, "unexpected closed socket")
            data += part
            check(len(data) <= 8192, "unexpected response volume")
        return [json.loads(line) for line in data.splitlines()][:-1]

    def midi(*data):
        return {"type": "midi", "data": list(data)}

    def hello():
        check(batch({"type": "hello", "protocol": 1, "token": "fixture-token"})[0]["type"] == "hello", "hello")

    def drop():
        nonlocal sock
        sock.close()
        sock = None
        for _ in range(4):
            server.step(.01)
        check(server.client is None, "disconnect did not retire TCP session")

    try:
        connect()
        sock.sendall(encode_frame(midi(0x90, 60, 90)))
        for _ in range(6):
            server.step(.01)
        check(not endpoint.sent, "unauthenticated MIDI reached ingress")
        drop()
        receipt.append("unauthenticated refusal")
        connect()
        hello()
        for proposed in ("chimeravox-native", "semantic-herald-native", "chimeravox", "semantic_herald"):
            check(batch({"type": "profile", "id": proposed})[0]["type"] == "error", "unregistered profile admitted")
        check(not endpoint.sent, "profile metadata forwarded as MIDI")
        receipt.append("unregistered profile refusal")
        check(batch(midi(0xb0, 16, 128), midi(0xc0, 2, 0), midi(0x90, 60, True)) == [
            {"type": "error", "message": "MIDI data bytes must be 7-bit"},
            {"type": "error", "message": "Unsupported status or wrong MIDI message length"},
            {"type": "error", "message": "MIDI bytes must be integers in 0..255"}], "malformed MIDI refusal")
        check(not endpoint.sent, "malformed MIDI reached ingress")
        receipt.append("malformed MIDI refusal")
        check(not batch(*(midi(0xb0, cc, 127) for cc in range(16, 23)), midi(0xc0, 7)), "valid controls refused")
        s = endpoint.state()
        check((s["identity"], s["formant"], s["rate"], s["breath"], s["effort"], s["roughness"]) == (254,254,200,254,254,254), "acoustic mapping")
        check(s["version"] == s["publications"] == 7, "publication count")
        check((s["certainty"], s["style"], s["pitch"]) == (3,2,0) if herald else (s["pitch"], s["bank"]) == (84,3), "CC22/program distinction")
        drop()
        check(endpoint.state()["panics"] == 0, "CC-only disconnect caused panic")
        receipt.append("mapped controls / CC-only disconnect")
        connect()
        hello()
        check(not batch(midi(0xb2, 18, 0), midi(0xb2, 16, 1), midi(0x92, 19, 90), midi(0x82, 19, 64), midi(0x92, 19, 0)), "one-shot MIDI refused")
        s = endpoint.state()
        check((s["triggers"], s["note"], s["panics"]) == (1,19,0), "one-shot release semantics")
        check((s["trigger_rate"], s["trigger_identity"]) == (50,2), "controls were not applied before one-shot trigger")
        if herald:
            check((s["source"], s["kind"]) == (3,4), "note-derived source/kind")
        drop()
        check(endpoint.sent[-2:] == [(0xb2,64,0),(0xb2,123,0)] and endpoint.state()["panics"] == 1, "owned-channel disconnect panic")
        receipt.append("ordered controls / one-shot / owned-channel disconnect panic")
        previous = list(endpoint.sent)
        connect()
        hello()
        check(endpoint.sent == previous, "reconnect replayed previous MIDI")
        check(not batch(midi(0x90, 31, 80)), "new note refused")
        now[0] += 7
        server.step(.01)
        check(server.client is None and endpoint.state()["panics"] == 2, "timeout panic")
        sock.close()
        sock = None
        receipt.append("reconnect / timeout panic")
        connect()
        hello()
        endpoint.connected = False
        before = list(endpoint.sent)
        responses = batch(midi(0x90, 51, 90))
        check(any(f["type"] == "error" for f in responses) and any(f["type"] == "status" and not f["ready"] for f in responses) and endpoint.sent == before, "offline note accepted or status missing")
        endpoint.connected = True
        check(batch() == [{"type": "status", "ready": True, "reason": endpoint.detail}] and endpoint.sent == before, "offline note replayed or recovery status missing")
        receipt.append("offline failure / no bridge replay")
        drop()
        return {"instrument": "semantic_herald" if herald else "chimeravox", "checks": receipt, "forwarded": len(endpoint.sent), "state": endpoint.state()}
    finally:
        if sock is not None:
            sock.close()
        server.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ingress", type=Path)
    parser.add_argument("--cc", default="gcc")
    args = parser.parse_args()
    for path, expected in PINS.items():
        check(blob((ROOT / path).read_bytes()) == expected, "changed production bridge: " + path)
    with tempfile.TemporaryDirectory() as temp:
        directory = Path(temp)
        (directory / "ingress.inc").write_bytes(extract(args.ingress))
        (directory / "driver.c").write_text(DRIVER, encoding="utf-8")
        results = []
        for herald in (False, True):
            library = directory / ("herald.so" if herald else "chimera.so")
            flags = ["-DPOP_HERALD"] if herald else []
            subprocess.run([args.cc, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-shared", "-fPIC", "-fsanitize=undefined", "-fsanitize-undefined-trap-on-error", *flags, str(directory / "driver.c"), "-o", str(library)], check=True)
            results.append(witness(Endpoint(library), herald))
        print(json.dumps({"bridge_blobs": PINS, "ingress_blob": INGRESS, "scope": "localhost TCP + actual standalone ingress branch; callbacks stubbed, no PCM or CY1", "results": results}, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
