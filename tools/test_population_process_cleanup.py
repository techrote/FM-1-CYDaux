"""Real child-process regression for the shared paired USB supervisor."""
import queue
import subprocess
import sys
import threading
import time
import unittest

from population_virtual_usb import Process


class ProcessCleanupTest(unittest.TestCase):
    def exercise(self, code, before_close):
        threads = set(threading.enumerate())
        child = Process([sys.executable, "-u", "-c", code], subprocess.DEVNULL)
        try:
            before_close(child)
            child.close()
            self.assertIsNotNone(child.p.poll())
            # The reader belongs to this Process; unrelated threads are not
            # expected in this standalone regression runner.
            for reader in set(threading.enumerate()) - threads:
                reader.join(timeout=.2)
            self.assertFalse(set(threading.enumerate()) - threads)
            self.assertTrue(child.p.stdin.closed)
            self.assertTrue(child.p.stdout.closed)
            child.close()
        finally:
            if child.p.poll() is None:
                child.p.kill()
            child.p.wait(timeout=10)
            # Rescue the predecessor's blocked reader after a failed assertion.
            deadline = time.monotonic() + 2
            while set(threading.enumerate()) - threads and time.monotonic() < deadline:
                try:
                    child.lines.get(timeout=.05)
                except queue.Empty:
                    pass
            child.p.stdin.close()
            child.p.stdout.close()

    def test_saturated_reader(self):
        def saturated(child):
            deadline = time.monotonic() + 5
            while not child.lines.full() and time.monotonic() < deadline:
                time.sleep(.01)
            self.assertTrue(child.lines.full())
        self.exercise("for i in range(10000): print(i)", saturated)

    def test_full_queue_at_natural_eof(self):
        def exited(child):
            child.p.wait(timeout=5)
            deadline = time.monotonic() + 5
            while not child.lines.full() and time.monotonic() < deadline:
                time.sleep(.01)
            self.assertTrue(child.lines.full())
        self.exercise("for i in range(256): print(i)", exited)

    def test_ordered_responses(self):
        def responses(child):
            for i in range(300):
                self.assertEqual(child.read(), str(i))
            with self.assertRaisesRegex(RuntimeError, "child closed response stream"):
                child.read()
        self.exercise("for i in range(300): print(i)", responses)

    def test_live_response(self):
        def respond(child):
            child.send("hello")
            self.assertEqual(child.read("READY "), "hello")
        self.exercise("import time; print('READY '+input()); time.sleep(60)", respond)

    def test_natural_eof(self):
        def eof(child):
            self.assertEqual(child.read("READY "), "done")
            with self.assertRaisesRegex(RuntimeError, "child closed response stream"):
                child.read()
        self.exercise("print('READY done')", eof)


if __name__ == "__main__":
    unittest.main()
