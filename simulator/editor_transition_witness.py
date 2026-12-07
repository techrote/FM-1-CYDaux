import hashlib, json, pathlib, struct, subprocess, sys, tempfile

PROFILE_IDS = ['melodee','sloop','skiff','x0x','zaaggenz-native','xenoresonator-native','grimoire-native','voxform-native','glossolalia-native']
EDITORS = ['chrono','eco']
ENGINES = set(PROFILE_IDS[4:7])
SPEECH = set(PROFILE_IDS[7:])
MODES = PROFILE_IDS + EDITORS
BINARY = pathlib.Path(sys.argv[1]).resolve()
OUTPUT = pathlib.Path(sys.argv[2])

def authored(s,mode):
    v = s[mode]
    if mode == 'chrono':
        return {k:v[k] for k in ('bpm','warp','variation','preset')} | {'lanes':[{k:l[k] for k in ('length','mask')} for l in v['lanes']]}
    return {k:v[k] for k in ('fertility','sharing','pressure','preset','frozen')}

def stopped(s,mode):
    return not s[mode]['playing' if mode=='chrono' else 'running']

rows=[]
with tempfile.TemporaryDirectory(prefix='cyd editor PCM ') as d:
    pcm=pathlib.Path(d)/'audio.pcm'
    for src in MODES:
        for dst in MODES:
            if src==dst or (src not in EDITORS and dst not in EDITORS): continue
            row={'source':src,'destination':dst}
            with subprocess.Popen([str(BINARY),'--stdio'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True) as p:
                def run(c):
                    p.stdin.write(c+'\n');p.stdin.flush();s=json.loads(p.stdout.readline());assert s['ok'],(c,s);return s
                def audio(n):
                    run(f'audio {n} {pcm}');data=pcm.read_bytes();assert len(data)==n*2
                    return sum(x!=0 for x in struct.unpack(f'<{n}h',data))
                def choose(dest):
                    s=run('state')
                    if s['chrono']['active']: s=run('chrono off')
                    if s['eco']['active']: s=run('eco off')
                    i=PROFILE_IDS.index(s['profile']);j=PROFILE_IDS.index(dest)
                    run('page link');assert run('tap 130 43')['page']==6
                    for _ in range(max(0,j//8-i//8)):assert run('tap 268 220')['page']==6
                    for _ in range(max(0,i//8-j//8)):assert run('tap 150 220')['page']==6
                    k=j%8;s=run(f'tap {30+156*(k%2)} {45+38*(k//2)}');assert s['profile']==dest and s['page']==3
                    return s
                def enter(mode):
                    if mode in EDITORS:
                        s=run(mode+' on');assert s[mode]['active'] and not s[EDITORS[1-EDITORS.index(mode)]]['active'];return s
                    return choose(mode)
                def start(mode):
                    if mode in EDITORS:
                        run('audio-clock on');s=run('tap 50 220');assert not stopped(s,mode)
                    elif mode in ENGINES|SPEECH:
                        run('transport native');s=run('connect');assert s['companionReady']==(mode in ENGINES)
                        if mode in ENGINES:
                            run('audio-clock on');run('page play');assert run('down 160 177')['noteHeld']
                        else:
                            assert s['connection']==3 and not s['telemetryAvailable'] and not any(c['enabled'] for c in s['controls'])
                    return audio(4096)
                def edit(mode):
                    if mode=='chrono':
                        before=authored(run('state'),mode);run('tap 15 48');run('tap 82 167');after=authored(run('state'),mode);assert after['lanes'][0]['mask']==before['lanes'][0]['mask']^1 and after['bpm']==before['bpm']+5
                    else:
                        run('tap 110 130');run('tap 240 120');after=authored(run('state'),mode);assert (after['fertility'],after['pressure'],after['sharing'])==(179,131,131),after
                    return after
                try:
                    enter(src)
                    expected=edit(src) if src in EDITORS else None
                    n=start(src);row['source_nonzero']=n;assert (n>0)==(src in ENGINES or src in EDITORS),(src,n)
                    if src in EDITORS:
                        if src=='eco':
                            run('tap 190 8');assert run('state')['eco']['arcActive']
                            audio(4096);expected=authored(run('state'),src)
                        run('down 15 48' if src=='chrono' else 'down 25 120')
                        expected=authored(run('state'),src)
                    old=run('state');s=enter(dst)
                    assert not s['noteHeld'] and not s['sequence']['running']
                    assert not s['chrono']['playing'] and not s['eco']['running'] and not s['eco']['arcActive']
                    assert not s['audio']['clockRunning'] and not s['companionReady'] and s['connection']==0
                    assert s['audio']['generation']!=old['audio']['generation'] if src in EDITORS or src in ENGINES else True
                    assert audio(1024)==0
                    if dst in EDITORS:
                        initial=authored(run('state'),dst)
                        run('up 15 48' if src=='chrono' else 'up 25 120' if src=='eco' else 'up 160 177')
                        assert authored(run('state'),dst)==initial and stopped(run('state'),dst)
                    else:
                        run('up 15 48' if src=='chrono' else 'up 25 120');assert not run('state')['noteHeld']
                    n=start(dst);row['destination_nonzero']=n;assert (n>0)==(dst in ENGINES or dst in EDITORS),(dst,n)
                    run('panic');assert audio(1024)==0
                    if src in EDITORS:
                        s=enter(src);assert authored(s,src)==expected,(authored(s,src),expected)
                        assert stopped(s,src) and audio(1024)==0
                        row['source_authored_state_preserved']=True
                        if src=='eco':assert not s['eco']['arcActive']
                    row['result']='PASS'
                except Exception as e:
                    row['result']='FAIL';row['error']=repr(e)[:800]
                finally:
                    run('quit');p.wait(timeout=5)
                rows.append(row)
receipt={'binary_sha256':hashlib.sha256(BINARY.read_bytes()).hexdigest(),'rows':rows}
OUTPUT.write_text(json.dumps(receipt,indent=2)+'\n')
print('PASS',sum(r['result']=='PASS' for r in rows),'/',len(rows))
for r in rows:
    if r['result']=='FAIL':print(r)
if any(r['result']=='FAIL' for r in rows):sys.exit(1)
