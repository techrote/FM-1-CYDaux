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

class Desktop:
    def __init__(self, root, argv, takes):
        self.root, self.takes = root, Path(takes)
        self.events = queue.Queue(maxsize=256)
        self.p = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, text=True, bufsize=1, start_new_session=True)
        self.ready = self.connected = self.pending = self.closed = False
        self.closing = None
        self.remaining = 120
        self.files = {}
        self.receipt = tk.StringVar(value='No acknowledged receipt')
        self.status = tk.StringVar(value='Starting virtual target')
        self.notice = tk.StringVar(value='')
        self.retirement = tk.StringVar(value='')  # historical unknown outcome, not a current receipt
        root.title('CYDaux | Ecophon virtual performance')
        root.geometry('740x560')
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
        for i in range(3): controls.columnconfigure(i, weight=1)
        self.listbox = tk.Listbox(f, height=6); self.listbox.pack(fill='x', pady=8)
        ttk.Button(f, text='Open selected WAV', command=self.open_take).pack(anchor='w')
        ttk.Label(f, text=str(takes), wraplength=690).pack(anchor='w')
        root.protocol('WM_DELETE_WINDOW', self.close)
        threading.Thread(target=self.read, daemon=True).start()
        self.poll()

    def read(self):
        for line in self.p.stdout:
            self.events.put(line.rstrip())
        self.events.put(None)

    def send(self, cmd):
        if cmd not in COMMANDS or not self.ready or self.pending or self.closed or self.closing or not self.remaining:
            return False
        if cmd in ('rain', 'dry') and not self.connected:
            return False
        self.pending = True
        self.remaining -= 1
        self.notice.set('')
        try:
            self.p.stdin.write(cmd + '\nstatus\n'); self.p.stdin.flush()
        except (OSError, ValueError):
            self.ready = self.connected = self.pending = False
            self.receipt.set('No acknowledged receipt')
            self.retirement.set('Command outcome unknown; no replay')
            return False
        return True

    def consume(self, line):
        if line is None:
            self.closed = True
            self.ready = self.connected = self.pending = False
            self.status.set('Target exited; no live state')
            self.receipt.set('No acknowledged receipt')
        elif line.startswith('COMMANDS '):
            self.ready = True
            self.status.set('Ready; connect explicitly')
        elif line.startswith('LINK ready generation='):
            self.connected = True
            self.receipt.set('No acknowledged receipt in this generation')
        elif line.startswith(('LINK disconnected', 'LINK idle retirement')):
            self.connected = False
            self.receipt.set('Session retired; previous receipts historical')
        elif line.startswith('RECEIPT ') and line.endswith(' acknowledged'):
            self.receipt.set(line)
        elif line.startswith('STATUS '):
            self.connected = line.startswith('STATUS ready=true')
            if not self.connected:
                self.receipt.set('No acknowledged receipt')
            self.pending = False
            self.status.set(line)
        elif line.startswith('REFUSED '):
            if line.startswith(('REFUSED intervention outcome unknown:', 'REFUSED discovery retired:')):
                self.retirement.set(line)
                self.notice.set('')
            else:
                self.notice.set(line)
        elif (m := CAPTURE.fullmatch(line)):
            name, count, nonzero = m.groups(); count, nonzero = int(count), int(nonzero)
            path = self.takes / name
            try:
                if name in self.files or count > 100000 or nonzero > count or path.is_symlink():
                    raise ValueError('invalid or duplicate take')
                with wave.open(str(path), 'rb') as w:
                    if (w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()*2) != (2, 2, 44100, count):
                        raise ValueError('invalid WAV metadata')
                    data = w.readframes(w.getnframes())
                if len(data) != count*2 or sum(v != 0 for (v,) in struct.iter_unpack('<h', data)) != nonzero:
                    raise ValueError('invalid PCM')
                self.files[name] = (path, count, nonzero)
                self.listbox.insert('end', f'{name} | {count/88200:.3f} s | {nonzero}/{count} nonzero')
            except (OSError, EOFError, ValueError, wave.Error):
                self.notice.set('Capture failed verification')

    def open_take(self):
        if selected := self.listbox.curselection():
            path = list(self.files.values())[selected[0]][0]
            webbrowser.open(path.resolve().as_uri())

    def close(self):
        if self.closing is not None:
            return
        self.closing = time.monotonic()
        self.ready = False
        try:
            self.p.stdin.write('quit\n'); self.p.stdin.flush(); self.p.stdin.close()
        except (OSError, ValueError):
            pass

    def poll(self):
        for _ in range(100):
            try: self.consume(self.events.get_nowait())
            except queue.Empty: break
        for cmd, button in self.buttons.items():
            enabled = self.ready and not self.pending and not self.closed and self.closing is None and self.remaining
            if cmd in ('dry', 'rain'): enabled = enabled and self.connected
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
    action('home'); action('capture 100'); assert list(desktop.files.values())[-1][2] == 0
    assert len(desktop.files) == 4
    desktop.close(); until(lambda: desktop.closed)
    assert desktop.p.wait(timeout=5) == 0
    print('GUI PASS: shared console commands, 3 acknowledged edits, reconnect, 4 verified WAVs, HOME silence')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--smoke', nargs=2, metavar=('EMULATOR', 'XIP'))
    parser.add_argument('--output', type=Path, default=Path('ecophon-tcp-results/gui-takes'))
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
        if desktop.p.poll() is None:
            try: os.killpg(desktop.p.pid, signal.SIGKILL)
            except ProcessLookupError: pass
            desktop.p.wait(timeout=5)
        desktop.p.stdout.close()

if __name__ == '__main__': main()
