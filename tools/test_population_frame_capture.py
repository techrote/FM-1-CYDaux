"""Population capture consumer fault witness; no target or PCM claim."""
import json
from pathlib import Path
import tempfile
import unittest

from population_simulator_route import SimulatorRoute


HEADER = b"P6\n320 240\n255\n"
FRAME = HEADER + bytes(range(256)) * 900


class Client:
    def __init__(self, path, data, ok=True):
        self.path, self.data, self.ok = path, data, ok
        self.sent = []

    def send(self, line):
        self.sent.append(line)
        if self.data is not None:
            self.path.write_bytes(self.data)

    def read(self):
        return json.dumps({"ok": self.ok})


class FrameCaptureTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "frame with spaces.ppm"

    def route(self, data, ok=True):
        route = SimulatorRoute.__new__(SimulatorRoute)
        route.trace = []
        route.client = Client(self.path, data, ok)
        return route

    def test_reject_incomplete_or_invalid_frame(self):
        cases = [FRAME[:-n] for n in range(1, 16)]
        cases += [b"", FRAME[:1000], FRAME + b"\x00", b"P3" + FRAME[2:],
                  FRAME.replace(b"320 240", b"240 320", 1)]
        for i, data in enumerate(cases):
            with self.subTest(case=i):
                route = self.route(data)
                line = "frame " + str(self.path)
                with self.assertRaisesRegex(RuntimeError, "invalid framebuffer"):
                    route.command(line)
                self.assertEqual(route.client.sent, [line])
                self.assertEqual(route.trace, [{"command": line, "state": {"ok": True}}])

    def test_reject_missing_frame(self):
        route = self.route(None)
        with self.assertRaisesRegex(RuntimeError, "cannot read framebuffer"):
            route.command("frame " + str(self.path))

    def test_valid_frame_and_overwrite(self):
        route = self.route(FRAME)
        line = "frame " + str(self.path)
        self.assertEqual(route.command(line), {"ok": True})
        self.assertEqual(self.path.read_bytes(), FRAME)
        route.client.data = HEADER + b"\x00" * (320 * 240 * 3)
        self.assertEqual(route.command(" \tframe\t" + str(self.path)), {"ok": True})
        self.assertEqual(self.path.read_bytes(), route.client.data)
        self.assertEqual(len(route.trace), 2)

    def test_negative_ack_and_non_frame(self):
        route = self.route(None, ok=False)
        with self.assertRaisesRegex(RuntimeError, "ok.*False"):
            route.command("frame " + str(self.path))
        route.client.ok = True
        self.assertEqual(route.command("state"), {"ok": True})
        self.assertFalse(self.path.exists())
        self.assertEqual(len(route.trace), 2)


if __name__ == "__main__":
    unittest.main()
