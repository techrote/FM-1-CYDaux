"""Compound edit/capture correlation: actual Tk, injected console records."""
import importlib.util
import io
import json
from pathlib import Path
import struct
import sys
import tempfile
import tkinter as tk
from types import SimpleNamespace
import wave

source = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name('ecophon_tcp_gui.py')
spec = importlib.util.spec_from_file_location('candidate', source)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
root = tk.Tk()
root.withdraw()
rows = []


def status(ticket=1, outcome=3):
    return f'STATUS ready=true idle=true last_ack=true ticket={ticket} outcome={outcome} (historical receipt; not live telemetry)'


def receipt(gesture, generation=1, ticket=1, outcome='APPLIED'):
    return f'RECEIPT {gesture} generation={generation} ticket={ticket} {outcome} acknowledged'


def desktop(takes):
    d = mod.Desktop.__new__(mod.Desktop)
    d.takes = takes
    d.p = SimpleNamespace(stdin=io.StringIO())
    d.ready = d.connected = True
    d.pending = d.closed = d.failed = False
    d.closing = None
    d.command_timeout = 120
    d.command_deadline = None
    d.capture_request = d.edit_request = d.audition = None
    d.remaining = 120
    d.files = {}
    d.generation, d.last_ticket = 1, 0
    d.generation_highwater = 1
    d.connect_pending = False
    for key in ('receipt', 'status', 'notice', 'retirement'):
        setattr(d, key, tk.StringVar(master=root))
    d.listbox = tk.Listbox(root)
    return d


def take(takes):
    with wave.open(str(takes / 'take-001.wav'), 'wb') as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(44100)
        w.writeframes(struct.pack('<h', 1) * 44032)
    return 'CAPTURE take-001.wav values=44032 nonzero=44032'


try:
    with tempfile.TemporaryDirectory() as folder:
        takes = Path(folder)
        event = take(takes)
        for gesture, other in [('dry', 'rain'), ('rain', 'dry')]:
            r = receipt(gesture)
            cases = [
                ('applied', [r], status(), True),
                ('unchanged', [receipt(gesture, outcome='UNCHANGED')], status(outcome=4), True),
                ('wrong-gesture', [receipt(other)], status(), False),
                ('wrong-generation', [receipt(gesture, generation=2)], status(), False),
                ('wrong-ticket', [receipt(gesture, ticket=2)], status(ticket=2), False),
                ('wrong-status', [r], status(ticket=2), False),
                ('wrong-outcome', [r], status(outcome=4), False),
                ('missing', [], status(), False),
                ('duplicate', [r, r], status(), False),
                ('refused', [r, 'REFUSED intervention outcome unknown: timeout'], status(), False),
                ('retired', [r, 'LINK disconnected'], 'STATUS disconnected; no live telemetry', False),
            ]
            for name, records, terminal, good in cases:
                d = desktop(takes)
                assert d.start_audition(gesture)
                for line in records:
                    d.consume(line)
                    assert not mod.RECEIPT.fullmatch(d.receipt.get()), (gesture, name, 'premature receipt')
                    assert d.last_ticket == 0, (gesture, name, 'premature ticket')
                    assert d.remaining == 119
                d.consume(terminal)
                assert bool(mod.RECEIPT.fullmatch(d.receipt.get())) == good
                if good:
                    assert d.last_ticket == 1 and d.pending and d.remaining == 118
                    d.consume(event)
                    assert not d.files
                    d.consume(terminal)
                    assert len(d.files) == 1 and d.listbox.curselection() == (0,)
                    assert d.listbox.get(0).endswith(gesture.upper() + (' UNCHANGED' if name == 'unchanged' else ' APPLIED'))
                else:
                    assert d.generation is None and not d.start_audition(gesture)
                    assert not d.send(gesture) and d.remaining == 119
                    assert not d.files and not d.pending
                assert d.audition is None
                assert d.p.stdin.getvalue() == gesture + '\nstatus\n' + ('capture 500\nstatus\n' if good else '')
                rows.append([gesture, name, good])
                d.listbox.destroy()
            for name, bad in [('duplicate-during-capture', r), ('new-ticket-during-capture', receipt(other, ticket=2))]:
                d = desktop(takes)
                assert d.start_audition(gesture)
                d.consume(r)
                d.consume(status())
                d.consume(event)
                d.consume(bad)
                d.consume(status())
                assert not d.files and d.last_ticket == 1 and d.generation is None
                assert not mod.RECEIPT.fullmatch(d.receipt.get()) and not d.send(gesture)
                assert d.audition is None and not d.pending and d.remaining == 118
                assert d.send('disconnect')
                d.consume('LINK disconnected')
                d.consume('STATUS disconnected; no live telemetry')
                assert d.send('connect')
                d.consume('LINK ready generation=3')
                d.consume('STATUS ready=true idle=true last_ack=false ticket=0 outcome=0 (historical receipt; not live telemetry)')
                assert d.start_audition(gesture)
                d.consume(receipt(gesture, generation=3))
                d.consume(status())
                d.consume(event)
                d.consume(status())
                assert len(d.files) == 1 and d.last_ticket == 1 and d.generation == 3
                assert d.p.stdin.getvalue().splitlines()[::2] == [gesture, 'capture 500', 'disconnect', 'connect', gesture, 'capture 500']
                rows.append([gesture, name, False])
                d.listbox.destroy()
finally:
    root.destroy()
print(json.dumps(rows, sort_keys=True))
print(f'{len(rows)}/{len(rows)} PASS')
