#!/usr/bin/env python3
"""Scoped real loopback HTTP + synthetic console regression; not target evidence."""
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
import sys, wave, struct
from pathlib import Path
out=Path(sys.argv[1]); active=False; gen=0; take=0; ack=False
print('COMMANDS play home connect disconnect dry rain capture status quit',flush=True)
for line in sys.stdin:
    c=line.strip()
    with (out/'commands.txt').open('a') as f: f.write(c+'\n')
    if c=='quit': break
    if c=='connect':
        gen+=1;active=True;ack=False
        print(f'LINK ready generation={gen}')
    elif c=='rain':
        assert active
        ack=True
        print(f'RECEIPT rain generation={gen} ticket=1 APPLIED acknowledged')
    elif c=='dry':
        assert active
        if gen==1:
            active=False
            print('LINK disconnected')
            print('REFUSED intervention outcome unknown: correlated retirement; no replay; connect explicitly')
        else: break
    elif c.startswith('capture '):
        take+=1;name=f'take-{take:03}.wav'
        with wave.open(str(out/name),'wb') as w:
            w.setparams((2,2,44100,0,'NONE','not compressed'))
            w.writeframes(struct.pack('<h',5)*8820)
        print(f'CAPTURE {name} values=8820 nonzero=8820')
    elif c=='status':
        print(f'STATUS ready=true idle=true last_ack={str(ack).lower()} ticket={int(ack)} outcome={3 if ack else 0} (historical receipt; not live telemetry)' if active else 'STATUS disconnected; no live telemetry')
    sys.stdout.flush()
'''


def main():
    with tempfile.TemporaryDirectory(prefix='studio retirement ') as d:
        out=Path(d)
        backend=Backend([sys.executable,'-u','-c',MOCK,str(out)],out,timeout=3)
        server=server_for(backend)
        worker=threading.Thread(target=server.serve_forever,daemon=True)
        worker.start()
        base=f'http://127.0.0.1:{server.server_port}'
        def get(path):
            with urlopen(base+path,timeout=5) as r: return r.read()
        def state(): return json.loads(get('/state'))
        try:
            page=get('/').decode()
            token=re.search(r"const token='([0-9a-f]{48})'",page)[1]
            def send(cmd,expected=200):
                req=Request(base+'/command',data=json.dumps({'command':cmd}).encode(),headers={'Origin':base,'X-Studio-Token':token,'Content-Type':'application/json'})
                try:
                    with urlopen(req,timeout=5) as r:
                        assert r.status==expected
                        return json.load(r)
                except HTTPError as e:
                    assert e.code==expected,(cmd,e.code,e.read())
            deadline=time.monotonic()+3
            while not state()['ready']:
                assert time.monotonic()<deadline
                time.sleep(.01)
            assert send('connect')['connected']
            assert 'generation=1' in send('rain')['receipt']
            retired=send('dry')
            assert retired['ready'] and not retired['closed'] and not retired['connected'] and not retired['receipt']
            assert 'outcome unknown' in retired['notice']
            before=(out/'commands.txt').read_text()
            send('rain',409)
            assert (out/'commands.txt').read_text()==before,'disconnected mutation transmitted'
            capture=send('capture 100')
            assert capture['takes'][-1]['nonzero']==8820
            assert get('/takes/take-001.wav')==(out/'take-001.wav').read_bytes()
            assert 'outcome unknown' in capture.get('retirement',''),'retirement warning lost during audition'
            assert 'id="retirement"' in page and "s.retirement" in page
            assert send('connect')['connected']
            s=send('rain')
            assert 'generation=2' in s['receipt']
            assert 'outcome unknown' in s['retirement'],'reconnect cannot resolve prior outcome'
            assert (out/'commands.txt').read_text().splitlines().count('dry')==1
            send('dry',409) # simulated console exit during action
            s=state()
            assert s['closed'] and not s['connected'] and not s['receipt'],'stale receipt after terminal exit'
            assert 'outcome unknown' in s['retirement']
            print('PASS: retirement warning survives audition/reconnect, no replay, fresh receipt, terminal invalidation')
        finally:
            server.shutdown();server.server_close();worker.join(timeout=5);backend.close()

if __name__=='__main__': main()
