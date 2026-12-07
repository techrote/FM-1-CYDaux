#!/usr/bin/env python3
"""HTTP witness for the selectable actual backend; mock and actual evidence distinct."""
import argparse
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
import sys, wave, struct, time
from pathlib import Path
out=Path(sys.argv[1]); active=False; generation=0; ticket=0; take=0; playing=False
print('COMMANDS play home connect disconnect dry rain capture status quit',flush=True)
for line in sys.stdin:
    c=line.strip()
    if c=='quit': break
    if c=='connect':
        active=True;generation+=1;ticket=0
        print(f'LINK ready generation={generation}')
    elif c in ('disconnect','play','home'):
        active=False
        print('LINK disconnected')
        if c!='disconnect': playing=c=='play'
    elif c in ('rain','dry'):
        ticket+=1
        print(f'RECEIPT {c} generation={generation} ticket={ticket} APPLIED acknowledged')
    elif c.startswith('capture '):
        take+=1;name=f'take-{take:03}.wav';count=8820
        with wave.open(str(out/name),'wb') as w:
            w.setparams((2,2,44100,0,'NONE','not compressed'))
            w.writeframes(struct.pack('<h',5 if playing else 0)*count)
        print(f'CAPTURE {name} values={count} nonzero={count if playing else 0}')
    elif c=='status':
        if '--stall' in sys.argv: time.sleep(20)
        print(f'STATUS ready=true idle=true last_ack={str(bool(ticket)).lower()} ticket={ticket} outcome={3 if ticket else 0} (historical receipt; not live telemetry)' if active else 'STATUS disconnected; no live telemetry')
    sys.stdout.flush()
'''


def witness(argv, takes, actual=False, stall=False):
    backend = Backend(argv, takes, timeout=.25 if stall else 120)
    server = server_for(backend)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    url = f'http://127.0.0.1:{server.server_port}'
    def get(path):
        with urlopen(url+path, timeout=140) as r:
            return r.read()
    def state(): return json.loads(get('/state'))
    def send(cmd, headers=None, expected=200):
        h={'Origin':url,'X-Studio-Token':token,'Content-Type':'application/json'}
        h.update(headers or {})
        req=Request(url+'/command',data=json.dumps({'command':cmd}).encode(),headers=h)
        try:
            with urlopen(req,timeout=140) as r:
                assert r.status==expected
                return json.load(r)
        except HTTPError as e:
            assert e.code==expected,(cmd,e.code,e.read())
    try:
        page=get('/').decode()
        token=re.search(r"const token='([0-9a-f]{48})'",page)[1]
        deadline=time.monotonic()+120
        while not state()['ready']:
            assert time.monotonic()<deadline,'target startup timeout'
            time.sleep(.02)
        if stall:
            send('play',expected=409)
            assert state()['closed'] and 'unknown' in state()['status']
            send('play',expected=409)
            print('MOCK timeout retirement PASS; no command replay')
            return
        send('rain',expected=409)
        send('play',{'X-Studio-Token':'wrong'},403)
        send('play',{'Origin':'http://other.invalid'},403)
        send('play\nquit',expected=400)
        send('play'); send('connect')
        for command, generation, ticket in [('rain',1,1),('dry',1,2),('rain',2,1)]:
            if generation==2:
                assert not send('disconnect')['connected']
                send('rain',expected=409); send('connect')
            s=send(command)
            assert f'{command} generation={generation} ticket={ticket} APPLIED acknowledged' in s['receipt'],s
            s=send('capture 100');t=s['takes'][-1]
            assert t['nonzero']>0
            payload=get('/takes/'+t['name'])
            assert payload==(takes/t['name']).read_bytes()
            with wave.open(io.BytesIO(payload),'rb') as w:
                assert w.getframerate()==44100 and w.getnchannels()==2
        send('home'); s=send('capture 100'); assert s['takes'][-1]['nonzero']==0
        assert len(s['takes'])==4 and not s['connected']
        print(('ACTUAL' if actual else 'MOCK')+' Studio HTTP PASS: 3 acknowledged edits, reconnect, 4 verified WAVs, HOME silence, rejected invalid requests')
    finally:
        server.shutdown(); server.server_close(); worker.join(timeout=5); backend.close()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--actual',nargs=2,metavar=('EMULATOR','XIP'))
    p.add_argument('--output',type=Path)
    args=p.parse_args()
    if args.actual:
        if args.output is None: p.error('--output required for actual evidence')
        args.output.mkdir(parents=True,exist_ok=True)
        takes=Path(tempfile.mkdtemp(prefix='session-',dir=args.output)).resolve()
        witness([*args.actual,str(takes),'--interactive'],takes,actual=True)
    else:
        with tempfile.TemporaryDirectory(prefix='cyd studio check ') as d:
            root=Path(d); mock=root/'mock.py';mock.write_text(MOCK)
            for stall in (False,True):
                takes=root/str(stall);takes.mkdir()
                witness([sys.executable,str(mock),str(takes)]+(['--stall'] if stall else []),takes,stall=stall)

if __name__=='__main__':main()
