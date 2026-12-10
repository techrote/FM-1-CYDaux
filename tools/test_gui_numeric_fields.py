"""Actual Tk/console subprocess regression; synthetic producer and WAV, no target."""
import importlib.util
from pathlib import Path
import sys
import tempfile
import time
import tkinter as tk

CHILD = r'''
import sys, wave
from pathlib import Path
case, takes = sys.argv[1:]
print('COMMANDS synthetic', flush=True)
ticket, outcome, connected = 0, 0, False
for raw in sys.stdin:
    cmd = raw.strip()
    if cmd == 'quit': break
    if cmd == 'connect':
        connected = True
        print('LINK ready generation=1', flush=True)
    elif cmd in ('dry', 'rain'):
        ticket += 1
        outcome = 4 if case == 'unchanged' else 3
        label = 'UNCHANGED' if outcome == 4 else 'APPLIED'
        generation, receipt_ticket = '1', str(ticket)
        if case == 'receipt-generation': generation = '9' * 5000
        if case == 'receipt-ticket': receipt_ticket = '9' * 5000
        if case == 'unicode-generation': generation = '١'
        if case == 'unicode-ticket': receipt_ticket = '١'
        print(f'RECEIPT {cmd} generation={generation} ticket={receipt_ticket} {label} acknowledged', flush=True)
        if case == 'malformed-duplicate': print('RECEIPT broken', flush=True)
    elif cmd == 'capture 500':
        with wave.open(str(Path(takes) / 'take-001.wav'), 'wb') as w:
            w.setparams((2, 2, 44100, 0, 'NONE', 'not compressed'))
            w.writeframes(b'\x01\x00' * 44100)
        print('CAPTURE take-001.wav values=44100 nonzero=44100', flush=True)
    elif cmd == 'status':
        if not connected:
            print('STATUS disconnected; no live telemetry', flush=True)
            continue
        t, o = str(ticket), str(outcome)
        if ticket and case == 'status-ticket': t = '9' * 5000
        if ticket and case == 'status-outcome': o = '9' * 5000
        ack = 'true' if ticket else 'false'
        print(f'STATUS ready=true idle=true last_ack={ack} ticket={t} outcome={o} (historical receipt; not live telemetry)', flush=True)
'''

source = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name('ecophon_tcp_gui.py')
spec = importlib.util.spec_from_file_location('candidate', source)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def run(case, command, good):
    with tempfile.TemporaryDirectory(prefix='numeric fields ') as temp:
        root = tk.Tk()
        errors = []
        root.report_callback_exception = lambda *args: errors.append(str(args[1]))
        d = mod.Desktop(root, [sys.executable, '-u', '-c', CHILD, case, temp], temp)
        def until(pred):
            end = time.monotonic() + 3
            while not pred() and not errors and time.monotonic() < end:
                root.update()
                time.sleep(.005)
            assert not errors, errors
            assert pred(), 'GUI timeout'
        try:
            until(lambda: d.ready)
            d.buttons['connect'].invoke()
            until(lambda: not d.pending)
            assert d.connected and d.generation == 1
            d.buttons[command].invoke()
            until(lambda: not d.pending and d.audition is None)
            if good:
                assert not d.failed and d.last_ticket == 1
                assert mod.RECEIPT.fullmatch(d.receipt.get())
                assert len(d.files) == int(command.startswith('audition '))
            else:
                assert d.failed and not d.ready and d.generation is None
                assert not mod.RECEIPT.fullmatch(d.receipt.get()) and not d.files
                assert not d.send('rain')
                until(lambda: d.closed and d.p.poll() is not None)
                assert 'restart explicitly' in d.retirement.get()
        finally:
            # Clean up even if the predecessor's Tk callback stopped polling.
            if d.p.poll() is None:
                d.p.kill()
                d.p.wait(timeout=3)
            d.p.stdin.close()
            d.p.stdout.close()
            root.destroy()


cases = ('receipt-generation', 'receipt-ticket', 'unicode-generation', 'unicode-ticket',
         'malformed-duplicate', 'status-ticket', 'status-outcome', 'applied', 'unchanged')
failures = []
for command in ('dry', 'audition dry'):
    for case in cases:
        try:
            run(case, command, case in ('applied', 'unchanged'))
            print('PASS', command, case)
        except AssertionError as exc:
            failures.append((command, case))
            print('FAIL', command, case, str(exc)[:120])
print(f'{2*len(cases)-len(failures)}/{2*len(cases)} PASS')
if failures:
    sys.exit(1)
