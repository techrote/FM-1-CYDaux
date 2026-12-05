"""Real loopback HTTP and console subprocess; synthetic PCM, not target evidence."""
import io
import json
from pathlib import Path
import re
import sys
import tempfile
import threading
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import wave
from ecophon_tcp_studio import Backend, server_for

MOCK = r'''
import sys, wave, struct
from pathlib import Path
out=Path(sys.argv[1]); mode=sys.argv[2]
active=False; generation=0; ticket=0; take=0; outcome=0; playing=False
print('COMMANDS play home connect disconnect dry rain capture status quit',flush=True)
for line in sys.stdin:
    c=line.strip()
    with (out/'commands.txt').open('a') as f: f.write(c+'\n')
    if c=='quit': break
    if c=='connect':
        if not active:
            active=True;generation+=1;ticket=0;outcome=0
            print(f'LINK ready generation={generation}')
    elif c in ('disconnect','play','home'):
        active=False
        print('LINK disconnected')
        if c!='disconnect': playing=c=='play'
    elif c in ('rain','dry'):
        ticket+=1;outcome=3 if c=='rain' else 4
        g=generation+1 if mode=='stale' and ticket==1 and generation==1 else generation
        print(f'RECEIPT {c} generation={g} ticket={ticket} {"APPLIED" if outcome==3 else "UNCHANGED"} acknowledged')
    elif c.startswith('capture '):
        take+=1;name=f'take-{take:03}.wav';count=int(c.split()[1])*88200//1000
        with wave.open(str(out/name),'wb') as w:
            w.setparams((2,2,44100,0,'NONE','not compressed'))
            w.writeframes(struct.pack('<h',5 if playing else 0)*count)
        print(f'CAPTURE {name} values={count} nonzero={count if playing else 0}')
    elif c=='status':
        if active:
            t=ticket+1 if mode=='wrong-status' and ticket==1 and generation==1 else ticket
            print(f'STATUS ready=true idle=true last_ack={str(bool(ticket)).lower()} ticket={t} outcome={outcome} (historical receipt; not live telemetry)')
        else: print('STATUS disconnected; no live telemetry')
    sys.stdout.flush()
'''


def run(root, mock, mode, manual=False):
    takes=root/(mode + ('-manual' if manual else '')); takes.mkdir()
    backend=Backend([sys.executable,str(mock),str(takes),mode],takes,timeout=3)
    server=server_for(backend)
    worker=threading.Thread(target=server.serve_forever,daemon=True); worker.start()
    url=f'http://127.0.0.1:{server.server_port}'
    def get(path):
        with urlopen(url+path,timeout=5) as r: return r.read()
    def state(): return json.loads(get('/state'))
    def send(command,expected=200):
        req=Request(url+'/command',data=json.dumps({'command':command}).encode(),headers={'Origin':url,'X-Studio-Token':token,'Content-Type':'application/json'})
        try:
            with urlopen(req,timeout=5) as r:
                assert r.status==expected
                return json.load(r)
        except HTTPError as e:
            assert e.code==expected,(command,e.code,e.read())
    def commands(): return (takes/'commands.txt').read_text().splitlines()
    def audition(gesture,label):
        remaining=state()['remaining']; s=send('audition '+gesture)
        assert s['remaining']==remaining-2
        t=s['takes'][-1]; assert t['label']==label and t['values']==44100 and t['nonzero']==44100,t
        payload=get('/takes/'+t['name']); assert payload==(takes/t['name']).read_bytes()
        with wave.open(io.BytesIO(payload),'rb') as w: assert w.getnframes()==22050 and w.getframerate()==44100 and w.getnchannels()==2
        return s
    try:
        token=re.search(r"const token='([0-9a-f]{48})'",get('/').decode())[1]
        deadline=time.monotonic()+3
        while not state()['ready']:
            assert time.monotonic()<deadline
            time.sleep(.01)
        send('audition rain',409); send('play'); send('connect')
        if mode!='ok':
            send('rain' if manual else 'audition rain',409)
            s=state(); assert not s['receipt'],('uncorrelated receipt displayed',s)
            assert not s['manual_available'] and not s['audition_available'] and not s['takes']
            before=commands(); send('dry',409); send('audition dry',409); assert commands()==before
            assert before.count('rain')==1 and 'capture 500' not in before
            s=send('capture 100'); assert s['takes'][-1]['nonzero']==8820
            assert 'uncorrelated' in s['retirement'], ('unresolved intervention warning lost',s)
            send('disconnect'); send('connect'); s=audition('rain','RAIN APPLIED')
            assert 'uncorrelated' in s['retirement']
        else:
            if manual:
                assert 'ticket=1 APPLIED' in send('rain')['receipt']
                assert 'ticket=2 UNCHANGED' in send('dry')['receipt']
            audition('rain','RAIN APPLIED'); audition('dry','DRY UNCHANGED')
            assert commands().count('capture 500')==2
            send('disconnect'); send('audition dry',409); send('connect'); audition('rain','RAIN APPLIED')
            send('home'); s=send('capture 100'); assert s['takes'][-1]['nonzero']==0
        print('HTTP',mode,'manual' if manual else 'compound','PASS',flush=True)
    finally:
        server.shutdown();server.server_close();worker.join(5);backend.close()


if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='studio audition http ') as d:
        root=Path(d);mock=root/'mock.py';mock.write_text(MOCK)
        for manual in (False,True):
            for mode in ('ok','stale','wrong-status'): run(root,mock,mode,manual)
