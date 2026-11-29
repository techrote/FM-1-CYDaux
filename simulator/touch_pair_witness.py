import json, subprocess, pathlib, tempfile, struct, sys
binary=pathlib.Path(sys.argv[1]).resolve()
output=pathlib.Path(sys.argv[2])
ids=['melodee','sloop','skiff','x0x','zaaggenz-native','xenoresonator-native','grimoire-native','voxform-native','glossolalia-native']
engines=set(ids[4:7]); speech=set(ids[7:]); rows=[]; errors=[]
with tempfile.TemporaryDirectory(prefix='cyd PCM ') as d:
    pcm=pathlib.Path(d)/'audio.pcm'
    for a,src in enumerate(ids):
        for b,dst in enumerate(ids):
            with subprocess.Popen([str(binary),'--stdio'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True) as p:
                def run(c):
                    p.stdin.write(c+'\n');p.stdin.flush();s=json.loads(p.stdout.readline());assert s['ok'], (c,s);return s
                def audio(n):
                    run(f'audio {n} {pcm}');data=pcm.read_bytes(); assert len(data)==n*2;return sum(x!=0 for x in struct.unpack(f'<{n}h',data))
                def choose(i,j):
                    s=run('page link');s=run('tap 130 43');assert s['page']==6 and not s['noteHeld'] and not s['sequence']['running']
                    for _ in range(max(0,j//8-i//8)):assert run('tap 268 220')['page']==6
                    for _ in range(max(0,i//8-j//8)):assert run('tap 150 220')['page']==6
                    k=j%8;s=run(f'tap {30+156*(k%2)} {45+38*(k//2)}');assert (s['page'],s['profile'])==(3,ids[j]),s;return s
                row={'source':src,'destination':dst}
                try:
                    s=choose(0,a)
                    if src in engines|speech:
                        run('transport native');s=run('connect')
                        assert s['companionReady']==(src in engines)
                    if src in engines:
                        run('audio-clock on');run('page play');assert run('down 160 177')['noteHeld'];row['source_pcm']=audio(4096);assert row['source_pcm']>0
                    before=run('state');s=choose(a,b)
                    assert not s['noteHeld'] and not s['sequence']['running']
                    if a==b:
                        assert s['connection']==before['connection'] and s['companionReady']==before['companionReady'] and s['audio']['generation']==before['audio']['generation']
                    else:
                        assert s['connection']==0 and not s['companionReady'];assert audio(1024)==0
                        if src in engines:assert s['audio']['generation']!=before['audio']['generation']
                    run('up 160 177');assert not run('state')['noteHeld']
                    if dst in engines:
                        if not run('state')['companionReady']:run('transport native');assert run('connect')['companionReady']
                        run('panic');run('audio-clock on');run('page play');assert audio(1024)==0
                        assert run('down 160 177')['noteHeld'];row['destination_pcm']=audio(4096);assert row['destination_pcm']>0
                        run('panic');assert audio(1024)==0
                    elif dst in speech:
                        run('transport native');s=run('connect');assert not s['companionReady'] and s['connection']==3 and not s['telemetryAvailable'];assert not any(c['enabled'] for c in s['controls']);assert audio(1024)==0
                    else:
                        assert audio(1024)==0
                    row['result']='PASS';rows.append(row)
                except Exception as e:
                    errors.append((src,dst,repr(e)[:500]));row['result']='FAIL';rows.append(row)
                finally:
                    run('quit');p.wait(timeout=3)
print('PASS',sum(r['result']=='PASS' for r in rows),'of',len(rows),'source PCM',sum('source_pcm'in r for r in rows),'destination PCM',sum('destination_pcm'in r for r in rows));print('ERRORS',errors)
output.write_text(json.dumps(rows,indent=2))
if errors: raise SystemExit(1)
