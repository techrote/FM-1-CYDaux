"""Actual native simulator mode through the frozen virtual USB endpoint."""
import json
from population_simulator_route import SimulatorRoute


def exercise_simulator(simulator, usb, image, name, out, witness):
    require = witness.require
    out = out / ("simulator-" + name)
    with SimulatorRoute(simulator, usb, image, name, out) as route:
        command = route.command
        flush = route.flush
        route.connect(71)
        if name == "semantic_herald":
            # Sustained, previously qualified event and voice settings.
            # Event-page direct gestures: max source/urgency/certainty,
            # temporarily invalid CANCEL, then valid CONFLICT with no reference.
            command("down 8 48"); command("up 165 48")
            command("tap 165 79")  # CANCEL: needs a nonzero reference
            command("tap 80 180")  # invalid draft must not transmit
            require(not command("take")["tx"], "invalid event emitted MIDI")
            command("down 165 79"); command("up 87 79")  # CONFLICT
            command("tap 165 110"); command("tap 165 141")
            require(not command("take")["tx"], "event draft emitted unsolicited MIDI")
            command("tap 120 220")
            for _ in range(7): command("tap 35 65")
            command("tap 200 220")
            # Direct voice gestures reach the same native values, with no
            # wire mutation before explicit SEND. +/- retains exact editing.
            command("down 8 48"); command("move 165 48"); command("up 165 48")
            command("tap 165 79")
            command("down 8 110"); command("up 165 110")
            command("tap 8 141")
            require(not command("take")["tx"], "voice draft emitted unsolicited MIDI")
            command("tap 80 180")
            flush(2)
            command("tap 280 220")
            command("tap 55 145")
            require("CAN S3 K2 REV65535" in flush(6)["canonical"], "missing canonical event")
        else:
            command("tap 289 42")
            command("down 150 125")
            command("up 150 125")
            flush(2)
            command("tap 75 220")
            command("tap 25 180")
            # A single AA1 can finish before the 160 ms observation.
            # Use the sustained phrase already qualified on the common surface.
            rows = ("QWERTYUIOP", "ASDFGHJKL", "ZXCVBNM012")
            for char in "AA1 IY2 UW1 OW2 AA1 IY2 UW1":
                if char == " ":
                    command("tap 100 180")
                    continue
                row = next(i for i, keys in enumerate(rows) if char in keys)
                x = (20 if row == 1 else 5) + rows[row].index(char) * 31 + 14
                command(f"tap {x} {99 + row * 25}")
            command("tap 289 180")
            flush(2)
            flush(2)
            command("tap 130 220")
        capture = route.advance(160)
        require(capture["nonzero_samples"] > 256, "no actual speech PCM")
        command("tap 155 145" if name == "semantic_herald" else "tap 55 178")
        state = flush(6)
        require("AUDIO SESSION" in state["audio"] and "P84" in state["audio"],
                "no expected applied session observation: " + repr(state))
        if name == "semantic_herald":
            require("RATE200" in state["audio"], "missing applied rate")
        command("tap 260 145" if name == "semantic_herald" else "tap 155 178")
        history = flush(6)["history"]
        require("START SESSION" in history, "missing started history: " + history)
        if name == "semantic_herald":
            require("R65535" in history, "wrong started revision")
        command("frame " + str((out / "applied.ppm").resolve()))
        require((out / "applied.ppm").stat().st_size > 230400, "missing framebuffer")
        command("tap 240 180" if name == "semantic_herald" else "tap 260 178")
        flush(2)
        panic = route.advance(150)
        require(panic["tail_nonzero_samples"] == 0, "panic did not silence")
        route.retire()
        require(not command("state")["ready"] and not command("take")["tx"], "stale replay")
        require(route.connect(72)["ready"], "fresh authenticated route refused")
        require(route.drain()["ready"], "fresh route drain failed")
        lease_wait = route.lease_wait
        require(lease_wait is not None and lease_wait["nonzero_samples"] == 0,
                "retired lease wait was not silent")
        require(route.advance(100)["nonzero_samples"] == 0, "unexpected fresh-session replay")
        if name == "semantic_herald":
            command("tap 40 220")
            command("tap 200 48")  # different source, new explicit event
            command("tap 80 180")
        else:
            command("tap 75 220")
            command("tap 233 180")  # clear local phrase, not target mutation
            for char in "IY2 UW1 OW2 AA1":
                if char == " ":
                    command("tap 100 180")
                    continue
                row = next(i for i, keys in enumerate(rows) if char in keys)
                x = (20 if row == 1 else 5) + rows[row].index(char) * 31 + 14
                command(f"tap {x} {99 + row * 25}")
            command("tap 289 180")
            command("tap 130 220")
        flush(2)
        if name != "semantic_herald":
            flush(2)
        fresh = route.advance(160)
        require(fresh["nonzero_samples"] > 256, "no fresh-session actual PCM")
        if name == "semantic_herald":
            command("tap 280 220")
        command("tap 260 145" if name == "semantic_herald" else "tap 155 178")
        require("START SESSION" in flush(6)["history"], "no fresh-session history")
        command("tap 240 180" if name == "semantic_herald" else "tap 260 178")
        flush(2)
        fresh_panic = route.advance(150)
        require(fresh_panic["tail_nonzero_samples"] == 0, "fresh panic did not silence")
        route.retire()
        command("quit")
        require(route.client.p.wait(timeout=10) == 0, "simulator exit")
        (out / "trace.json").write_text(json.dumps({"commands":route.trace,"speech":capture,"panic":panic,"lease_wait":lease_wait,"fresh_speech":fresh,"fresh_panic":fresh_panic},indent=2)+"\n")
        print("POPULATION_SIMULATOR_PASS", name, flush=True)

    if name == "semantic_herald":
        exercise_prepare_ids(simulator, usb, image, out.parent / "herald-prepare-ids", witness)


