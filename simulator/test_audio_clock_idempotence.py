"""A duplicate clock-start is not a PCM consumption heartbeat."""
import json
import os
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from urllib.request import Request, urlopen

from run import Engine, find_binary, handler_factory


class AudioClockIdempotenceTests(unittest.TestCase):
    def test_duplicate_clock_on_cannot_keep_a_score_alive(self):
        engine = Engine(find_binary(os.environ.get("FM1_CYD_SIMULATOR"), build=False))
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler_factory(engine))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_port}"

        def post(path, body):
            request = Request(base + path, json.dumps(body).encode(),
                              {"Content-Type": "application/json"})
            with urlopen(request, timeout=3) as response:
                return response.read()

        def control(name, value):
            return json.loads(post("/api/control", {"name": name, "value": value}))

        def tap(x, y):
            return json.loads(post("/api/touch", {"phase": "tap", "x": x, "y": y}))

        def audio():
            return post("/api/audio", {"frames": 4096})[24:]

        try:
            control("eco", "on")
            control("audio-clock", "on")
            tap(30, 220)
            self.assertTrue(tap(200, 8)["eco"]["arcActive"])
            self.assertTrue(any(audio()))
            serial = engine.audio_serial
            # Repeated explicit starts may open a fresh clock after expiry,
            # but cannot keep the old performance alive without PCM.
            deadline = time.monotonic() + 1.65
            while time.monotonic() < deadline:
                control("audio-clock", "on")
                time.sleep(0.08)
            with urlopen(base + "/api/state", timeout=3) as response:
                state = json.load(response)
            self.assertEqual(engine.audio_serial, serial)
            self.assertFalse(state["eco"]["running"])
            self.assertFalse(state["eco"]["arcActive"])
            ticks = state["eco"]["ticks"]
            self.assertEqual(audio(), bytes(8192))
            self.assertEqual(engine.state["eco"]["ticks"], ticks)
            control("audio-clock", "off")
            control("audio-clock", "on")
            tap(30, 220)
            self.assertTrue(any(audio()))
            self.assertFalse(engine.state["eco"]["arcActive"])
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)
            engine.close()


if __name__ == "__main__":
    unittest.main()
