"""Reader failure must retire the desktop on the UI thread; no virtual target claim."""
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
import unittest

from ecophon_tcp_gui import Desktop

CHILD = """
import sys, time
print('COMMANDS fixture', flush=True)
sys.stdin.readline()
if sys.argv[1] == 'bad':
    sys.stdout.buffer.write(b'\\xff\\n')
    sys.stdout.buffer.flush()
    time.sleep(30)
"""


class ReaderFailure(unittest.TestCase):
    def exercise(self, mode, pending=False, closing=False):
        d = Desktop.__new__(Desktop)
        tcl = tk.Tcl()
        d.events = queue.Queue(maxsize=256)
        d.reader_stop = threading.Event()
        d.ready = d.closed = d.failed = d.connected = d.pending = False
        d.closing = None
        d.connect_pending = False
        d.capture_request = d.edit_request = d.audition = d.generation = None
        d.command_deadline = None
        d.receipt, d.retirement, d.status = (tk.StringVar(tcl) for _ in range(3))
        d.p = subprocess.Popen([sys.executable, '-u', '-c', CHILD, mode],
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                               encoding='utf-8', start_new_session=True)
        errors = []
        old_hook = threading.excepthook
        threading.excepthook = lambda args: errors.append(args.exc_type.__name__)
        reader = threading.Thread(target=d.read, daemon=True)
        try:
            reader.start()
            d.consume(d.events.get(timeout=3))
            self.assertTrue(d.ready)
            d.pending = pending
            d.closing = 1 if closing else None
            d.connected = True
            d.generation = 1
            if pending:
                d.edit_request = {'gesture': 'rain'}
                d.command_deadline = 12345
            d.p.stdin.write('trigger\n'); d.p.stdin.flush()
            reader.join(timeout=3)
            self.assertFalse(reader.is_alive(), 'reader did not terminate')
            while not d.events.empty():
                d.consume(d.events.get_nowait())
            self.assertFalse(errors, f'uncaught reader exception: {errors}')
            self.assertTrue(d.closed)
            self.assertFalse(d.ready or d.connected or d.pending)
            self.assertIsNone(d.generation)
            self.assertIsNone(d.edit_request)
            self.assertIsNone(d.command_deadline)
            if mode == 'bad' and not closing:
                self.assertTrue(d.failed)
                self.assertIn('read failed', d.retirement.get())
                self.assertIn('no replay', d.retirement.get())
                self.assertNotEqual(d.p.wait(timeout=3), 0)
            elif pending and not closing:
                self.assertTrue(d.failed)
                self.assertIn('exited during command', d.retirement.get())
            else:
                self.assertFalse(d.failed)
            d.consume('COMMANDS stale')
            self.assertFalse(d.ready)
        finally:
            if d.p.poll() is None:
                d.p.kill()
            d.p.wait(timeout=3)
            reader.join(timeout=3)
            d.p.stdin.close(); d.p.stdout.close()
            threading.excepthook = old_hook

    def test_invalid_idle(self): self.exercise('bad')
    def test_invalid_pending(self): self.exercise('bad', pending=True)
    def test_invalid_closing(self): self.exercise('bad', pending=True, closing=True)
    def test_clean_idle(self): self.exercise('clean')
    def test_clean_pending(self): self.exercise('clean', pending=True)


if __name__ == '__main__':
    unittest.main()
