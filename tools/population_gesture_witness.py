"""Actual Chimeravox touchscreen gestures queued during a live read, not mock PCM.

Use the independently verified PLATFORM #98 host and original #58 ZIP.
No physical endpoint, new protocol or target rebuild.
"""
import argparse
import json
from pathlib import Path
import tempfile

import population_virtual_usb as witness
from population_simulator_route import SimulatorRoute


def exercise(simulator, usb, image, out):
    with SimulatorRoute(simulator, usb, image, "chimeravox", out) as route:
        command = route.command
        route.connect(191)
        route.advance(500)
        tx = bytes.fromhex(command("take")["tx"])
        witness.require(tx[6] == 16 and tx[14] == 0, "expected idle current-state poll")
        # Two real touchscreen drags across banks while the read is outstanding.
        command("down 15 125")
        command("move 90 125")
        command("up 148 125")  # rate 200%
        command("tap 289 42")  # second bank
        command("down 15 125")
        command("up 148 125")  # pitch 84
        witness.require(not command("take")["tx"], "mutation overtook outstanding read")
        reply = route.exchange({"type":"midi", "data":list(tx)}, "midi")["data"]
        route.sync()
        witness.require(command(f"rx {route.generation} " + bytes(reply).hex())["reply"] in (4,6), "read not admitted")
        for selector in (2,6):
            tx = bytes.fromhex(command("take")["tx"])
            witness.require(tx[6] == 5 and tx[14:16] == bytes((selector,127)), "final gesture missing")
            reply = route.exchange({"type":"midi", "data":list(tx)}, "midi")["data"]
            route.sync()
            witness.require(command(f"rx {route.generation} " + bytes(reply).hex())["reply"] == 2, "parameter not admitted")
        witness.require(not command("take")["tx"], "intermediate gesture replay")
        command("tap 75 220")
        command("tap 25 180")
        rows = ("QWERTYUIOP", "ASDFGHJKL", "ZXCVBNM012")
        for ch in "AA1 IY2 UW1 OW2 AA1 IY2 UW1":
            if ch == " ":
                command("tap 100 180")
            else:
                row = next(i for i, keys in enumerate(rows) if ch in keys)
                x = (20 if row == 1 else 5) + rows[row].index(ch) * 31 + 14
                command(f"tap {x} {99 + row * 25}")
        command("tap 289 180")
        route.drain()
        capture = route.advance(160)
        witness.require(capture["nonzero_samples"] > 256, "no actual speech")
        command("tap 130 220")
        command("tap 55 178")
        state = route.flush(6)
        witness.require("AUDIO SESSION" in state["audio"] and "P84 RATE200" in state["audio"], str(state))
        command("frame " + str((out / "applied.ppm").resolve()))
        command("tap 260 178")
        route.flush(2)
        panic = route.advance(150)
        witness.require(panic["tail_nonzero_samples"] == 0, "panic tail not silent")
        (out / "receipt.json").write_text(json.dumps({"applied":state,"speech":capture,"panic":panic},indent=2)+"\n")
        print("POPULATION_GESTURE_ACTUAL_PASS",state["audio"],capture["nonzero_samples"],flush=True)


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--simulator",type=Path,required=True)
    p.add_argument("--usb",type=Path,required=True)
    p.add_argument("--artifact",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        images=witness.extract(args.artifact,Path(tmp))
        exercise(args.simulator.resolve(),args.usb.resolve(),images["chimeravox"],args.out.resolve())
