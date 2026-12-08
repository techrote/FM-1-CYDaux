"""Serialized one-edit/one-capture operation for the virtual Ecophon Studio."""
import re
import threading

READY = re.compile(r'LINK ready generation=(\d+)')
RECEIPT = re.compile(r'RECEIPT (rain|dry) generation=(\d+) ticket=(\d+) (APPLIED|UNCHANGED) acknowledged')
STATUS = re.compile(r'STATUS ready=true idle=true last_ack=true ticket=([0-9]+) outcome=([0-9]+) \(historical receipt; not live telemetry\)')
AUDITIONS = ('audition rain', 'audition dry')


class AuditionGate:
    def __init__(self, backend):
        self.backend = backend
        self.owner = threading.Lock()
        self.generation = None
        self.ticket = 0
        self.receipt = None
        self.labels = {}

    def observe(self, line):
        # Called only by the console reader under backend.cv; never acquire owner here.
        if m := READY.fullmatch(line):
            self.generation, self.ticket, self.receipt = int(m[1]), 0, None
        elif line.startswith(('LINK disconnected', 'LINK idle retirement', 'STATUS disconnected')):
            self.generation, self.receipt = None, None
        elif m := RECEIPT.fullmatch(line):
            if int(m[2]) == self.generation and int(m[3]) == self.ticket + 1:
                self.ticket = int(m[3])
                self.receipt = m[1], int(m[2]), self.ticket, m[4]
            else:
                self.generation, self.receipt = None, None

    def manual_available(self):
        b = self.backend
        return bool(b.ready and b.connected and not b.closed and not b.pending
                    and self.generation is not None and b.remaining >= 1)

    def available(self):
        b = self.backend
        return bool(b.ready and b.connected and not b.closed and not b.pending
                    and self.generation is not None and b.remaining >= 2)

    def execute(self, cmd):
        # All HTTP command requests pass through this nonblocking reservation.
        # The reader uses only cv, so command wait can release cv safely.
        if not self.owner.acquire(blocking=False):
            raise RuntimeError('Another Studio operation is outstanding')
        try:
            if cmd in ('rain', 'dry'):
                return self._manual_edit(cmd)
            if cmd in ('capture 100', 'capture 500', 'capture 1000'):
                return self._manual_capture(cmd)
            if cmd not in AUDITIONS:
                return self.backend._command(cmd)
            return self._audition(cmd.split()[1])
        finally:
            # Retire all uncommitted candidates before another owner can enter.
            with self.backend.cv:
                self.backend.capture_files.clear()
            self.owner.release()

    def _manual_capture(self, cmd):
        b = self.backend
        with b.cv:
            # Hold the RLock across the wait and acceptance; the reader can
            # stage bytes, but neither HTTP GET nor STATUS can publish them.
            capture = b._command(cmd)
            if (len(b.capture_files) != 1 or capture['notice'] or capture['closed']
                    or b.capture_contaminated):
                detail = f" ({capture['notice']})" if capture['notice'] else ''
                b.notice = 'Capture not verified; no automatic retry' + detail
                raise RuntimeError(b.notice)
            b.files.update(b.capture_files)
            return b.snapshot()

    def _manual_edit(self, gesture):
        b = self.backend
        with b.cv:
            if not self.manual_available():
                raise RuntimeError('Disconnect and reconnect explicitly before another intervention')
            generation, ticket = self.generation, self.ticket + 1
            self.receipt = None
            b.receipt = ''
        edit = b._command(gesture)
        with b.cv:
            receipt = self.receipt
            if (receipt and receipt[:3] == (gesture, generation, ticket)
                    and self._correlated(edit, generation, ticket, receipt[3])):
                b.receipt = f'RECEIPT {gesture} generation={generation} ticket={ticket} {receipt[3]} acknowledged'
                return b.snapshot()
            self.generation, self.receipt = None, None
            b.receipt = ''
            if not edit['connected'] and edit['notice'].startswith('REFUSED intervention outcome unknown:'):
                return b.snapshot()
            b.notice = 'Manual edit outcome uncorrelated; disconnect and reconnect explicitly'
            b.retirement = b.notice
            raise RuntimeError('Manual edit not correlated; no replay or automatic reconnect')

    def _audition(self, gesture):
        b = self.backend
        with b.cv:
            if not self.available():
                raise RuntimeError('Connect explicitly; two actions and a fresh generation are required')
            generation, ticket = self.generation, self.ticket + 1
            before = set(b.files)
            self.receipt = None
            b.receipt = ''
        edit = b._command(gesture)
        with b.cv:
            receipt = self.receipt
            if (not receipt or receipt[:3] != (gesture, generation, ticket)
                    or set(b.files) != before
                    or not self._correlated(edit, generation, ticket, receipt[3])):
                self.generation, self.receipt = None, None
                b.receipt = ''
                b.notice = 'Audition edit outcome uncorrelated; disconnect and reconnect explicitly'
                if not (not edit['connected'] and edit['notice'].startswith('REFUSED intervention outcome unknown:')):
                    b.retirement = b.notice
                raise RuntimeError('Audition edit not correlated; no capture, replay or automatic reconnect')
            b.receipt = f'RECEIPT {gesture} generation={generation} ticket={ticket} {receipt[3]} acknowledged'
            capture = b._command('capture 500')
            if (len(b.capture_files) != 1 or b.capture_contaminated or self.receipt != receipt
                    or not self._correlated(capture, generation, ticket, receipt[3])):
                raise RuntimeError('Audition capture not correlated; no edit replay')
            name = next(iter(b.capture_files))
            self.labels[name] = f'{gesture.upper()} {receipt[3]}'
            b.files.update(b.capture_files)
            b.notice = f'{self.labels[name]} | {name} verified; step-clock audition'
            return b.snapshot()

    def _correlated(self, state, generation, ticket, outcome):
        m = STATUS.fullmatch(state['status'])
        return (state['connected'] and not state['closed'] and not state['notice']
                and self.generation == generation and self.ticket == ticket and m is not None
                and int(m[1]) == ticket and int(m[2]) == (3 if outcome == 'APPLIED' else 4))
