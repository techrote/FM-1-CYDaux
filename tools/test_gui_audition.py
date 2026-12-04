#!/usr/bin/env python3
"""Actual Tk buttons + synthetic console/PCM; not actual virtual target evidence."""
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
        g+=1; ticket=0; active=True; outcome=0
        print(f'LINK ready generation={g}',flush=True)
    elif cmd=='disconnect':
        active=False; print('LINK disconnected',flush=True)
    elif cmd in ('rain','dry'):
        ticket+=1; outcome=3 if cmd=='rain' else 4
        if mode=='retired':
            active=False; print('LINK disconnected',flush=True)
            print('REFUSED intervention outcome unknown: retirement; no replay; connect explicitly',flush=True)
        else:
            gesture=('dry' if cmd=='rain' else 'rain') if mode=='wrong' else cmd
            k=ticket-1 if mode=='stale' else ticket
            print(f'RECEIPT {gesture} generation={g} ticket={k} '+('APPLIED' if outcome==3 else 'UNCHANGED')+' acknowledged',flush=True)
    elif cmd=='capture 500':
        takes+=1; name=f'take-{takes:03}.wav'
        if mode!='missing':
            with wave.open(str(out/name),'wb') as w:
                w.setparams((2,2,44100,0,'NONE','not compressed'))
                w.writeframes(struct.pack('<h',7)*44100)
            print(f'CAPTURE {name} values=44100 nonzero=44100',flush=True)
    elif cmd=='status':
        if active:
            k=ticket+1 if mode=='bad-status' and ticket else ticket
            print(f'STATUS ready=true idle=true last_ack={str(ticket>0).lower()} ticket={k} outcome={outcome} (historical receipt; not live telemetry)',flush=True)
        else: print('STATUS disconnected; no live telemetry',flush=True)
'''

def exercise(mode):
    with tempfile.TemporaryDirectory(prefix='audition fixture ') as d:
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
        try:
            until(lambda:gui.ready)
            assert str(gui.buttons['audition rain']['state'])=='disabled'
            action('connect'); action('audition rain')
            lines=(out/'commands.txt').read_text().splitlines()
            assert lines.count('rain')==1 and lines.count('connect')==1
            if mode=='ok':
                assert lines.count('capture 500')==1
                assert gui.listbox.get(0).endswith('RAIN APPLIED')
                assert gui.listbox.curselection()==(0,)
                action('audition dry')
                assert gui.listbox.get(1).endswith('DRY UNCHANGED')
                assert len(gui.files)==2 and gui.listbox.curselection()==(1,)
                assert all(x[1:]==(44100,44100) for x in gui.files.values())
                action('disconnect')
                assert not gui.start_audition('rain')
                action('connect'); action('audition rain')
                assert gui.listbox.get(2).endswith('RAIN APPLIED')
                gui.remaining=1; until(lambda:str(gui.buttons['audition dry']['state'])=='disabled')
                assert not gui.start_audition('dry')
                lines=(out/'commands.txt').read_text().splitlines()
                assert lines.count('rain')==2 and lines.count('dry')==1 and lines.count('capture 500')==3
            else:
                assert 'Audition incomplete' in gui.notice.get()
                assert lines.count('capture 500')==(1 if mode=='missing' else 0),lines
                assert not gui.files
                if mode=='retired':
                    assert 'outcome unknown' in gui.retirement.get()
                    assert not gui.connected
            gui.close(); until(lambda:gui.closed)
            assert gui.p.wait(timeout=5)==0
        finally:
            if gui.p.poll() is None: gui.p.kill(); gui.p.wait(timeout=5)
            gui.p.stdout.close()
            try: root.destroy()
            except tk.TclError: pass
    print('PASS',mode)

if __name__=='__main__':
    for mode in ('ok','wrong','stale','bad-status','retired','missing'): exercise(mode)
