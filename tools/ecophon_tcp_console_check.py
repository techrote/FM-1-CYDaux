"""Verify the actual scripted console receipts and WAV artifacts."""
from pathlib import Path
import struct
import sys
import wave

def check(root):
    log = (root / "console.txt").read_text()
    expected = [
        "LOCAL PLAY",
        "REFUSED disconnected; connect first",
        "LINK ready generation=1",
        "RECEIPT rain generation=1 ticket=1 APPLIED acknowledged",
        "CAPTURE take-001.wav",
        "STATUS ready=true idle=true last_ack=true ticket=1 outcome=3",
        "RECEIPT dry generation=1 ticket=2 APPLIED acknowledged",
        "LINK idle retirement; explicit reconnect required",
        "STATUS disconnected; no live telemetry",
        "REFUSED disconnected; connect first",
        "LINK ready generation=2",
        "RECEIPT rain generation=2 ticket=1 APPLIED acknowledged",
        "CAPTURE take-005.wav",
        "LOCAL HOME",
        "CAPTURE take-006.wav",
        "END virtual console;",
    ]
    start = 0
    for item in expected:
        pos = log.find(item, start)
        assert pos >= 0, item
        start = pos + len(item)
    assert log.count("RECEIPT ") == 3
    for i in range(1, 7):
        path = root / "console" / f"take-{i:03}.wav"
        with wave.open(str(path), "rb") as w:
            assert (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (2, 2, 44100)
            data = w.readframes(w.getnframes())
            assert data and len(data) % 4 == 0
        sounding = any(x[0] for x in struct.iter_unpack("<h", data))
        if i in (1, 2, 5):
            assert sounding, path
        elif i == 6:
            assert not sounding, path
    print("PASS console receipt order, reconnect, standalone controls and actual WAV activity/silence")

if __name__ == "__main__":
    check(Path(sys.argv[1]))
