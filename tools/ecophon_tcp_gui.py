#!/usr/bin/env python3
"""Opt-in Ecophon desktop for the existing virtual console (no hardware)."""
import argparse
import os
from pathlib import Path
import queue
import re
import signal
import struct
import subprocess
import tempfile
import threading
import time
import tkinter as tk
from tkinter import ttk
import wave
import webbrowser

COMMANDS = ('play', 'home', 'connect', 'disconnect', 'dry', 'rain', 'capture 100', 'capture 500', 'capture 1000')
CAPTURE = re.compile(r'CAPTURE (take-\d{3}\.wav) values=(\d+) nonzero=(\d+)')

RECEIPT = re.compile(r'RECEIPT (rain|dry) generation=([0-9]{1,10}) ticket=([0-9]{1,10}) (APPLIED|UNCHANGED) acknowledged')
READY = re.compile(r'LINK ready generation=([0-9]{1,10})')
ACK_STATUS = re.compile(r'STATUS ready=true idle=true last_ack=true ticket=([0-9]{1,10}) outcome=([0-9]{1,10}) \(historical receipt; not live telemetry\)')

TERMINAL_STATUS = re.compile(r'STATUS ready=(?:true|false) idle=(?:true|false) last_ack=(?:true|false) ticket=[0-9]{1,10} outcome=[0-9]{1,10} \(historical receipt; not live telemetry\)')

READER_FAILURE = object()

