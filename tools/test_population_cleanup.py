"""Fault-injected supervisor teardown; not a target or PCM qualification."""
from contextlib import ExitStack
from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from population_simulator_route import SimulatorRoute


class CleanupTests(unittest.TestCase):
    def route(self, out, events):
        route = SimulatorRoute.__new__(SimulatorRoute)
        route.sock = route.server = route.client = route.target = None
        route.out = out
        route.trace = [{"command": "state", "state": {"ok": True}}]
        route.stack = ExitStack()
        route.stack.callback(events.append, "logs")
        return route

    def child(self, events, name, failure=False):
        def close():
            events.append(name)
            if failure:
                raise OSError(name)
        return SimpleNamespace(close=close, p=Mock())

    def test_client_failure_does_not_skip_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            events = []
            route = self.route(Path(tmp), events)
            route.client = self.child(events, "client", True)
            # A real OS child proves teardown is not just a recorded call.
            process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
            def close_target():
                events.append("target")
                process.kill()
                process.wait(timeout=10)
            route.target = SimpleNamespace(close=close_target, p=process)
            try:
                with self.assertRaisesRegex(OSError, "client"):
                    route.close()
                self.assertIsNotNone(process.poll())
                self.assertEqual(events, ["client", "target", "logs"])
                self.assertEqual(json.loads((route.out / "command-trace.json").read_text()), route.trace)
            finally:
                if process.poll() is None:
                    process.kill()
                process.wait(timeout=10)

    def test_trace_failure_closes_log_handles(self):
        with tempfile.TemporaryDirectory() as tmp:
            events = []
            route = self.route(Path(tmp), events)
            (route.out / "command-trace.json").mkdir()
            log = route.stack.enter_context((route.out / "child.log").open("w"))
            route.client = self.child(events, "client")
            route.target = self.child(events, "target")
            with self.assertRaises(OSError):
                route.close()
            self.assertTrue(log.closed)
            self.assertEqual(events, ["client", "target", "logs"])

    def test_normal_and_partial_startup_cleanup(self):
        for children in ((), ("client",), ("target",), ("client", "target")):
            with self.subTest(children=children), tempfile.TemporaryDirectory() as tmp:
                events = []
                route = self.route(Path(tmp), events)
                for name in children:
                    setattr(route, name, self.child(events, name))
                route.close()
                self.assertEqual(events, list(children) + ["logs"])
                self.assertEqual(json.loads((route.out / "command-trace.json").read_text()), route.trace)

    def test_target_failure_still_writes_trace(self):
        with tempfile.TemporaryDirectory() as tmp:
            events = []
            route = self.route(Path(tmp), events)
            route.client = self.child(events, "client")
            route.target = self.child(events, "target", True)
            with self.assertRaisesRegex(OSError, "target"):
                route.close()
            self.assertEqual(events, ["client", "target", "logs"])
            self.assertEqual(json.loads((route.out / "command-trace.json").read_text()), route.trace)


if __name__ == "__main__":
    unittest.main()
