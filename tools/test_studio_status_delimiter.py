"""Actual Backend/AuditionGate and subprocess; synthetic PCM, not virtual target."""
import sys
import tempfile
import time
from pathlib import Path
from ecophon_tcp_studio import Backend

MOCK = r'''
import sys, struct, wave
from pathlib import Path
root=Path(sys.argv[1]); variant=sys.argv[2]; count=0; active=False
print('COMMANDS play home connect disconnect dry rain capture status quit', flush=True)
for line in sys.stdin:
    cmd=line.strip()
    with (root/'journal').open('a') as journal: journal.write(cmd+'\n')
    if cmd=='quit': break
    if cmd=='connect':
        active=True; print('LINK ready generation=1')
    elif cmd.startswith('capture '):
        count+=1; n=int(cmd.split()[1])*88200//1000; name=f'take-{count:03}.wav'
        with wave.open(str(root/name),'wb') as w:
            w.setparams((2,2,44100,0,'NONE','not compressed')); w.writeframes(struct.pack('<h',7)*n)
        print(f'CAPTURE {name} values={n} nonzero={n}')
    elif cmd=='status':
        if count==2 and variant.endswith(('unicode-ticket','unicode-outcome')):
            t=chr(0x660) if variant.endswith('unicode-ticket') else '0'
            o=chr(0x660) if variant.endswith('unicode-outcome') else '0'
            print(f'STATUS ready=true idle=true last_ack=false ticket={t} outcome={o} (historical receipt; not live telemetry)')
        elif count==2 and variant in ('truncated','unrelated','forged'):
            print({'truncated':'STATUS ready=true', 'unrelated':'STATUS arbitrary', 'forged':'STATUS ready=true idle=true last_ack=false ticket=0 outcome=0 trailing'}[variant])
        elif active: print('STATUS ready=true idle=true last_ack=false ticket=0 outcome=0 (historical receipt; not live telemetry)')
        else: print('STATUS disconnected; no live telemetry')
    sys.stdout.flush()
'''


def run(variant, negative):
    with tempfile.TemporaryDirectory(prefix='studio terminal ') as d:
        root=Path(d)
        b=Backend([sys.executable,'-u','-c',MOCK,d,variant],root,timeout=3)
        try:
            deadline=time.monotonic()+3
            with b.cv:
                assert b.cv.wait_for(lambda:b.ready, max(0,deadline-time.monotonic()))
            if variant.startswith('connected'): b.command('connect')
            b.command('capture 100'); saved=b.files['take-001.wav'][0]
            bad=variant not in ('standalone','connected')
            try:
                state=b.command('capture 500')
            except RuntimeError:
                assert bad and not negative
                state=b.snapshot()
                assert state['closed'] and not state['pending'] and not state['connected']
                assert set(b.files)=={'take-001.wav'} and not b.capture_files
                try: b.command('capture 1000')
                except RuntimeError: pass
                else: raise AssertionError('ambiguous console accepted further commands')
            else:
                assert not bad or negative, state
                assert set(b.files)=={'take-001.wav','take-002.wav'}
            assert b.files['take-001.wav'][0]==saved
            assert (root/'take-002.wav').is_file()
            expected=(['connect','status'] if variant.startswith('connected') else [])+['capture 100','status','capture 500','status']
            assert (root/'journal').read_text().splitlines()==expected
            print(variant, 'NEGATIVE REPRODUCED' if negative and bad else 'PASS', flush=True)
        finally: b.close()


if __name__=='__main__':
    for variant in ('standalone','connected','truncated','unrelated','forged',
                    'unicode-ticket','unicode-outcome','connected-unicode-ticket','connected-unicode-outcome'):
        run(variant, '--negative' in sys.argv)
