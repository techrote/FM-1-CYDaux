"""Full Tk desktop + subprocess witness; synthetic PCM, not virtual FM-1."""
import importlib.util
from pathlib import Path
import sys
import tempfile
import time
import tkinter as tk
import wave


def backend(takes, position, kind):
    takes = Path(takes)
    connected = False
    generation = captures = 0
    print('COMMANDS synthetic fixture', flush=True)
    for line in sys.stdin:
        cmd = line.strip()
        with (takes / 'commands.txt').open('a') as out:
            out.write(cmd + '\n')
        if cmd == 'quit':
            return
        if cmd == 'connect':
            connected = True
            generation += 1
            print(f'LINK ready generation={generation}', flush=True)
        elif cmd == 'disconnect':
            connected = False
            print('LINK disconnected', flush=True)
        elif cmd.startswith('capture '):
            captures += 1
            count = int(cmd.split()[1]) * 88200 // 1000
            name = f'take-{captures:03}.wav'
            with wave.open(str(takes / name), 'wb') as w:
                w.setparams((2, 2, 44100, 0, 'NONE', 'not compressed'))
                w.writeframes(b'\x01\x00' * count)
            receipt = (f'RECEIPT dry generation={generation or 1} ticket=1 APPLIED acknowledged'
                       if kind == 'fresh' else 'RECEIPT rain generation=999 ticket=9 UNCHANGED acknowledged')
            if captures == 2 and position == 'before':
                print(receipt, flush=True)
            print(f'CAPTURE {name} values={count} nonzero={count}', flush=True)
            if captures == 2 and position == 'after':
                print(receipt, flush=True)
        elif cmd == 'status':
            print('STATUS ready=true idle=true last_ack=false ticket=0 outcome=0 (historical receipt; not live telemetry)' if connected else 'STATUS disconnected; no live telemetry', flush=True)
        else:
            raise AssertionError(cmd)


def exercise(mod, takes, route, position, kind):
    root = tk.Tk()
    root.withdraw()
    d = mod.Desktop(root, [sys.executable, str(Path(__file__).resolve()), '--backend',
                           str(takes), position, kind], takes)
    expected = []

    def until(pred):
        limit = time.monotonic() + 5
        while not pred():
            root.update()
            assert time.monotonic() < limit, 'Tk response timeout'
            time.sleep(.005)
        root.update()

    def action(cmd):
        assert str(d.buttons[cmd]['state']) == 'normal', cmd
        d.buttons[cmd].invoke()
        expected.extend((cmd, 'status'))
        until(lambda: not d.pending)
        assert not d.closed and not d.failed

    try:
        until(lambda: d.ready)
        if route == 'connected':
            action('connect')
        action('capture 100')
        prior = (takes / 'take-001.wav').read_bytes()
        label = d.listbox.get(0)
        action('capture 500')
        good = position == 'none'
        assert list(d.files) == ['take-001.wav'] + (['take-002.wav'] if good else []), (route, position, kind, list(d.files))
        assert d.listbox.size() == 1 + good
        assert d.listbox.get(0) == label and (takes / 'take-001.wav').read_bytes() == prior
        if not good:
            assert d.generation is None and not d.send('dry')
            assert str(d.buttons['rain']['state']) == 'disabled'
            assert 'Capture failed verification' in d.notice.get()
            if route == 'connected':
                action('disconnect')
                action('connect')
                assert str(d.buttons['rain']['state']) == 'normal'
        action('capture 100')
        assert list(d.files)[-1] == 'take-003.wav' and len(d.files) == 2 + good
        assert d.remaining == 120 - len(expected) // 2
        d.close()
        expected.append('quit')
        until(lambda: d.closed)
        assert d.p.wait(timeout=5) == 0
        assert (takes / 'commands.txt').read_text().splitlines() == expected
    finally:
        if d.p.poll() is None:
            d.p.kill()
            d.p.wait(timeout=5)
        d.p.stdout.close()
        try:
            root.destroy()
        except tk.TclError:
            pass


def main():
    source = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name('ecophon_tcp_gui.py')
    spec = importlib.util.spec_from_file_location('candidate', source)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    cases = [('none', 'fresh')] + [(p, k) for p in ('before', 'after') for k in ('fresh', 'stale')]
    with tempfile.TemporaryDirectory(prefix='cydaux capture receipt ') as tmp:
        for route in ('standalone', 'connected'):
            for position, kind in cases:
                takes = Path(tmp) / f'{route}-{position}-{kind}'
                takes.mkdir()
                exercise(mod, takes, route, position, kind)
                print(f'PASS {route} {position} {kind}', flush=True)
    print('10/10 full Tk / synthetic subprocess cases PASS')


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == '--backend':
        backend(*sys.argv[2:])
    else:
        main()