def exercise_prepare_ids(simulator, usb, image, out, witness):
    require = witness.require
    with SimulatorRoute(simulator, usb, image, "semantic_herald", out) as r:
        c, f = r.command, r.flush
        r.connect(1701)
        c("tap 280 220"); c("tap 55 145")
        require("SOURCE 0 UNSEEN" in f(5)["canonical"], "expected unseen source")
        c("tap 120 121"); require(not c("take")["tx"], "prepare emitted MIDI")
        c("tap 80 180"); f(2); first = r.advance(240)
        c("tap 55 145")
        require("K2 REV1 REF0 ACTIVE" in f(6)["canonical"], "first canonical")
        c("tap 260 145"); require("R1 F0" in f(6)["history"], "first started history")
        c("tap 40 220"); c("tap 47 79"); c("tap 280 220")
        c("tap 120 121"); require(not c("take")["tx"], "prepare emitted MIDI")
        c("tap 120 220"); c("frame " + str((out / "prepared.ppm").resolve()))
        c("tap 80 180"); f(2); second = r.advance(240)
        c("tap 280 220"); c("tap 55 145")
        require("K1 REV2 REF1 ACTIVE" in f(6)["canonical"], "referenced canonical")
        c("tap 260 145"); require("R2 F1" in f(6)["history"], "referenced started history")
        c("tap 250 121")  # one-touch sequential observations; no automatic SEND
        require("K1 REV2 REF1 ACTIVE" in f(6)["canonical"], "read-all canonical")
        require("AUDIO SESSION" in f(6)["audio"], "read-all applied")
        require("R2 F1" in f(6)["history"], "read-all history")
        require(not c("take")["tx"], "read-all emitted extra request")
        c("tap 250 121"); f(6)  # panic cancels remaining reads
        c("tap 240 180"); f(2); require(not c("take")["tx"], "read-all survived panic")
        panic = r.advance(150)
        require(first["nonzero_samples"] > 256 and second["nonzero_samples"] > 256,
                "missing actual event PCM")
        require(panic["tail_nonzero_samples"] == 0, "panic tail not silent")
        r.retire(); require(not c("take")["tx"], "retired intent")
        r.connect(1703); c("tap 280 220"); c("tap 120 121")
        require(not c("take")["tx"], "fresh session replay")
        require(r.advance(100)["nonzero_samples"] == 0, "fresh idle not silent")
        (out / "summary.json").write_text(json.dumps({"conflict": first, "change": second,
                                                     "panic": panic}, indent=2) + "\n")
        print("HERALD_PREPARE_IDS_PASS", flush=True)
