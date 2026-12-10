#!/usr/bin/env python3
"""Qualification-only actual virtual cable reset through the interactive console.
No physical route; the emulator binary must implement --retirement-smoke.
The verifier's self-test uses synthetic transcripts, never target evidence.
"""
import argparse
from pathlib import Path
import re
import struct
import subprocess
import tempfile
import wave

COMMANDS = ('play', 'connect', 'rain', 'capture 100', 'dry', 'dry',
            'connect', 'dry', 'capture 100', 'home', 'capture 100')
WIRE = re.compile(r'(TX|RX) ms=(\d+) bytes=\[([0-9a-f, ]+)\]')

def require(ok, reason):
    if not ok:
        raise AssertionError(reason)

def blocks(log):
    result, current = [], []
    for line in log.splitlines():
        current.append(line)
        if line.startswith('STATUS '):
            result.append(current)
            current = []
    require(len(result) == len(COMMANDS), 'one status per explicit command')
    require(any(x.startswith('END virtual console;') for x in current), 'clean console completion')
    require(not any(x.startswith(('TX ', 'RX ', 'RECEIPT ')) for x in current), 'no trailing mutation')
    return result

def wire(block, direction):
    return [bytes.fromhex(m[3].replace(',', ' ')) for line in block
            if (m := WIRE.fullmatch(line)) and m[1] == direction]

def verify_discovery(block, generation):
    # The scoped interactive console opens wire session 80 + generation,
    # sequence zero. Require the actual first request and correlated Identity,
    # in wire order before the console's ready marker, not just that marker.
    ready = f'LINK ready generation={generation}'
    require(block.count(ready) == 1, 'unique discovery readiness')
    lines = [(i, WIRE.fullmatch(line)) for i, line in enumerate(block)
             if line.startswith(('TX ', 'RX '))]
    require(len(lines) == 2 and all(m for _, m in lines), 'exact discovery wire pair')
    (ti, tx), (ri, rx) = lines
    require(tx[1] == 'TX' and rx[1] == 'RX' and ti < ri < block.index(ready),
            'discovery request/reply before readiness')
    try:
        request, reply = (bytes.fromhex(m[3].replace(',', ' ')) for m in (tx, rx))
    except ValueError as exc:
        raise AssertionError('malformed discovery bytes') from exc
    header = bytes.fromhex('f0 7d 43 59 01 00')
    correlation = bytes((80 + generation, 0, 0, 0, 0, 0))
    require(request == header + b'\x01' + correlation + b'\x01\x08\xf7',
            'first Ecophon Discover in fresh session')
    require(reply == header + b'\x02' + correlation + b'\x06\x08\x01\x00\x00\x08\x02\xf7',
            'correlated virtual Ecophon Identity')


