# SPDX-License-Identifier: MIT
"""Qualification-only actual touchscreen/TCP/USB speech route; no hardware claim.

Reuse the existing VIBEWARE test adapter at the exact reviewed target revision.
The adapter's public command interface is unchanged. No host speech DSP.
"""
import importlib.util
import json
from pathlib import Path
import sys

def load_route(cyd, sim, adapter, xip, output, vibeware, instrument):
    path = vibeware / "platform/companion/test_bridge_usb.py"
    spec = importlib.util.spec_from_file_location("pinned_bridge_route", path)
    mod = importlib.util.module_from_spec(spec)
    saved = sys.argv
    sys.path.insert(0, str(path.parent))
    try:
        # Its import-time CLI accepts xeno/grimoire; only the generic adapter
        # and route classes are reused. Never call the old instrument main().
        sys.argv = [str(path), str(cyd), str(sim), str(adapter), str(xip),
                    str(output), "xeno"]
        spec.loader.exec_module(mod)
    finally:
        sys.argv = saved
    mod.PROFILE = instrument + "-native"
    mod.PROFILE_ID = 4 if instrument == "voxform" else 5
    return mod

TEXT = "THE MACHINE HAS FOUND ITS VOICE THE MACHINE HAS FOUND ITS VOICE"
PHON = "M AE0 SH IY2 N"

def type_text(route, text):
    for ch in text:
        if ch == " ":
            route.action("tap 100 178")
            continue
        for row, letters in enumerate(("QWERTYUIOP", "ASDFGHJKL", "ZXCVBNM012")):
            if ch in letters:
                x = (20 if row == 1 else 5) + 31 * letters.index(ch) + 14
                route.action(f"tap {x} {99 + 25 * row}")
                break
        else:
            raise AssertionError(ch)

