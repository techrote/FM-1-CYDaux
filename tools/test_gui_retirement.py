#!/usr/bin/env python3
"""Real Tk controls and subprocess pipes; synthetic console/PCM, not FM-1 evidence."""
import os
from pathlib import Path
import struct
import sys
import tempfile
import time
import wave


def fixture(takes):
    connected, generation, captures, ticket = False, 0, 0, 0
    print('COMMANDS play home connect disconnect dry rain capture status quit', flush=True)
    for line in sys.stdin:
        cmd = line.strip()
        with (takes / 'commands.txt').open('a') as log:
            log.write(cmd + '\n')
        if cmd == 'connect':
            generation += 1
            ticket = 0
            connected = True
            print(f'LINK ready generation={generation}', flush=True)
        elif cmd == 'rain':
            assert connected
            ticket += 1
            print(f'RECEIPT rain generation={generation} ticket={ticket} APPLIED acknowledged', flush=True)
        elif cmd == 'dry':
            assert connected
            connected = False
            print('LINK disconnected', flush=True)
            print('REFUSED intervention outcome unknown: session retired; no replay; connect explicitly', flush=True)
        elif cmd == 'capture 100':
            captures += 1
            name = f'take-{captures:03}.wav'
            with wave.open(str(takes / name), 'wb') as wav:
                wav.setnchannels(2); wav.setsampwidth(2); wav.setframerate(44100)
                wav.writeframes(struct.pack('<4h', 10, 0, -10, 0) * 2205)
            print(f'CAPTURE {name} values=8820 nonzero=4410', flush=True)
        elif cmd == 'status':
            if connected and ticket:
                print(f'STATUS ready=true idle=true last_ack=true ticket={ticket} outcome=3 (historical receipt; not live telemetry)', flush=True)
            else:
                print('STATUS ready=true idle=true last_ack=false ticket=0 outcome=0 (historical receipt; not live telemetry)' if connected else 'STATUS disconnected; no live telemetry', flush=True)
        elif cmd == 'home':
            return  # abrupt backend termination without LINK/STATUS
        elif cmd == 'quit':
            return
        else:
            raise AssertionError(cmd)


def test():
    import tkinter as tk
    from ecophon_tcp_gui import Desktop
    with tempfile.TemporaryDirectory(prefix='GUI retirement ') as tmp:
        takes = Path(tmp)
        root = tk.Tk()
        desktop = Desktop(root, [sys.executable, __file__, '--fixture', tmp], takes)
        def until(predicate):
            deadline = time.monotonic() + 5
            while not predicate():
                root.update(); time.sleep(.01)
                assert time.monotonic() < deadline, 'GUI response timeout'
            root.update()
        def action(cmd, terminal=False):
            assert str(desktop.buttons[cmd]['state']) == 'normal', cmd
            desktop.buttons[cmd].invoke()
            until(lambda: desktop.closed if terminal else not desktop.pending)
        def warning():
            return getattr(desktop, 'retirement', desktop.notice).get()
        try:
            until(lambda: desktop.ready)
            action('connect'); action('rain')
            assert 'generation=1 ticket=1 APPLIED' in desktop.receipt.get()
            action('dry')
            assert not desktop.connected and not desktop.closed
            assert 'outcome unknown' in warning()
            assert 'APPLIED' not in desktop.receipt.get()
            assert str(desktop.buttons['rain']['state']) == 'disabled'
            assert not desktop.send('rain')
            action('capture 100')
            assert len(desktop.files) == 1 and desktop.listbox.size() == 1
            assert 'outcome unknown' in warning(), 'retirement warning lost after capture'
            action('connect'); action('rain')
            assert 'generation=2 ticket=1 APPLIED' in desktop.receipt.get()
            assert 'outcome unknown' in warning(), 'old unknown outcome erased by fresh receipt'
            # The historical warning must be attached to a real visible label.
            def descendants(widget):
                for child in widget.winfo_children():
                    yield child
                    yield from descendants(child)
            assert any(w.winfo_class() == 'TLabel' and str(w.cget('textvariable')) == str(desktop.retirement) and w.winfo_ismapped() for w in descendants(root))
            action('home', terminal=True)
            assert 'APPLIED' not in desktop.receipt.get(), 'stale receipt survived backend exit'
            assert not desktop.connected and not desktop.ready
            assert 'outcome unknown' in warning()
            assert all(str(b['state']) == 'disabled' for b in desktop.buttons.values())
            commands = (takes / 'commands.txt').read_text().splitlines()
            assert commands == ['connect','status','rain','status','dry','status','capture 100','status','connect','status','rain','status','home'], commands
            print('PASS: real Tk buttons/visible history, verified fixture WAV, refusal, explicit reconnect, no replay, terminal receipt invalidation')
        finally:
            if desktop.p.poll() is None:
                desktop.p.terminate(); desktop.p.wait(timeout=5)
            desktop.p.stdout.close()
            desktop.p.stdin.close()
            root.destroy()


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--fixture':
        fixture(Path(sys.argv[2]))
    else:
        test()
