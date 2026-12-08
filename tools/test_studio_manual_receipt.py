import threading
from ecophon_studio_audition import AuditionGate
class Fixture:
    def __init__(self, mode):
        self.cv=threading.Condition(); self.ready=self.connected=True; self.pending=self.closed=False; self.remaining=10; self.status=''; self.notice=''; self.receipt=''; self.files={}; self.capture_files={}; self.capture_contaminated=False; self.calls=[]; self.mode=mode; self.gate=AuditionGate(self); self.gate.observe('LINK ready generation=1')
    def snapshot(self):
        return dict(connected=self.connected,closed=self.closed,notice=self.notice,status=self.status,receipt=self.receipt)
    def _command(self,cmd):
        self.calls.append(cmd);self.remaining-=1;self.notice=''
        if cmd in ('rain','dry'):
            t=self.gate.ticket+1;g=self.gate.generation or 1
            if self.mode=='retire':
                self.connected=False;self.gate.observe('LINK disconnected');self.notice='REFUSED intervention outcome unknown: retired';self.status='STATUS disconnected; no live telemetry';return self.snapshot()
            gesture='dry' if self.mode=='wrong-gesture' else cmd
            g+=self.mode=='stale'
            outcome='APPLIED' if cmd=='rain' else 'UNCHANGED'; code=3 if cmd=='rain' else 4
            if self.mode!='missing': self.gate.observe(f'RECEIPT {gesture} generation={g} ticket={t} {outcome} acknowledged')
            self.status=f'STATUS ready=true idle=true last_ack=true ticket={t+(self.mode=="wrong-ticket")} outcome={code+(self.mode=="wrong-outcome")} (historical receipt; not live telemetry)'
        elif cmd=='disconnect':
            self.connected=False; self.gate.observe('LINK disconnected');self.status='STATUS disconnected; no live telemetry'
        elif cmd=='connect':
            if not self.connected: self.connected=True;self.gate.observe('LINK ready generation=2');self.mode='ok'
        elif cmd=='capture 500': self.capture_files['take-001.wav']=object()
        return self.snapshot()
def refused(fn):
    try:fn()
    except RuntimeError:return
    raise AssertionError('uncorrelated intervention accepted')
def main():
    for mode in ('wrong-gesture','stale','wrong-ticket','wrong-outcome','missing'):
        b=Fixture(mode);refused(lambda:b.gate.execute('rain'));assert not b.receipt and not b.gate.available();before=b.calls[:];refused(lambda:b.gate.execute('dry'));assert b.calls==before
        b.gate.execute('connect');refused(lambda:b.gate.execute('dry'));b.gate.execute('disconnect');b.gate.execute('connect');s=b.gate.execute('rain');assert s['receipt']=='RECEIPT rain generation=2 ticket=1 APPLIED acknowledged'
    b=Fixture('ok');assert 'ticket=1 APPLIED' in b.gate.execute('rain')['receipt'];assert 'ticket=2 UNCHANGED' in b.gate.execute('dry')['receipt'];b.gate.execute('audition rain');assert b.gate.labels['take-001.wav']=='RAIN APPLIED'
    b=Fixture('retire');s=b.gate.execute('rain');assert not s['connected'] and not s['receipt'] and 'outcome unknown' in s['notice'];refused(lambda:b.gate.execute('dry'))
    print('PASS: manual gesture/generation/ticket/outcome/missing receipt refusal, no retry, reconnect, valid manual and compound, retirement')
if __name__=='__main__':main()
