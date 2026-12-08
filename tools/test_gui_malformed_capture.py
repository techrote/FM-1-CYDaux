"""Atomic desktop publication: real Tk widgets, injected console records and PCM."""
import importlib.util
import io
import json
import struct
import sys
import tempfile
import tkinter as tk
import wave
from pathlib import Path
from types import SimpleNamespace

source = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name('ecophon_tcp_gui.py')
spec = importlib.util.spec_from_file_location('candidate', source)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
DIS = 'STATUS disconnected; no live telemetry'
ACK = 'STATUS ready=true idle=true last_ack=true ticket=1 outcome=3 (historical receipt; not live telemetry)'
root = tk.Tk()
root.withdraw()
rows = []
try:
    with tempfile.TemporaryDirectory(prefix='cydaux malformed capture ') as directory:
        for route in ('standalone', 'connected', 'compound'):
            for bad in (None, 'CAPTURE truncated', 'CAPTURE take-002.wav values=44032',
                        'CAPTURE take-002.wav values=44032 nonzero=44032 trailing',
                        'CAPTURE ../take-002.wav values=44032 nonzero=44032'):
                for position in ('before', 'after') if bad else ('after',):
                    takes = Path(tempfile.mkdtemp(dir=directory))
                    d = mod.Desktop.__new__(mod.Desktop)
                    d.root, d.takes, d.p = root, takes, SimpleNamespace(stdin=io.StringIO())
                    d.ready, d.connected = True, route != 'standalone'
                    d.pending = d.closed = d.failed = False
                    d.closing = d.command_deadline = d.capture_request = d.edit_request = d.audition = None
                    d.command_timeout, d.remaining, d.files = 120, 120, {}
                    d.generation, d.last_ticket = (1 if d.connected else None), 0
                    for key in ('receipt', 'status', 'notice', 'retirement'):
                        setattr(d, key, tk.StringVar(master=root))
                    d.listbox = tk.Listbox(root)
                    def make_take(name, n):
                        with wave.open(str(takes / name), 'wb') as w:
                            w.setnchannels(2); w.setsampwidth(2); w.setframerate(44100)
                            w.writeframes(struct.pack('<h', 1) * n)
                        return f'CAPTURE {name} values={n} nonzero={n}'
                    status = ACK if d.connected else DIS
                    assert d.send('capture 100')
                    d.consume(make_take('take-001.wav', 8704)); d.consume(status)
                    prior = (takes / 'take-001.wav').read_bytes()
                    label = d.listbox.get(0)
                    assert len(d.files) == 1
                    if route == 'compound':
                        assert d.start_audition('dry')
                        d.consume('RECEIPT dry generation=1 ticket=1 APPLIED acknowledged'); d.consume(ACK)
                    else:
                        assert d.send('capture 500')
                    record = make_take('take-002.wav', 44032)
                    if bad and position == 'before': d.consume(bad)
                    d.consume(record)
                    if bad and position == 'after': d.consume(bad)
                    assert len(d.files) == 1
                    d.consume(status)
                    published = 'take-002.wav' in d.files
                    assert d.listbox.size() == 1 + published
                    assert d.listbox.get(0) == label and (takes / 'take-001.wav').read_bytes() == prior
                    assert d.capture_request is None and d.audition is None and not d.pending
                    if route == 'compound' and published:
                        assert d.listbox.get(1).endswith('DRY APPLIED')
                    assert d.send('capture 100')
                    d.consume(make_take('take-003.wav', 8704)); d.consume(status)
                    assert 'take-003.wav' in d.files
                    expected = ['capture 100'] + (['dry', 'capture 500'] if route == 'compound' else ['capture 500']) + ['capture 100']
                    assert d.p.stdin.getvalue().splitlines()[::2] == expected
                    rows.append({'route': route, 'bad': bad, 'position': position,
                                 'published': published, 'pass': published == (bad is None)})
                    d.listbox.destroy()
finally:
    root.destroy()
print(json.dumps(rows, sort_keys=True))
passed = sum(r['pass'] for r in rows)
print(f'{passed}/{len(rows)} PASS')
assert passed == len(rows)
