#!/usr/bin/env python3
"""Actual Tk and subprocess pipes, synthetic console/PCM; no FM-1 target claim."""
from pathlib import Path
import sys
import tempfile
import time
import tkinter as tk
from ecophon_tcp_gui import Desktop

MOCK = r'''
import sys, wave, struct
from pathlib import Path
out=Path(sys.argv[1]); mode=sys.argv[2]; g=0; ticket=0; active=False; takes=0; outcome=0
print('COMMANDS play home connect disconnect dry rain capture status quit',flush=True)
for line in sys.stdin:
    cmd=line.strip()
    with (out/'commands.txt').open('a') as f: f.write(cmd+'\n')
    if cmd=='quit': break
    if cmd=='connect':
        if active:
            print('LINK already connected',flush=True)
        else:
            g+=1; ticket=0; active=True; outcome=0
            if mode=='stale' and g==2:
                print('LINK ready generation=1',flush=True)
            elif mode=='missing' and g==1:
                pass
            elif mode=='invalid' and g==1:
                print('LINK ready generation=4294967296',flush=True)
            else:
                print(f'LINK ready generation={g}',flush=True)
                if mode=='duplicate' and g==1: print(f'LINK ready generation={g}',flush=True)
    elif cmd=='disconnect':
        active=False; print('LINK disconnected',flush=True)
    elif cmd in ('rain','dry'):
        ticket+=1; outcome=3
        if mode=='edit' and g==1: print('LINK ready generation=99',flush=True)
        print(f'RECEIPT {cmd} generation={g} ticket={ticket} APPLIED acknowledged',flush=True)
    elif cmd.startswith('capture '):
        takes+=1; name=f'take-{takes:03}.wav'; count=int(cmd.split()[1])*88200//1000
        with wave.open(str(out/name),'wb') as w:
            w.setparams((2,2,44100,0,'NONE','not compressed'))
            w.writeframes(struct.pack('<h',7)*count)
        print(f'CAPTURE {name} values={count} nonzero={count}',flush=True)
        if mode=='capture' and g==1: print('LINK ready generation=99',flush=True)
    elif cmd=='status':
        if active:
            print(f'STATUS ready=true idle=true last_ack={str(ticket>0).lower()} ticket={ticket} outcome={outcome} (historical receipt; not live telemetry)',flush=True)
        else: print('STATUS disconnected; no live telemetry',flush=True)
'''


def exercise(mode):
    with tempfile.TemporaryDirectory(prefix='generation fixture ') as d:
        out=Path(d); root=tk.Tk(); gui=Desktop(root,[sys.executable,'-u','-c',MOCK,str(out),mode],out)
        def until(pred):
            deadline=time.monotonic()+4
            while not pred():
                root.update(); time.sleep(.01)
                assert time.monotonic()<deadline, 'controller did not settle'
            root.update()
        def action(cmd):
            assert str(gui.buttons[cmd]['state'])=='normal',cmd
            gui.buttons[cmd].invoke()
            until(lambda:not gui.pending and gui.audition is None)
        def inject(line):
            gui.events.put(line); until(lambda:gui.events.empty())
        def blocked():
            assert gui.generation is None
            assert str(gui.buttons['rain']['state'])=='disabled'
            assert not gui.send('rain') and not gui.start_audition('dry')
        try:
            until(lambda:gui.ready)
            if mode=='unsolicited':
                inject('LINK ready generation=99'); blocked()
            action('connect')
            if mode in ('duplicate','missing','invalid'):
                if mode=='missing': inject('LINK ready generation=1')
                blocked()
            else:
                assert gui.generation==1
                if mode=='edit':
                    action('rain'); blocked()
                elif mode=='capture':
                    action('capture 100'); blocked(); assert not gui.files
                elif mode=='stale':
                    action('disconnect'); action('connect'); blocked()
                elif mode=='after-edit':
                    action('rain'); assert gui.last_ticket==1
                    inject('LINK ready generation=99'); blocked(); assert gui.last_ticket==1
                elif mode=='normal':
                    action('rain'); action('connect'); assert gui.generation==1 and gui.last_ticket==1
                    action('audition dry'); assert gui.last_ticket==2 and len(gui.files)==1
            action('disconnect'); action('connect')
            assert gui.generation==(3 if mode=='stale' else 2)
            action('rain'); assert gui.last_ticket==1 and 'APPLIED acknowledged' in gui.receipt.get()
            action('capture 100'); assert list(gui.files.values())[-1][1:]==(8820,8820)
            commands=(out/'commands.txt').read_text().splitlines()
            assert commands.count('rain')==(2 if mode in ('edit','after-edit','normal') else 1)
            gui.close(); until(lambda:gui.closed)
            assert gui.p.wait(timeout=5)==0
        finally:
            if gui.p.poll() is None: gui.p.kill(); gui.p.wait(timeout=5)
            gui.p.stdout.close()
            if not gui.p.stdin.closed: gui.p.stdin.close()
            try: root.destroy()
            except tk.TclError: pass
    print('PASS',mode)


if __name__=='__main__':
    modes=('normal','unsolicited','duplicate','missing','invalid','stale','edit','capture','after-edit')
    for mode in (sys.argv[1:] or modes): exercise(mode)