def verify(log, out):
    b = blocks(log)
    # Only explicit successful interventions may issue an application receipt.
    # Captures and local controls must not conceal a stale/duplicate receipt.
    expected_receipts = {
        2: ['RECEIPT rain generation=1 ticket=1 APPLIED acknowledged'],
        7: ['RECEIPT dry generation=2 ticket=1 APPLIED acknowledged'],
    }
    for index, block in enumerate(b):
        require([line for line in block if line.startswith('RECEIPT ')]
                == expected_receipts.get(index, []), 'receipt ownership for '+COMMANDS[index])
    require('LOCAL PLAY' in b[0], 'standalone PLAY')
    verify_discovery(b[1], 1)
    require('RECEIPT rain generation=1 ticket=1 APPLIED acknowledged' in b[2], 'initial applied intervention')
    reset = [(i, re.fullmatch(r'WITNESS actual virtual cable reset ms=(\d+)', x))
             for i, x in enumerate(b[4]) if x.startswith('WITNESS actual virtual cable reset ')]
    require(len(reset) == 1 and reset[0][1] and 10 <= int(reset[0][1][1]) < 1000,
            'one bounded virtual reset marker')
    lines = [(i, WIRE.fullmatch(x)) for i, x in enumerate(b[4]) if x.startswith(('TX ', 'RX '))]
    require(len(lines) == 2 and all(m for _, m in lines), 'exact retired wire pair')
    (ti, tm), (ri, rm) = lines
    require(tm[1] == 'TX' and rm[1] == 'RX' and reset[0][0] < ti < ri,
            'reset before retired request/reply')
    tx, rx = wire(b[4], 'TX'), wire(b[4], 'RX')
    require(len(tx[0]) == 27 and len(rx[0]) == 16, 'expected request/error envelope')
    for frame in (tx[0], rx[0]):
        require(frame[:6] == bytes.fromhex('f0 7d 43 59 01 00') and frame[-1] == 0xf7
                and len(frame) == 15 + frame[13] and all(v < 128 for v in frame[1:-1]), 'valid CY1 envelope')
    require(tx[0][6] == 5 and rx[0][6] == 9 and rx[0][14] == 3
            and tx[0][7:13] == rx[0][7:13], 'correlated target session rejection')
    # Actual smoke hook: generation 1/session 81, second ticket, DRY takeover.
    # Sequence is not fixed: successful RAIN may have required polling.
    require(tx[0][7:11] == bytes((81, 0, 0, 0)) and any(tx[0][11:13])
            and tx[0][14:26] == bytes((2, 0, 0, 0, 0, 1, 0, 0, 0, 0, 127, 1)),
            'retired request is the intended DRY takeover in original session')
    require(b[4].count('LINK disconnected') == 1 and ri < b[4].index('LINK disconnected')
            and b[4][-1].startswith('STATUS disconnected'), 'retired console session')
    require(any(x.startswith('REFUSED intervention outcome unknown: correlated session retirement; no replay') for x in b[4]), 'truthful unknown outcome')
    require(not any(x.startswith('RECEIPT ') for x in b[4]), 'no invented receipt')
    require('REFUSED disconnected; connect first' in b[5] and not any(x.startswith(('TX ', 'RX ', 'RECEIPT ')) for x in b[5]), 'no disconnected replay')
    verify_discovery(b[6], 2)
    require(not any(x.startswith('RECEIPT ') for x in b[6])
            and not any(len(frame) > 6 and frame[6] == 5 for frame in wire(b[6], 'TX')),
            'no automatic intervention on reconnect')
    # RAIN already set the held habitat. A fresh RAIN can correctly be UNCHANGED.
    # Explicitly submit DRY only after new discovery to prove a new application.
    require('RECEIPT dry generation=2 ticket=1 APPLIED acknowledged' in b[7], 'fresh applied intervention')
    require('LOCAL HOME' in b[9], 'local HOME')
    for i, block in enumerate((b[3], b[8], b[10]), 1):
        name = f'take-{i:03}.wav'
        captures = [re.fullmatch(r'CAPTURE '+re.escape(name)+r' values=(\d+) nonzero=(\d+)', x) for x in block]
        captures = [m for m in captures if m]
        require(len(captures) == 1, 'unique capture receipt')
        values, nonzero = map(int, captures[0].groups())
        with wave.open(str(out/name), 'rb') as w:
            require((w.getnchannels(), w.getsampwidth(), w.getframerate()) == (2, 2, 44100), 'PCM format')
            require(w.getnframes()*2 == values and 7938 <= values <= 9702, 'bounded capture count')
            pcm = w.readframes(w.getnframes())
        require(len(pcm) == values*2 and sum(v != 0 for (v,) in struct.iter_unpack('<h', pcm)) == nonzero, 'exact capture content')
        require((nonzero > 0) == (i != 3), 'audio after intervention, silence at HOME')

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('emulator', type=Path)
    p.add_argument('xip', type=Path)
    p.add_argument('output', type=Path)
    args = p.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    out = Path(tempfile.mkdtemp(prefix='retirement-', dir=args.output)).resolve()
    commands = ''.join(c+'\nstatus\n' for c in COMMANDS)+'quit\n'
    run = subprocess.run([str(args.emulator.resolve()), str(args.xip.resolve()), str(out), '--retirement-smoke'],
                         input=commands, text=True, encoding='utf-8', stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, timeout=600, check=False)
    (out/'console.txt').write_text(run.stdout, encoding='utf-8')
    require(run.returncode == 0, f'console exit {run.returncode}; see {out}')
    verify(run.stdout, out)
    print('ACTUAL retirement PASS: correlated target rejection, no disconnected replay, fresh applied PCM and HOME silence', out)

if __name__ == '__main__':
    main()
