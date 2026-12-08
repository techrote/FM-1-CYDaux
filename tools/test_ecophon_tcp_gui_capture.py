"""Changed-scope witness using actual Tk widgets and injected console events.
Pass the full candidate file as argv[1] to repeat against the full source.
"""
import importlib.util, io, sys, tempfile, tkinter as tk, wave, struct, json
from pathlib import Path
from types import SimpleNamespace
source = Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).with_name('ecophon_tcp_gui.py')
spec=importlib.util.spec_from_file_location('candidate', source); mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
root=tk.Tk(); root.withdraw()
rows=[]
DIS='STATUS disconnected; no live telemetry'
ACK='STATUS ready=true idle=true last_ack=true ticket=1 outcome=3 (historical receipt; not live telemetry)'
with tempfile.TemporaryDirectory(prefix='cydaux tk witness ') as directory:
    base=Path(directory)
    for route in ('standalone','connected','compound'):
        for scenario,count in [('correct',44032),('short',8704),('long',88576),('lower-bound',43332),('upper-bound',44868),('outside',44870),('duplicate',44032),('refusal',44032),('missing',44032),('unsolicited',44032),('invalid-pcm',44032)]:
            takes=base/(route+'-'+scenario); takes.mkdir()
            d=mod.Desktop.__new__(mod.Desktop)
            d.root=root; d.takes=takes; d.p=SimpleNamespace(stdin=io.StringIO())
            d.ready=True; d.connected=route!='standalone'; d.pending=d.closed=d.failed=False; d.closing=None
            d.command_timeout=120; d.command_deadline=None; d.capture_request=None; d.remaining=120; d.files={}
            d.generation=1 if d.connected else None; d.last_ticket=0; d.audition=None
            for key in ('receipt','status','notice','retirement'): setattr(d,key,tk.StringVar(master=root))
            d.listbox=tk.Listbox(root)
            def make_take(name, n):
                path=takes/name
                with wave.open(str(path),'wb') as w:
                    w.setnchannels(2); w.setsampwidth(2); w.setframerate(44100); w.writeframes(struct.pack('<h',1)*n)
                return f'CAPTURE {name} values={n} nonzero={n}'
            # Establish a previously verified take and record identity before the trial.
            prior=make_take('take-001.wav',8704)
            assert d.send('capture 100'); d.consume(prior); d.consume(ACK if d.connected else DIS)
            assert len(d.files)==1
            prior_bytes=(takes/'take-001.wav').read_bytes(); prior_label=d.listbox.get(0)
            if scenario=='unsolicited':
                assert d.send('play')
            elif route=='compound':
                assert d.start_audition('dry'); d.consume('RECEIPT dry generation=1 ticket=1 APPLIED acknowledged'); d.consume(ACK)
                assert d.pending
            else: assert d.send('capture 500')
            event=make_take('take-002.wav',count)
            if scenario=='invalid-pcm': event=event.rsplit('=',1)[0]+'=0'
            if scenario!='missing': d.consume(event)
            assert len(d.files)==1, (route,scenario,'published prematurely')
            if scenario=='duplicate': d.consume(event)
            if scenario=='refusal': d.consume('REFUSED capture unavailable')
            d.consume(ACK if d.connected else DIS)
            good=scenario in ('correct','lower-bound','upper-bound')
            assert len(d.files)==1+good,(route,scenario,d.files,d.notice.get())
            assert d.listbox.size()==1+good
            assert d.listbox.get(0)==prior_label and (takes/'take-001.wav').read_bytes()==prior_bytes
            assert d.capture_request is None and not d.pending and d.audition is None
            if good and route=='compound': assert d.listbox.get(1).endswith('DRY APPLIED') and d.listbox.curselection()==(1,)
            # Explicit next capture remains possible; no replay or auto reconnect.
            expected=120-1-(2 if route=='compound' and scenario!='unsolicited' else 1)
            assert d.remaining==expected,(route,scenario,d.remaining,expected)
            assert d.send('capture 100'); d.consume(make_take('take-003.wav',8704)); d.consume(ACK if d.connected else DIS)
            assert len(d.files)==2+good
            assert d.remaining==expected-1
            writes=d.p.stdin.getvalue().splitlines()[::2]
            assert writes==['capture 100']+(['play'] if scenario=='unsolicited' else ['dry','capture 500'] if route=='compound' else ['capture 500'])+['capture 100']
            rows.append({'route':route,'case':scenario,'published':good,'explicit_recovery':True})
            d.listbox.destroy()
root.destroy()
print(json.dumps(rows,sort_keys=True)); print(f'{len(rows)}/{len(rows)} PASS')
