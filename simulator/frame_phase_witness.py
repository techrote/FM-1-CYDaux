#!/usr/bin/env python3
"""Actual extracted native PCM/frame timing regression, with raw adverse evidence."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

DELAYS = (0, 0, 1, 5, 10, 20, 40, 60, 80, 99, 100, 101, 120, 199, 200, 0)
PROFILES = ("xenoresonator-native", "zaaggenz-native", "grimoire-native")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def capture(binary, profile, delay, output):
    output.mkdir(parents=True, exist_ok=True)
    p = subprocess.Popen([str(binary.resolve()), "--stdio"], stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, text=True, encoding="utf-8")
    def cmd(command):
        p.stdin.write(command + "\n")
        p.stdin.flush()
        state = json.loads(p.stdout.readline())
        if not state["ok"]:
            raise RuntimeError((command, state))
        return state
    try:
        for command in ("profile " + profile, "transport native", "connect", "page play"):
            state = cmd(command)
        if not state["companionReady"] or state["mockPeer"]:
            raise RuntimeError("Native handshake failed")
        cmd("tick " + str(delay))
        start = cmd("audio-clock on")
        held = cmd("down 160 177")
        if not held["noteHeld"]:
            raise RuntimeError("Touch did not hold note")
        audio = output.resolve() / "audio.pcm"
        frame = output.resolve() / "frame.ppm"
        rendered = cmd("audio 4096 " + str(audio))
        state = cmd("frame " + str(frame))
        (output / "state.json").write_text(json.dumps(
            {"start": start, "held": held, "rendered": rendered, "frame": state}, indent=2),
            encoding="utf-8")
        cmd("panic")
        quiet = output.resolve() / "panic.pcm"
        cmd("audio 1024 " + str(quiet))
        pcm = audio.read_bytes()
        ppm = frame.read_bytes()
        if len(pcm) != 8192 or not any(pcm):
            raise RuntimeError("Missing sounding PCM")
        if not ppm.startswith(b"P6\n320 240\n255\n") or len(ppm) != 230415:
            raise RuntimeError("Invalid raw frame")
        if quiet.read_bytes() != bytes(2048):
            raise RuntimeError("Panic did not silence engine")
        return {"delay_ms": delay, "start_ms": start["milliseconds"],
                "end_ms": state["milliseconds"], "pcm_sha256": sha(pcm),
                "frame_sha256": sha(ppm), "output_peak": state["outputPeak"],
                "telemetry_meters": state["telemetryMeters"], "panic_silence": True}
    finally:
        if p.poll() is None:
            try:
                cmd("quit")
                p.wait(timeout=5)
            except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired):
                p.kill()
                p.wait(timeout=5)
        p.stdin.close()
        p.stdout.close()


def frame_phase_witness(binary: Path, output: Path):
    output.mkdir(parents=True, exist_ok=True)
    results = {}
    for profile in PROFILES:
        rows = [capture(binary, profile, delay, output / profile / str(i))
                for i, delay in enumerate(DELAYS)]
        results[profile] = {"rows": rows,
                            "unique_frames": len({r["frame_sha256"] for r in rows}),
                            "unique_pcm": len({r["pcm_sha256"] for r in rows})}
    passed = all(r["unique_frames"] == r["unique_pcm"] == 1 for r in results.values())
    receipt = {"binary_sha256": sha(binary.read_bytes()), "results": results,
               "physical_qualification": False, "result": "PASS" if passed else "FAIL"}
    (output / "receipt.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    if not passed:
        raise RuntimeError("Native frame/PCM drift under varied pre-audio tick phase; raw evidence retained")
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(json.dumps(frame_phase_witness(args.binary, args.output), indent=2))
