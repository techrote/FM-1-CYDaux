#!/usr/bin/env python3
"""Tk + actual subprocess timeout/EOF witness; synthetic console, not target evidence."""
from pathlib import Path
import sys
import tempfile
import time
import tkinter as tk
from ecophon_tcp_gui import Desktop

MOCK = r'''
import sys, time, wave, struct
from pathlib import Path
out=Path(sys.argv[1]); mode=sys.argv[2]; active=False; ticket=0
print('COMMANDS play home connect disconnect dry rain capture status quit',flush=True)
for line in sys.stdin:
    cmd=line.strip()
    with (out/'commands.txt').open('a') as f: f.write(cmd+'\n')
    if cmd=='quit': break
    if cmd=='connect':
        active=True; ticket=0; print('LINK ready generation=1',flush=True)
    elif cmd=='rain':
        ticket+=1
        print(f'RECEIPT rain generation=1 ticket={ticket} APPLIED acknowledged',flush=True)
    elif cmd=='capture 100':
        with wave.open(str(out/'take-001.wav'),'wb') as w:
            w.setparams((2,2,44100,0,'NONE','not compressed'))
            w.writeframes(struct.pack('<h',7)*8820)
        print('CAPTURE take-001.wav values=8820 nonzero=8820',flush=True)
    elif cmd=='dry':
        if mode=='eof': break
        time.sleep(10)
    elif cmd=='status':
        if active and ticket:
            print(f'STATUS ready=true idle=true last_ack=true ticket={ticket} outcome=3 (historical receipt; not live telemetry)',flush=True)
        else:
            print('STATUS ready=true idle=true last_ack=false ticket=0 outcome=0 (historical receipt; not live telemetry)' if active else 'STATUS disconnected; no live telemetry',flush=True)
'''


def exercise(mode):
    with tempfile.TemporaryDirectory(prefix='desktop timeout ') as d:
        out=Path(d)
        root=tk.Tk(); desktop=Desktop(root,[sys.executable,'-u','-c',MOCK,str(out),mode],out)
        # Shorten only the test's deadline; production defaults to 120 seconds.
        desktop.command_timeout=.20
        def until(pred, seconds=3):
            deadline=time.monotonic()+seconds
            while not pred():
                root.update(); time.sleep(.01)
                assert time.monotonic()<deadline, 'controller did not settle'
            root.update()
        def action(cmd):
            assert str(desktop.buttons[cmd]['state'])=='normal',cmd
            desktop.buttons[cmd].invoke()
            until(lambda:not desktop.pending)
        try:
            until(lambda:desktop.ready)
            action('connect'); action('rain')
            assert 'ticket=1 APPLIED' in desktop.receipt.get()
            action('capture 100')
            assert desktop.files['take-001.wav'][2]==8820
            assert str(desktop.buttons['dry']['state'])=='normal'
            desktop.buttons['dry'].invoke()
            until(lambda:not desktop.pending,1.5)
            assert not desktop.ready and not desktop.connected
            assert 'outcome unknown' in desktop.retirement.get().lower()
            assert 'No acknowledged receipt'==desktop.receipt.get()
            assert all(str(b['state'])=='disabled' for b in desktop.buttons.values())
            assert desktop.files['take-001.wav'][2]==8820
            before=(out/'commands.txt').read_text()
            # A delayed record already queued by the reader must not revive the terminal session.
            desktop.events.put('LINK ready generation=99')
            desktop.events.put('RECEIPT dry generation=1 ticket=2 APPLIED acknowledged')
            desktop.events.put('STATUS ready=true idle=true last_ack=true ticket=2 outcome=3 (historical receipt; not live telemetry)')
            until(lambda:desktop.events.empty())
            assert not desktop.ready and not desktop.connected and not desktop.pending
            assert desktop.receipt.get()=='No acknowledged receipt'
            assert not desktop.send('connect') and not desktop.send('dry')
            assert (out/'commands.txt').read_text()==before
            assert before.splitlines().count('dry')==1
            until(lambda:desktop.p.poll() is not None)
            print(f'PASS {mode}: terminal unknown outcome, late records ignored, prior verified take preserved, no replay')
        finally:
            if desktop.p.poll() is None:
                desktop.p.kill(); desktop.p.wait(timeout=5)
            desktop.p.stdout.close();desktop.p.stdin.close()
            root.destroy()


if __name__=='__main__':
    for mode in ('stall','eof'): exercise(mode)
