"""Tk manual edit receipt correlation; injected console records, no target claim."""
import importlib.util
import io
import json
from pathlib import Path
import sys
import tkinter as tk
from types import SimpleNamespace

source = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name('ecophon_tcp_gui.py')
spec = importlib.util.spec_from_file_location('candidate', source)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
root = tk.Tk()
root.withdraw()
rows = []


def status(ticket=1, outcome=3):
    return f'STATUS ready=true idle=true last_ack=true ticket={ticket} outcome={outcome} (historical receipt; not live telemetry)'


def receipt(gesture='dry', generation=1, ticket=1, outcome='APPLIED'):
    return f'RECEIPT {gesture} generation={generation} ticket={ticket} {outcome} acknowledged'


def desktop():
    d = mod.Desktop.__new__(mod.Desktop)
    d.p = SimpleNamespace(stdin=io.StringIO())
    d.ready = d.connected = True
    d.pending = d.closed = d.failed = False
    d.closing = None
    d.command_timeout = 120
    d.command_deadline = None
    d.capture_request = d.edit_request = d.audition = None
    d.remaining = 120
    d.generation, d.last_ticket = 1, 0
    d.generation_highwater = 1
    d.connect_pending = False
    for key in ('receipt', 'status', 'notice', 'retirement'):
        setattr(d, key, tk.StringVar(master=root))
    # The manual scope cannot invoke capture or compound completion.
    d.finish_capture = d.finish_audition = lambda _: None
    return d


cases = {
    'applied': ([receipt()], status(), True),
    'unchanged': ([receipt(outcome='UNCHANGED')], status(outcome=4), True),
    'wrong-gesture': ([receipt('rain')], status(), False),
    'wrong-generation': ([receipt(generation=2)], status(), False),
    'wrong-ticket': ([receipt(ticket=2)], status(ticket=2), False),
    'wrong-status-ticket': ([receipt()], status(ticket=2), False),
    'wrong-status-outcome': ([receipt()], status(outcome=4), False),
    'missing-status-ack': ([receipt()], 'STATUS ready=true idle=true last_ack=false ticket=0 outcome=0 (historical receipt; not live telemetry)', False),
    'missing-receipt': ([], status(), False),
    'duplicate': ([receipt(), receipt()], status(), False),
    'refusal': ([receipt(), 'REFUSED intervention outcome unknown: timeout'], status(), False),
    'generation-change': ([receipt(), 'LINK ready generation=2'], status(), False),
    'retired': ([receipt(), 'LINK disconnected'], 'STATUS disconnected; no live telemetry', False),
}
try:
    for gesture in ('dry', 'rain'):
        for name, (records, terminal, good) in cases.items():
            d = desktop()
            assert d.send(gesture)
            for line in records:
                # Mirror the cases for RAIN without changing wrong-gesture semantics.
                if gesture == 'rain' and line.startswith('RECEIPT '):
                    line = line.replace('RECEIPT dry ', 'RECEIPT rain ') if 'RECEIPT dry ' in line else line.replace('RECEIPT rain ', 'RECEIPT dry ')
                d.consume(line)
                assert not mod.RECEIPT.fullmatch(d.receipt.get()), (gesture, name, 'premature receipt')
            d.consume(terminal)
            assert bool(mod.RECEIPT.fullmatch(d.receipt.get())) == good, (gesture, name, d.receipt.get())
            assert d.edit_request is None and not d.pending
            assert d.remaining == 119 and d.p.stdin.getvalue() == gesture + '\nstatus\n'
            if good:
                assert d.generation == 1 and d.last_ticket == 1
                assert d.send(gesture)
                d.consume(receipt(gesture, ticket=2))
                d.consume(status(ticket=2))
                assert d.last_ticket == 2 and mod.RECEIPT.fullmatch(d.receipt.get())
            else:
                assert d.generation is None and not d.send(gesture)
                assert d.remaining == 119
                assert d.send('disconnect')
                d.consume('LINK disconnected'); d.consume('STATUS disconnected; no live telemetry')
                assert d.send('connect')
                d.consume('LINK ready generation=3'); d.consume('STATUS ready=true idle=true last_ack=false ticket=0 outcome=0 (historical receipt; not live telemetry)')
                assert d.send(gesture)
                d.consume(receipt(gesture, generation=3)); d.consume(status())
                assert d.generation == 3 and d.last_ticket == 1 and mod.RECEIPT.fullmatch(d.receipt.get())
            rows.append([gesture, name, good])
    d = desktop()
    d.consume(receipt())
    assert not mod.RECEIPT.fullmatch(d.receipt.get()) and not d.send('dry')
    rows.append(['unsolicited', 'excluded', True])
    d = desktop()
    assert d.send('play')
    d.consume(receipt()); d.consume(status())
    assert not mod.RECEIPT.fullmatch(d.receipt.get()) and not d.send('dry')
    rows.append(['wrong-command', 'excluded', True])
finally:
    root.destroy()
print(json.dumps(rows, sort_keys=True))
print(f'{len(rows)}/{len(rows)} PASS')
