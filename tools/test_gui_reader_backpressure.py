"""Actual child pipes and bounded queue; no FM-1 or graphical witness."""
import queue
import subprocess
import sys
import threading
import time
import unittest

from ecophon_tcp_gui import Desktop, READER_FAILURE

CHILD = r'''
import sys
mode = sys.argv[1]
for i in range(300 if mode in ('data', 'ordered') else 256):
    print(i, flush=True)
if mode in ('fault', 'fault_live'):
    sys.stdin.readline()
    sys.stdout.buffer.write(b'\xff\n')
    sys.stdout.buffer.flush()
'''


class ReaderBackpressure(unittest.TestCase):
    def exercise(self, mode, abandon):
        d = Desktop.__new__(Desktop)
        d.events = queue.Queue(maxsize=256)
        d.reader_stop = threading.Event()
        d.p = subprocess.Popen([sys.executable, '-u', '-c', CHILD, mode],
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                               encoding='utf-8')
        reader = threading.Thread(target=d.read, daemon=True)
        reader.start()
        try:
            deadline = time.monotonic() + 3
            while not d.events.full():
                self.assertLess(time.monotonic(), deadline)
                time.sleep(.005)
            if mode in ('fault', 'fault_live'):
                d.p.stdin.write('trigger\n'); d.p.stdin.flush()
            self.assertEqual(d.p.wait(timeout=3), 0)
            if abandon:
                self.assertTrue(reader.is_alive())
                d.reader_stop.set()
                reader.join(timeout=.75)
                self.assertFalse(reader.is_alive(), 'reader stranded on full queue after UI teardown')
            else:
                records = []
                while True:
                    event = d.events.get(timeout=3)
                    if event is None or event is READER_FAILURE:
                        break
                    records.append(event)
                self.assertEqual(records, [str(i) for i in range(300 if mode == 'ordered' else 256)])
                self.assertIs(event, READER_FAILURE if mode == 'fault_live' else None)
                reader.join(timeout=3)
                self.assertFalse(reader.is_alive())
        finally:
            d.reader_stop.set()
            if d.p.poll() is None:
                d.p.kill()
            d.p.wait(timeout=3)
            # Drain for safe cleanup even on the defective predecessor.
            deadline = time.monotonic() + 3
            while reader.is_alive() and time.monotonic() < deadline:
                try: d.events.get(timeout=.05)
                except queue.Empty: pass
            reader.join(timeout=1)
            d.p.stdin.close(); d.p.stdout.close()

    def test_data_teardown(self): self.exercise('data', True)
    def test_eof_teardown(self): self.exercise('eof', True)
    def test_fault_teardown(self): self.exercise('fault', True)
    def test_ordered_delivery(self): self.exercise('ordered', False)
    def test_fault_delivery(self): self.exercise('fault_live', False)


if __name__ == '__main__':
    unittest.main()