def payload_check(packets, text, mode):
    assert [p[6] for p in packets] == [8] + [10] * ((len(text) + 42) // 43) + [11], packets
    offset = 0
    for packet in packets[1:-1]:
        count = packet[17]
        assert packet[14] == mode and packet[15] | (packet[16] << 7) == offset
        assert bytes(packet[18:-1]) == text.encode("ascii")[offset:offset + count]
        assert 1 <= count <= 43
        offset += count
    assert offset == len(text)
    assert list(packets[-1][14:-1]) == [mode, len(text) & 127, len(text) >> 7]

def qualify(mod, sim, output, instrument):
    class SpeechUSB(mod.EmulatedUSB):
        def __init__(self):
            self.replies = []
            super().__init__()
        def send(self, data):
            super().send(data)
            self.replies.append(self.pending[-1])
    endpoint = SpeechUSB()
    native = route = None
    try:
        native = mod.NativeCore(sim)
        route = mod.Route(endpoint, native)

        def connect(fresh=False):
            route.connect()
            if not fresh:
                for command in ("echo off", "profile " + mod.PROFILE, "transport wifi"):
                    native.command(command)
            state = route.action("connect")
            assert state["companionReady"] and state["sourceLabel"] == "Emulated firmware", state
            assert state["telemetryAvailable"], state
            return state

        def submit(text, mode):
            before = len(endpoint.sent)
            state = route.action("tap 288 178")
            packets = endpoint.sent[before:]
            payload_check(packets, text, mode)
            assert state["notice"] == ("Phonetic plan applied by endpoint" if mode else
                                       "Text plan applied by endpoint"), state
            assert all(r[6] == 4 for r in endpoint.replies[before:]), endpoint.replies[before:]
            assert endpoint.replies[-1][26] & 1, endpoint.replies[-1]
            pcm = endpoint.advance(180)
            assert pcm["nonzero"] > 256, pcm
            return pcm

        def quiet():
            endpoint.advance(40)
            pcm = endpoint.advance(100)
            assert pcm["nonzero"] == 0, pcm
            return pcm

        def reconnect():
            endpoint.advance(1600)
            native.command("disconnect")
            native.outgoing.clear()
            return connect(True)

        connect()
        # The shared controller canonicalizes normalized requests through the
        # profile's integer semantic range before transmitting SetParameter.
        # VOXFORM: 0..254 vowel-space units; GLOSSOLALIA: 1..32 syllables.
        low, high = (0, 254) if instrument == "voxform" else (1, 32)
        requested = 100
        semantic = low + ((high - low) * requested + 63) // 127
        canonical = ((semantic - low) * 127 + (high - low) // 2) // (high - low)
        before = len(endpoint.sent)
        state = route.action(f"parameter 0 {requested}")
        assert len(endpoint.sent) == before + 1, endpoint.sent[before:]
        packet = endpoint.sent[-1]
        reply = endpoint.replies[-1]
        assert packet[6] == 5 and list(packet[14:-1]) == [0, canonical], packet
        assert reply[6] == 4 and reply[7:13] == packet[7:13], reply
        assert reply[14] & 1 and reply[16] == canonical, reply
        control = state["controls"][0]
        assert control["origin"] == "device", control
        assert control["value"] == canonical and control["display"] == str(semantic), control
        parameter_receipt = {"requested": requested, "canonical": canonical,
                             "semantic": semantic, "origin": control["origin"]}
        route.action("page mix")
        route.action("tap 233 178")
        type_text(route, TEXT)
        text_pcm = submit(TEXT, 0)
        route.action("tap 30 178")
        type_text(route, PHON)
        phon_pcm = submit(PHON, 1)
        assert text_pcm["hash"] != phon_pcm["hash"], (text_pcm, phon_pcm)
        route.action("panic")
        panic_tail = quiet()

        # Disconnect after a *committed* sounding phrase, before lease expiry.
        submit(PHON, 1)
        before = len(endpoint.sent)
        route.drop()
        assert len(endpoint.sent) == before + 1 and endpoint.sent[-1][6] == 8
        assert endpoint.replies[-1][6] == 4 and not endpoint.replies[-1][26] & 1
        committed_drop = quiet()
        route.server.step(0)
        reconnect()
        assert quiet()["nonzero"] == 0

        # Interrupt a genuine two-chunk transaction after exactly one accepted
        # chunk. The second chunk remains controller-local and never reaches USB.
        route.action("page mix")
        route.action("tap 30 178")  # switch retained phonetic editor back to text
        type_text(route, TEXT)
        native.command("tap 288 178")
        for expected in (8, 10):
            outgoing, native.outgoing = native.outgoing, []
            assert len(outgoing) == 1 and outgoing[0][6] == expected, outgoing
            route.transmit({"type": "midi", "data": outgoing[0]})
            response = route.read()
            assert response["type"] == "midi" and response["data"][6] == 4, response
            native.command("rx " + " ".join(map(str, response["data"])))
        assert len(native.outgoing) == 1 and native.outgoing[0][6] == 10
        retired = list(native.outgoing[0])
        before = len(endpoint.sent)
        route.drop()
        assert len(endpoint.sent) == before + 1 and endpoint.sent[-1][6] == 8
        assert endpoint.replies[-1][6] == 4 and not endpoint.replies[-1][26] & 1
        partial_drop = quiet()
        route.server.step(0)
        reconnect()
        route.reject_command({"type": "midi", "data": retired})
        no_replay = quiet()
        # The new connection must support a fresh complete phrase.
        route.action("page mix")
        route.action("tap 233 178")
        type_text(route, TEXT)
        recovered = submit(TEXT, 0)
        route.action("panic")
        final = quiet()
        report = {"status": "PASS", "instrument": instrument,
                  "route": "actual shared touchscreen / authenticated TCP / emulated USB / actual FM-1 target",
                  "physical": "NOT RUN", "parameter": parameter_receipt,
                  "text_pcm": text_pcm, "phonetic_pcm": phon_pcm,
                  "panic": panic_tail, "committed_drop": committed_drop,
                  "partial_drop": partial_drop, "no_replay": no_replay,
                  "recovered": recovered, "final_panic": final,
                  "messages": len(endpoint.sent)}
        output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report))
    finally:
        if route is not None:
            route.close()
        if native is not None:
            native.close()
        endpoint.close()

if __name__ == "__main__":
    assert len(sys.argv) == 8, "CYD SIM ADAPTER XIP OUTPUT VIBEWARE INSTRUMENT"
    cyd, sim, adapter, xip, output, vibeware = map(Path, sys.argv[1:7])
    instrument = sys.argv[7]
    assert instrument in ("voxform", "glossolalia")
    qualify(load_route(cyd, sim, adapter, xip, output, vibeware, instrument),
            sim, output, instrument)
