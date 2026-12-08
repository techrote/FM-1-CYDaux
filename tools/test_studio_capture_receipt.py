"""Actual loopback Studio HTTP and synthetic console; not virtual target evidence."""
import json
from pathlib import Path
import re
import sys
import tempfile
import threading
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from ecophon_tcp_studio import Backend, server_for

MOCK = r'''
import struct, sys, time, wave
from pathlib import Path
out=Path(sys.argv[1]); phase=sys.argv[2]; kind=sys.argv[3]
active=False; generation=0; ticket=0; outcome=0; take=0
print('COMMANDS play home connect disconnect dry rain capture status quit',flush=True)
for line in sys.stdin:
    c=line.strip()
    with (out/'commands.txt').open('a') as f: f.write(c+'\n')
    if c=='quit': break
    if c=='connect' and not active:
        active=True; generation+=1; ticket=0; outcome=0
        print(f'LINK ready generation={generation}')
    elif c in ('disconnect','play','home'):
        active=False; print('LINK disconnected')
    elif c in ('rain','dry'):
        assert active; ticket+=1; outcome=3 if c=='rain' else 4
        print(f'RECEIPT {c} generation={generation} ticket={ticket} {"APPLIED" if outcome==3 else "UNCHANGED"} acknowledged')
    elif c.startswith('capture '):
        take+=1; count=int(c.split()[1])*88200//1000
        def receipt():
            if kind=='fresh':
                print(f'RECEIPT rain generation={max(1,generation)} ticket={ticket+1} APPLIED acknowledged',flush=True)
            else:
                print(f'RECEIPT rain generation={max(1,generation)+1} ticket={ticket+1} APPLIED acknowledged',flush=True)
        fault=take==2 and phase!='none'
        if fault and phase=='before': receipt()
        name=f'take-{take:03}.wav'
        with wave.open(str(out/name),'wb') as w:
            w.setparams((2,2,44100,0,'NONE','not compressed')); w.writeframes(struct.pack('<h',5)*count)
        print(f'CAPTURE {name} values={count} nonzero={count}',flush=True)
        if fault and phase=='hold':
            (out/'waiting').touch()
            deadline=time.monotonic()+5
            while not (out/'release').exists():
                assert time.monotonic()<deadline
                time.sleep(.01)
        if fault and phase in ('after','hold'): receipt()
    elif c=='status':
        if active:
            print(f'STATUS ready=true idle=true last_ack={str(bool(ticket)).lower()} ticket={ticket} outcome={outcome} (historical receipt; not live telemetry)')
        else: print('STATUS disconnected; no live telemetry')
    sys.stdout.flush()
'''


def run(root, mode, phase, kind):
    takes=root/f'{mode}-{phase}-{kind}'; takes.mkdir()
    backend=Backend([sys.executable,'-u','-c',MOCK,str(takes),phase,kind],takes,timeout=8)
    server=server_for(backend)
    worker=threading.Thread(target=server.serve_forever,kwargs={'poll_interval':.02},daemon=True); worker.start()
    url=f'http://127.0.0.1:{server.server_port}'
    def get(path,expected=200):
        try:
            with urlopen(url+path,timeout=10) as r:
                assert r.status==expected,(path,r.status,expected)
                return r.read()
        except HTTPError as e:
            assert e.code==expected,(path,e.code,expected)
            return e.read()
    def state(): return json.loads(get('/state'))
    def send(command,expected=200):
        req=Request(url+'/command',data=json.dumps({'command':command}).encode(),headers={'Origin':url,'X-Studio-Token':token,'Content-Type':'application/json'})
        try:
            with urlopen(req,timeout=10) as r:
                assert r.status==expected,(command,r.status,expected)
                return json.load(r)
        except HTTPError as e:
            assert e.code==expected,(command,e.code,e.read())
            return json.load(e)
    def commands(): return (takes/'commands.txt').read_text().splitlines()
    def wait(pred):
        deadline=time.monotonic()+3
        while not pred():
            assert time.monotonic()<deadline,'wait timed out'
            time.sleep(.01)
    thread=None; errors=[]
    try:
        token=re.search(r"const token='([0-9a-f]{48})'",get('/').decode())[1]
        wait(lambda:state()['ready'])
        send('play')
        if mode!='standalone':
            send('connect'); assert 'ticket=1 APPLIED' in send('rain')['receipt']
        first=send('capture 100'); saved=get('/takes/take-001.wav'); before=commands()
        command='audition dry' if mode=='compound' else 'capture 500'
        if phase=='hold':
            def request():
                try: send(command,409)
                except BaseException as e: errors.append(e)
            thread=threading.Thread(target=request); thread.start()
            wait(lambda:(takes/'waiting').exists())
            # Reader consumed a WAV record before the terminal status; allow it to run.
            time.sleep(.1)
            assert state()['pending'] and len(state()['takes'])==1,'pending take published'
            get('/takes/take-002.wav',404)
            (takes/'release').touch(); thread.join(10)
            assert not thread.is_alive() and not errors,errors
        else:
            send(command,200 if phase=='none' else 409)
        after=state()
        assert get('/takes/take-001.wav')==saved
        assert commands()==before+(['dry','status'] if mode=='compound' else [])+['capture 500','status']
        assert after['remaining']==first['remaining']-(2 if mode=='compound' else 1)
        if phase=='none':
            assert len(after['takes'])==2
            assert get('/takes/take-002.wav')==(takes/'take-002.wav').read_bytes()
        else:
            assert len(after['takes'])==1 and not after['receipt'],after
            assert not after['manual_available'] and not after['audition_available'],after
            assert (takes/'take-002.wav').is_file(),'disk evidence must be retained'
            get('/takes/take-002.wav',404)
            if mode!='standalone':
                journal=commands(); send('dry',409); send('audition rain',409); assert commands()==journal
            send('disconnect'); send('connect'); assert 'ticket=1 APPLIED' in send('rain')['receipt']
            recovered=send('capture 100'); assert len(recovered['takes'])==2 and recovered['takes'][-1]['name']=='take-003.wav'
            assert get('/takes/take-001.wav')==saved
        print(f'{mode} {phase} {kind} PASS',flush=True)
    finally:
        (takes/'release').touch()
        if thread: thread.join(10)
        server.shutdown(); server.server_close(); worker.join(5); backend.close()


if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='studio capture receipt ') as d:
        root=Path(d)
        if '--negative' in sys.argv:
            run(root,'connected','before','fresh')
        else:
            for mode in ('standalone','connected','compound'):
                run(root,mode,'none','fresh')
                for phase in ('before','after','hold'):
                    for kind in ('fresh','stale'):
                        run(root,mode,phase,kind)