class Desktop:
    def __init__(self, root, argv, takes):
        self.root, self.takes = root, Path(takes)
        self.events = queue.Queue(maxsize=256)
        self.reader_stop = threading.Event()
        self.p = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, text=True, bufsize=1, start_new_session=True)
        self.ready = self.connected = self.pending = self.closed = False
        self.closing = None
        self.failed = False
        self.command_timeout = 120.0
        self.command_deadline = None
        self.capture_request = None
        self.edit_request = None
        self.remaining = 120
        self.files = {}
        self.generation, self.last_ticket = None, 0
        self.generation_highwater = 0
        self.connect_pending = False
        self.audition = None
        self.receipt = tk.StringVar(value='No acknowledged receipt')
        self.status = tk.StringVar(value='Starting virtual target')
        self.notice = tk.StringVar(value='')
        self.retirement = tk.StringVar(value='')  # historical unknown outcome, not a current receipt
        root.title('CYDaux | Ecophon virtual performance')
        root.geometry('740x630')
        f = ttk.Frame(root, padding=16); f.pack(fill='both', expand=True)
        ttk.Label(f, text='ECOPHON / Virtual performance', font=('TkDefaultFont', 18, 'bold')).pack(anchor='w')
        ttk.Label(f, text='Step-clock • historical receipts only • no physical route').pack(anchor='w')
        for var in (self.status, self.receipt, self.notice, self.retirement):
            ttk.Label(f, textvariable=var, wraplength=690).pack(anchor='w', pady=4)
        controls = ttk.Frame(f); controls.pack(fill='x')
        self.buttons = {}
        for i, cmd in enumerate(COMMANDS):
            b = ttk.Button(controls, text=cmd.upper(), command=lambda c=cmd: self.send(c))
            b.grid(row=i//3, column=i%3, sticky='ew', padx=3, pady=3)
            self.buttons[cmd] = b
        for i, gesture in enumerate(('rain', 'dry')):
            b = ttk.Button(controls, text=f'{gesture.upper()} + 500 ms audition',
                           command=lambda g=gesture: self.start_audition(g))
            b.grid(row=3, column=i, sticky='ew', padx=3, pady=3)
            self.buttons['audition ' + gesture] = b
        for i in range(3): controls.columnconfigure(i, weight=1)
        self.listbox = tk.Listbox(f, height=6); self.listbox.pack(fill='x', pady=8)
        ttk.Button(f, text='Open selected WAV', command=self.open_take).pack(anchor='w')
        ttk.Label(f, text=str(takes), wraplength=690).pack(anchor='w')
        root.protocol('WM_DELETE_WINDOW', self.close)
        self.reader = threading.Thread(target=self.read, daemon=True)
        self.reader.start()
        self.poll()

    def enqueue(self, event):
        # Keep ordered backpressure while the UI is alive; teardown may abandon
        # unread records once no consumer remains.
        while not self.reader_stop.is_set():
            try:
                self.events.put(event, timeout=.05)
                return True
            except queue.Full:
                pass
        return False

    def read(self):
        try:
            for line in self.p.stdout:
                if not self.enqueue(line.rstrip()):
                    return
        except (OSError, ValueError):
            # Notify the UI thread; never update Tk or retire from this reader.
            self.enqueue(READER_FAILURE)
            return
        self.enqueue(None)

    def send(self, cmd):
        if cmd not in COMMANDS or not self.ready or self.pending or self.closed or self.closing or not self.remaining:
            return False
        if cmd in ('rain', 'dry') and (not self.connected or self.generation is None):
            return False
        self.pending = True
        self.connect_pending = cmd == 'connect' and not self.connected
        self.edit_request = (dict(gesture=cmd, generation=self.generation,
                                  ticket=self.last_ticket+1, ack=None, invalid=False)
                             if cmd in ('rain', 'dry') and self.audition is None else None)
        if self.edit_request is not None:
            self.receipt.set('Waiting for correlated intervention receipt')
        self.capture_request = (dict(ms=int(cmd.split()[1]), take=None, invalid=False)
                                if cmd.startswith('capture ') else None)
        self.command_deadline = time.monotonic() + self.command_timeout
        self.remaining -= 1
        self.notice.set('')
        try:
            self.p.stdin.write(cmd + '\nstatus\n'); self.p.stdin.flush()
        except (OSError, ValueError):
            self.fail_command('Command write failed; outcome unknown; no replay; restart explicitly')
            return False
        return True

    def start_audition(self, gesture):
        # One explicit edit followed by one capture, never a mutation replay.
        if (gesture not in ('rain', 'dry') or self.audition is not None or
                self.generation is None or self.remaining < 2):
            return False
        self.audition = dict(gesture=gesture, generation=self.generation,
                             ticket=self.last_ticket+1, phase='edit', ack=None,
                             take=None, invalid=False)
        if not self.send(gesture):
            self.audition = None
            return False
        self.receipt.set('Waiting for correlated audition receipt')
        return True

    def finish_audition(self, status):
        a = self.audition
        if a is None:
            return
        match = ACK_STATUS.fullmatch(status)
        correlated = (not a['invalid'] and a['ack'] is not None and
                      self.connected and self.generation == a['generation'] and
                      match is not None and int(match[1]) == a['ticket'] and
                      int(match[2]) == (3 if a['ack'] == 'APPLIED' else 4))
        if a['phase'] == 'edit' and correlated and self.closing is None:
            self.last_ticket = a['ticket']
            self.receipt.set(f"RECEIPT {a['gesture']} generation={a['generation']} "
                             f"ticket={a['ticket']} {a['ack']} acknowledged")
            a['phase'] = 'capture'
            if self.send('capture 500'):
                return
        elif a['phase'] == 'capture' and correlated and a['take'] is not None:
            name = a['take']
            self.notice.set(f"{a['gesture'].upper()} {a['ack']} | {name} verified; step-clock audition")
            index = list(self.files).index(name)
            label = self.listbox.get(index)
            self.listbox.delete(index)
            self.listbox.insert(index, f"{label} | {a['gesture'].upper()} {a['ack']}")
            self.listbox.selection_clear(0, 'end')
            self.listbox.selection_set(index)
            self.listbox.see(index)
            self.audition = None
            return
        if a['phase'] == 'edit' and not correlated:
            self.generation = None  # explicit disconnect/connect required before another audition
            self.receipt.set('No correlated audition receipt')
        self.audition = None
        if not self.failed:
            self.notice.set('Audition incomplete; no automatic edit replay or reconnect')

    def finish_capture(self, status):
        request, self.capture_request = self.capture_request, None
        if request is None:
            return
        a = self.audition
        if a is not None:
            match = ACK_STATUS.fullmatch(status)
            if (a['phase'] != 'capture' or a['invalid'] or a['ack'] is None or
                    self.generation != a['generation'] or not self.connected or
                    match is None or int(match[1]) != a['ticket'] or
                    int(match[2]) != (3 if a['ack'] == 'APPLIED' else 4)):
                request['invalid'] = True
        if request['invalid'] or request['take'] is None or self.closing is not None:
            self.notice.set('Capture failed verification')
            if a is not None: a['invalid'] = True
            return
        name, path, count, nonzero = request['take']
        self.files[name] = (path, count, nonzero)
        self.listbox.insert('end', f'{name} | {count/88200:.3f} s | {nonzero}/{count} nonzero')
        if a is not None: a['take'] = name

    def finish_edit(self, status):
        request, self.edit_request = self.edit_request, None
        if request is None:
            return
        match = ACK_STATUS.fullmatch(status)
        if (not request['invalid'] and request['ack'] is not None and
                self.closing is None and self.connected and
                self.generation == request['generation'] and match is not None and
                int(match[1]) == request['ticket'] and
                int(match[2]) == (3 if request['ack'] == 'APPLIED' else 4)):
            self.last_ticket = request['ticket']
            self.receipt.set(f"RECEIPT {request['gesture']} generation={request['generation']} "
                             f"ticket={request['ticket']} {request['ack']} acknowledged")
            return
        self.generation = None
        self.receipt.set('No correlated intervention receipt')
        self.notice.set('Intervention outcome uncorrelated; disconnect and reconnect explicitly; no replay')

    def fail_command(self, reason):
        # A sent command cannot be undone. Retire this local evaluator rather
        # than accept late records or replay a possibly applied intervention.
        self.failed = True
        self.connect_pending = False
        self.capture_request = None
        self.edit_request = None
        self.audition = None
        self.generation = None
        self.ready = self.connected = self.pending = False
        self.command_deadline = None
        self.receipt.set('No acknowledged receipt')
        previous = self.retirement.get()
        self.retirement.set(f'{previous} | {reason}' if previous else reason)
        self.status.set('Virtual target unavailable; restart explicitly')
        try: os.killpg(self.p.pid, signal.SIGKILL)
        except ProcessLookupError: pass

    def consume(self, line):
        if line is READER_FAILURE:
            if not self.failed and not self.closed and self.closing is None:
                self.fail_command('Console read failed; outcome unknown; no replay; restart explicitly')
            line = None
        if line is None:
            self.closed = True
            self.connect_pending = False
            self.capture_request = None
            self.edit_request = None
            self.audition = None
            self.generation = None
            if self.pending and self.closing is None:
                self.fail_command('Target exited during command; outcome unknown; no replay; restart explicitly')
            self.ready = self.connected = self.pending = False
            self.command_deadline = None
            if not self.failed:
                self.status.set('Target exited; no live state')
            self.receipt.set('No acknowledged receipt')
        elif self.failed or self.closed:
            return  # queued records cannot revive a retired evaluator
        elif line.startswith('COMMANDS '):
            self.ready = True
            self.status.set('Ready; connect explicitly')
        elif line.startswith('LINK ready'):
            m = READY.fullmatch(line)
            generation = int(m[1]) if m else 0
            authorized = (self.pending and self.connect_pending and self.closing is None
                          and self.generation_highwater < generation <= 0xffffffff)
            self.connect_pending = False  # one readiness record per explicit connect
            if not authorized:
                self.generation = None
                if self.audition is not None: self.audition['invalid'] = True
                if self.edit_request is not None: self.edit_request['invalid'] = True
                if self.capture_request is not None: self.capture_request['invalid'] = True
                self.receipt.set('No correlated connection generation')
                self.notice.set('Unexpected connection readiness; disconnect and reconnect explicitly')
                return
            self.generation_highwater = generation
            self.generation, self.last_ticket = generation, 0
            self.connected = True
            self.receipt.set('No acknowledged receipt in this generation')
        elif line.startswith(('LINK disconnected', 'LINK idle retirement')):
            self.connect_pending = False
            self.generation = None
            if self.audition is not None: self.audition['invalid'] = True
            if self.edit_request is not None: self.edit_request['invalid'] = True
            self.connected = False
            self.receipt.set('Session retired; previous receipts historical')
        elif (m := RECEIPT.fullmatch(line)):
            fresh = (int(m[2]) == self.generation and int(m[3]) == self.last_ticket+1)
            if self.edit_request is not None:
                request = self.edit_request
                if (self.pending and fresh and request['ack'] is None and
                        (m[1], int(m[2]), int(m[3])) ==
                        (request['gesture'], request['generation'], request['ticket'])):
                    request['ack'] = m[4]
                else:
                    request['invalid'] = True
                return
            if self.audition is None:
                if self.capture_request is not None:
                    self.capture_request['invalid'] = True
                self.generation = None
                self.receipt.set('No correlated intervention receipt')
                self.notice.set('Unsolicited receipt; disconnect and reconnect explicitly')
                return
            a = self.audition
            if (self.pending and a['phase'] == 'edit' and fresh and a['ack'] is None and
                    (m[1], int(m[2]), int(m[3])) == (a['gesture'], a['generation'], a['ticket'])):
                a['ack'] = m[4]
            else:
                a['invalid'] = True
                if a['phase'] == 'capture':
                    self.generation = None
                    self.receipt.set('No correlated intervention receipt')
        elif line.startswith('RECEIPT '):
            self.fail_command('Malformed intervention receipt; outcome unknown; no replay; restart explicitly')
        elif line.startswith('STATUS '):
            if (self.pending and line != 'STATUS disconnected; no live telemetry'
                    and not TERMINAL_STATUS.fullmatch(line)):
                self.fail_command('Malformed terminal status; outcome unknown; no replay; restart explicitly')
                return
            self.connected = line.startswith('STATUS ready=true')
            if not self.connected:
                self.generation = None
                self.receipt.set('No acknowledged receipt')
            self.pending = False
            self.connect_pending = False
            self.command_deadline = None
            self.status.set(line)
            self.finish_edit(line)
            self.finish_capture(line)
            self.finish_audition(line)
        elif line.startswith('REFUSED '):
            self.connect_pending = False
            if self.edit_request is not None: self.edit_request['invalid'] = True
            if self.capture_request is not None: self.capture_request['invalid'] = True
            if self.audition is not None: self.audition['invalid'] = True
            if line.startswith(('REFUSED intervention outcome unknown:', 'REFUSED discovery retired:')):
                self.retirement.set(line)
                self.notice.set('')
            else:
                self.notice.set(line)
        elif line.startswith('CAPTURE '):
            request = self.capture_request
            if not self.pending or request is None or self.closing is not None:
                self.notice.set('Unsolicited capture excluded')
                if self.audition is not None: self.audition['invalid'] = True
                return
            try:
                m = CAPTURE.fullmatch(line)
                if m is None:
                    raise ValueError('malformed capture record')
                name, count, nonzero = m.groups(); count, nonzero = int(count), int(nonzero)
                path = self.takes / name
                if (request['invalid'] or request['take'] is not None or name in self.files or
                        not 0 < count <= 100000 or count % 2 or nonzero > count or
                        abs(count*1000 - request['ms']*88200) > 768000 or path.is_symlink()):
                    raise ValueError('invalid, duplicate or wrong-duration take')
                with wave.open(str(path), 'rb') as w:
                    if (w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()*2) != (2, 2, 44100, count):
                        raise ValueError('invalid WAV metadata')
                    data = w.readframes(w.getnframes())
                if len(data) != count*2 or sum(v != 0 for (v,) in struct.iter_unpack('<h', data)) != nonzero:
                    raise ValueError('invalid PCM')
                request['take'] = (name, path, count, nonzero)
            except (OSError, EOFError, ValueError, wave.Error):
                request['invalid'] = True
                self.notice.set('Capture failed verification')
                if self.audition is not None: self.audition['invalid'] = True

    def open_take(self):
        if selected := self.listbox.curselection():
            path = list(self.files.values())[selected[0]][0]
            webbrowser.open(path.resolve().as_uri())

    def close(self):
        if self.closing is not None:
            return
        self.closing = time.monotonic()
        self.connect_pending = False
        self.capture_request = None
        self.edit_request = None
        self.audition = None
        self.ready = False
        try:
            if not self.failed:
                self.p.stdin.write('quit\n'); self.p.stdin.flush()
            self.p.stdin.close()
        except (OSError, ValueError):
            pass

    def poll(self):
        if (self.pending and self.closing is None and self.command_deadline is not None
                and time.monotonic() >= self.command_deadline):
            self.fail_command('Command timed out; outcome unknown; no replay; restart explicitly')
        for _ in range(100):
            try: self.consume(self.events.get_nowait())
            except queue.Empty: break
        for cmd, button in self.buttons.items():
            enabled = self.ready and not self.pending and not self.closed and self.closing is None and self.remaining
            if cmd in ('dry', 'rain'): enabled = enabled and self.connected and self.generation is not None
            if cmd.startswith('audition '):
                enabled = enabled and self.connected and self.generation is not None and self.remaining >= 2
            button.configure(state='normal' if enabled else 'disabled')
        if self.closing is not None:
            if self.p.poll() is not None and self.closed:
                self.root.destroy(); return
            if time.monotonic() - self.closing > 5:
                try: os.killpg(self.p.pid, signal.SIGKILL)
                except ProcessLookupError: pass
                self.p.wait(timeout=5)
                self.root.destroy(); return
        self.root.after(40, self.poll)


def smoke(root, desktop):
    """Invoke actual Tk buttons; backend is supplied by the caller."""
    def until(pred, seconds=120):
        deadline = time.monotonic() + seconds
        while not pred():
            root.update(); time.sleep(.01)
            assert time.monotonic() < deadline, 'GUI response timeout'
        root.update()
    def action(cmd):
        assert str(desktop.buttons[cmd]['state']) == 'normal', cmd
        desktop.buttons[cmd].invoke()
        until(lambda: not desktop.pending)
        assert not desktop.closed, cmd
    until(lambda: desktop.ready)
    assert str(desktop.buttons['rain']['state']) == 'disabled'
    action('play'); action('connect'); action('rain')
    assert 'rain generation=1 ticket=1 APPLIED acknowledged' in desktop.receipt.get()
    action('capture 100'); assert list(desktop.files.values())[-1][2] > 0
    action('dry'); assert 'dry generation=1 ticket=2 APPLIED acknowledged' in desktop.receipt.get()
    action('capture 100'); assert list(desktop.files.values())[-1][2] > 0
    action('disconnect'); assert not desktop.connected and not desktop.send('rain')
    action('connect'); action('rain')
    assert 'rain generation=2 ticket=1 APPLIED acknowledged' in desktop.receipt.get()
    action('capture 100'); assert list(desktop.files.values())[-1][2] > 0
    # Qualify the new button on the same actual virtual target, without another build.
    action('audition dry')
    receipt = RECEIPT.fullmatch(desktop.receipt.get())
    assert receipt and receipt.groups()[:3] == ('dry', '2', '2')
    assert desktop.listbox.get(3).endswith('DRY ' + receipt[4])
    assert desktop.listbox.curselection() == (3,)
    assert list(desktop.files.values())[-1][2] > 0
    print('GUI AUDITION PASS: correlated DRY edit and verified 500 ms capture')
    action('home'); action('capture 100'); assert list(desktop.files.values())[-1][2] == 0
    assert len(desktop.files) == 5
    desktop.close(); until(lambda: desktop.closed)
    assert desktop.p.wait(timeout=5) == 0
    print('GUI PASS: shared console commands, 4 acknowledged edits, reconnect, 5 verified WAVs, HOME silence')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--smoke', nargs=2, metavar=('EMULATOR', 'XIP'))
    parser.add_argument('--output', type=Path, default=Path('ecophon-owner-results/gui-takes'))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    takes = Path(tempfile.mkdtemp(prefix='session-', dir=args.output)).resolve()
    if args.smoke:
        argv = [*args.smoke, str(takes), '--interactive']
    else:
        argv = ['bash', str(Path(__file__).resolve().with_name('ecophon_tcp_target_ci.sh')), '--interactive', str(takes)]
    root = tk.Tk(); desktop = Desktop(root, argv, takes)
    try:
        if args.smoke: smoke(root, desktop)
        else: root.mainloop()
    finally:
        desktop.reader_stop.set()
        if desktop.p.poll() is None:
            try: os.killpg(desktop.p.pid, signal.SIGKILL)
            except ProcessLookupError: pass
            desktop.p.wait(timeout=5)
        desktop.reader.join(timeout=1)
        desktop.p.stdout.close()

if __name__ == '__main__': main()
