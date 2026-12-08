"""Focused gate tests with synthetic console records, not virtual-target evidence."""
import threading
from ecophon_studio_audition import AuditionGate


class Fixture:
    def __init__(self, mode='ok'):
        self.cv = threading.Condition()
        self.ready = self.connected = True
        self.pending = self.closed = False
        self.remaining = 8
        self.status = ''
        self.notice = ''
        self.files = {}
        self.capture_files = {}
        self.capture_contaminated = False
        self.calls = []
        self.mode = mode
        self.entered, self.release = threading.Event(), threading.Event()
        self.gate = AuditionGate(self)
        self.gate.observe('LINK ready generation=1')

    def snapshot(self):
        return dict(connected=self.connected, closed=self.closed, notice=self.notice, status=self.status)

    def _command(self, cmd):
        self.calls.append(cmd)
        self.notice = ""
        self.remaining -= 1
        if cmd in ('rain', 'dry'):
            if self.mode == 'concurrent':
                self.entered.set()
                assert self.release.wait(2)
            if self.mode == 'retired':
                self.connected = False
                self.gate.observe('LINK disconnected')
                self.notice = 'outcome unknown'
                self.status = 'STATUS disconnected; no live telemetry'
                return self.snapshot()
            t = self.gate.ticket + 1
            g = 2 if self.mode == 'wrong-generation' else 1
            gesture = 'dry' if self.mode == 'wrong-gesture' else cmd
            result = 'APPLIED' if cmd == 'rain' else 'UNCHANGED'
            self.gate.observe(f'RECEIPT {gesture} generation={g} ticket={t} {result} acknowledged')
            n = t + 1 if self.mode == 'wrong-status' else t
            self.status = f'STATUS ready=true idle=true last_ack=true ticket={n} outcome={3 if cmd == "rain" else 4} (historical receipt; not live telemetry)'
        elif cmd == 'capture 500':
            if self.mode != 'missing':
                self.capture_files[f'take-{len(self.files)+1:03}.wav'] = object()
            if self.mode == 'capture-retired':
                self.connected = False
                self.gate.observe('LINK disconnected')
                self.status = 'STATUS disconnected; no live telemetry'
        return self.snapshot()


def refused(fn):
    try:
        fn()
    except RuntimeError:
        return
    raise AssertionError('operation should have been refused')


def main():
    b = Fixture()
    b.gate.execute('audition rain')
    b.gate.execute('audition dry')
    assert b.gate.labels == {'take-001.wav': 'RAIN APPLIED', 'take-002.wav': 'DRY UNCHANGED'}
    assert b.calls == ['rain', 'capture 500', 'dry', 'capture 500']
    b.remaining = 1
    refused(lambda: b.gate.execute('audition rain'))
    for mode in ('wrong-generation', 'wrong-gesture', 'wrong-status', 'retired', 'missing', 'capture-retired'):
        b = Fixture(mode)
        refused(lambda: b.gate.execute('audition rain'))
        assert b.calls == (['rain', 'capture 500'] if mode in ('missing', 'capture-retired') else ['rain']), mode
        assert not b.gate.labels and not b.files and not b.capture_files
    b = Fixture('concurrent')
    errors = []
    def run():
        try:
            b.gate.execute('audition rain')
        except Exception as e:
            errors.append(e)
    thread = threading.Thread(target=run)
    thread.start()
    assert b.entered.wait(2)
    refused(lambda: b.gate.execute('home'))
    refused(lambda: b.gate.execute('audition dry'))
    b.release.set()
    thread.join(2)
    assert not thread.is_alive() and not errors
    assert b.calls == ['rain', 'capture 500']
    b.gate.execute('home')
    assert b.calls[-1] == 'home'
    print('PASS: APPLIED/UNCHANGED, correlation, retirement, capture refusal, budget, concurrent exclusion and manual release')


if __name__ == '__main__':
    main()
