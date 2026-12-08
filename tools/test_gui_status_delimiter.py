"""Real Tk desktop/buttons and disposable subprocess; synthetic console/PCM only."""
import sys
import tempfile
import time
import tkinter as tk
from pathlib import Path
from ecophon_tcp_gui import Desktop

MOCK = r'''
import sys, struct, wave
from pathlib import Path
root=Path(sys.argv[1]); target=sys.argv[2]; variant=sys.argv[3]
active=False; ticket=0; count=0; last=''; armed=False
print('COMMANDS play home connect disconnect dry rain capture status quit', flush=True)
for line in sys.stdin:
    cmd=line.strip()
    with (root/'journal').open('a') as journal: journal.write(cmd+'\n')
    if cmd=='quit': break
    if cmd=='connect':
        active=True; print('LINK ready generation=1')
    elif cmd in ('dry','rain'):
        ticket+=1; print(f'RECEIPT {cmd} generation=1 ticket={ticket} APPLIED acknowledged')
    elif cmd.startswith('capture '):
        count+=1; n=int(cmd.split()[1])*88200//1000; name=f'take-{count:03}.wav'
        with wave.open(str(root/name),'wb') as w:
            w.setparams((2,2,44100,0,'NONE','not compressed')); w.writeframes(struct.pack('<h',7)*n)
        print(f'CAPTURE {name} values={n} nonzero={n}')
    if cmd!='status':
        last=cmd
        if count>=1 and cmd==target and cmd!='capture 100': armed=True
    elif armed and variant.startswith('unicode-'):
        digits=lambda n: ''.join(chr(0x660+int(c)) for c in str(n))
        t=digits(ticket) if variant=='unicode-ticket' else str(ticket)
        outcome=3 if ticket else 0
        o=digits(outcome) if variant=='unicode-outcome' else str(outcome)
        print(f'STATUS ready=true idle=true last_ack={str(ticket>0).lower()} ticket={t} outcome={o} (historical receipt; not live telemetry)'); armed=False
    elif armed and variant!='valid':
        print({'truncated':'STATUS ready=true','unrelated':'STATUS arbitrary','trailing':'STATUS ready=true idle=true last_ack=false ticket=0 outcome=0 trailing'}[variant]); armed=False
    elif active:
        print(f'STATUS ready=true idle=true last_ack={str(ticket>0).lower()} ticket={ticket} outcome={3 if ticket else 0} (historical receipt; not live telemetry)')
    else: print('STATUS disconnected; no live telemetry')
    sys.stdout.flush()
'''


def run(command, variant, connected, negative):
    with tempfile.TemporaryDirectory(prefix='Tk status delimiter ') as d:
        path=Path(d); root=tk.Tk(); root.withdraw()
        target='rain' if command=='audition rain' else ('capture 500' if command=='audition dry' else command)
        desktop=Desktop(root,[sys.executable,'-u','-c',MOCK,d,target,variant],path)
        def until(predicate):
            deadline=time.monotonic()+4
            while not predicate():
                root.update(); time.sleep(.005)
                assert time.monotonic()<deadline, (command,variant,desktop.status.get())
            root.update()
        def action(cmd):
            assert str(desktop.buttons[cmd]['state'])=='normal',cmd
            desktop.buttons[cmd].invoke(); until(lambda:not desktop.pending)
        try:
            until(lambda:desktop.ready)
            if connected: action('connect')
            action('capture 100'); assert set(desktop.files)=={'take-001.wav'}
            prior=(path/'take-001.wav').read_bytes(); before=desktop.listbox.get(0)
            action(command)
            bad=variant!='valid'
            if bad and not negative:
                until(lambda:desktop.closed)
                assert desktop.failed and not desktop.ready and not desktop.connected
                assert 'Malformed terminal status' in desktop.retirement.get()
                assert set(desktop.files)=={'take-001.wav'} and desktop.listbox.size()==1
                assert all(str(b['state'])=='disabled' for b in desktop.buttons.values())
                assert not desktop.send('capture 1000') and not desktop.start_audition('dry')
                assert desktop.capture_request is desktop.edit_request is desktop.audition is None
            elif bad:
                assert not desktop.failed and desktop.ready
                if command=='capture 500': assert set(desktop.files)=={'take-001.wav','take-002.wav'}
                assert str(desktop.buttons['capture 1000']['state'])=='normal'
            else:
                assert not desktop.failed and desktop.ready
                if command in ('capture 500','audition rain','audition dry'):
                    assert set(desktop.files)=={'take-001.wav','take-002.wav'}
                if command in ('rain','audition rain','audition dry'):
                    assert 'ticket=1 APPLIED acknowledged' in desktop.receipt.get()
            assert desktop.listbox.get(0)==before and (path/'take-001.wav').read_bytes()==prior
            expected=(['connect','status'] if connected else [])+['capture 100','status']
            expected += [command.split()[-1] if command.startswith('audition ') else command,'status']
            if command=='audition dry' or (command=='audition rain' and (not bad or (negative and variant.startswith('unicode-')))): expected+=['capture 500','status']
            assert (path/'journal').read_text().splitlines()==expected
            if bad and command in ('capture 500','audition dry'): assert (path/'take-002.wav').is_file()
            print(command,variant,'connected' if connected else 'standalone','NEGATIVE REPRODUCED' if bad and negative else 'PASS',flush=True)
        finally:
            if desktop.p.poll() is None:
                desktop.p.kill(); desktop.p.wait(timeout=5)
            desktop.p.stdin.close(); desktop.p.stdout.close()
            root.destroy()


if __name__=='__main__':
    negative='--negative' in sys.argv
    for command, connected in [('capture 500',False),('capture 500',True),('play',False),('rain',True),('audition rain',True),('audition dry',True)]:
        for variant in ('valid','truncated','unrelated','trailing','unicode-ticket','unicode-outcome'):
            run(command,variant,connected,negative)
