"""Command-level publication: real loopback HTTP and synthetic console/PCM."""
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
out=Path(sys.argv[1]); fault=sys.argv[2]
active=False; generation=0; ticket=0; outcome=0; take=0; captures=0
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
        ticket+=1; outcome=3 if c=='rain' else 4
        print(f'RECEIPT {c} generation={generation} ticket={ticket} {"APPLIED" if outcome==3 else "UNCHANGED"} acknowledged')
    elif c.startswith('capture '):
        captures+=1; count=int(c.split()[1])*88200//1000
        def emit(n):
            global take
            take+=1; name=f'take-{take:03}.wav'
            with wave.open(str(out/name),'wb') as w:
                w.setparams((2,2,44100,0,'NONE','not compressed')); w.writeframes(struct.pack('<h',5)*n)
            record=f'CAPTURE {name} values={n} nonzero={n}'
            print(record,flush=True); return record
        record=emit(count)
        if captures==2:
            if fault=='duplicate': print(record,flush=True)
            elif fault=='multiple': emit(count)
            elif fault=='duration': emit(count-2000)
            elif fault=='refused': print('REFUSED capture unavailable',flush=True)
            elif fault=='malformed': print('CAPTURE bad record',flush=True)
            elif fault=='disconnect': active=False; print('LINK disconnected',flush=True)
            elif fault=='eof': break
            elif fault in ('timeout','hold'):
                (out/'waiting').touch()
                deadline=time.monotonic()+8
                while not (out/'release').exists() and time.monotonic()<deadline: time.sleep(.01)
    elif c=='status':
        if active:
            t=ticket+1 if captures==2 and fault=='wrong-ticket' else ticket
            print(f'STATUS ready=true idle=true last_ack={str(bool(ticket)).lower()} ticket={t} outcome={outcome} (historical receipt; not live telemetry)')
        else: print('STATUS disconnected; no live telemetry')
    sys.stdout.flush()
'''


def run(root, mode, fault, negative=False):
    takes=root/f'{mode}-{fault}'; takes.mkdir()
    backend=Backend([sys.executable,'-u','-c',MOCK,str(takes),fault],takes,timeout=1 if fault=='timeout' else 5)
    server=server_for(backend)
    worker=threading.Thread(target=server.serve_forever,kwargs={'poll_interval':.02},daemon=True); worker.start()
    url=f'http://127.0.0.1:{server.server_port}'
    def get(path,expected=200):
        try:
            with urlopen(url+path,timeout=8) as r:
                assert r.status==expected,(path,r.status,expected)
                return r.read()
        except HTTPError as e:
            assert e.code==expected,(path,e.code,expected)
            return e.read()
    def state(): return json.loads(get('/state'))
    def send(command,expected=200):
        req=Request(url+'/command',data=json.dumps({'command':command}).encode(),headers={'Origin':url,'X-Studio-Token':token,'Content-Type':'application/json'})
        try:
            with urlopen(req,timeout=8) as r:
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
        clean=fault in ('clean','hold')
        if fault=='hold':
            def request():
                try: send(command)
                except BaseException as e: errors.append(e)
            thread=threading.Thread(target=request); thread.start()
            wait(lambda:(takes/'waiting').exists()); time.sleep(.05)
            assert state()['pending'] and len(state()['takes'])==1
            get('/takes/take-002.wav',404)
            (takes/'release').touch(); thread.join(8)
            assert not thread.is_alive() and not errors,errors
        else: send(command,200 if clean or (negative and fault=='malformed') else 409)
        after=state()
        assert get('/takes/take-001.wav')==saved
        journal=before+(['dry','status'] if mode=='compound' else [])+['capture 500']
        assert commands() in ([journal,journal+['status']] if fault in ('eof','timeout') else [journal+['status']])
        assert after['remaining']==first['remaining']-(2 if mode=='compound' else 1)
        if clean:
            assert len(after['takes'])==2
            assert after['takes'][-1]['label']==('DRY UNCHANGED' if mode=='compound' else '')
            assert get('/takes/take-002.wav')==(takes/'take-002.wav').read_bytes()
        elif negative:
            assert len(after['takes'])>1,after
            assert get('/takes/take-002.wav')==(takes/'take-002.wav').read_bytes()
        else:
            assert len(after['takes'])==1,after
            for path in takes.glob('take-*.wav'):
                if path.name!='take-001.wav': get('/takes/'+path.name,404)
            assert (takes/'take-002.wav').is_file()
            if fault not in ('eof','timeout'):
                send('home'); recovered=send('capture 1000')
                assert len(recovered['takes'])==2 and recovered['takes'][-1]['values']==88200
                assert get('/takes/take-001.wav')==saved
        print(f'{mode} {fault} {"NEGATIVE REPRODUCED" if negative else "PASS"}',flush=True)
    finally:
        (takes/'release').touch()
        if thread: thread.join(8)
        server.shutdown(); server.server_close(); worker.join(5); backend.close()


if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='studio atomic capture ') as d:
        root=Path(d); negative='--negative' in sys.argv
        for mode in ('standalone','connected','compound'):
            for fault in ('duplicate','multiple','duration','refused','malformed'):
                run(root,mode,fault,negative)
            if not negative:
                for fault in ('clean','hold'): run(root,mode,fault)
        for fault in ('wrong-ticket','disconnect'): run(root,'compound',fault,negative)
        if not negative:
            for fault in ('eof','timeout'): run(root,'connected',fault)
