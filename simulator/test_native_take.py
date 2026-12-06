"""Actual native PCM take-export regression through the shipped loopback API."""
import hashlib
import io
import json
import struct
import threading
import time
import unittest
import wave
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from run import Engine, ThreadingHTTPServer, find_binary, handler_factory


class NativeTakeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.binary = find_binary()

    def setUp(self):
        self.engine = Engine(self.binary)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), handler_factory(self.engine))
        self.server.daemon_threads = True
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        self.server.shutdown()
        self.thread.join(timeout=2)
        self.server.server_close()
        self.engine.close()

    def call(self, path, body=None):
        req = Request(self.url + path, data=None if body is None else json.dumps(body).encode(),
                      headers={"Content-Type": "application/json"})
        with urlopen(req, timeout=5) as response:
            return response.read(), response.headers

    def post(self, path, body):
        return json.loads(self.call(path, body)[0])

    def control(self, name, value=""):
        return self.post("/api/control", {"name": name, "value": value})

    def status(self):
        return json.loads(self.call("/api/state")[0])["take"]

    def action(self, action):
        return self.post("/api/take", {"action": action, "id": self.status()["id"]})["take"]

    def note(self, note, velocity=100):
        return self.post("/api/note", {"note": note, "velocity": velocity})

    def tap(self, x, y):
        for phase in ("down", "up"):
            state = self.post("/api/touch", {"phase": phase, "x": x, "y": y})
        return state

    def pcm(self, frames):
        data = self.call("/api/audio", {"frames": frames})[0]
        magic, version, rate, generation, serial, count = struct.unpack("<4sIIIII", data[:24])
        self.assertEqual((magic, version, count, len(data)), (b"CYDA", 1, frames, 24 + frames * 2))
        return data[24:]

    def connect(self, profile="zaaggenz-native"):
        self.control("profile", profile)
        self.control("transport", "native")
        self.control("connect")
        self.control("audio-clock", "on")

    def refuse(self, path, body=None, code=400):
        with self.assertRaises(HTTPError) as error:
            self.call(path, body)
        self.assertEqual(error.exception.code, code)
        error.exception.close()

    def verify_download(self, take, pcm, rate):
        path = "/api/take.wav?id=" + take["id"]
        wav, headers = self.call(path)
        self.assertEqual(headers.get_content_type(), "audio/wav")
        self.assertIn(take["id"] + ".wav", headers["Content-Disposition"])
        with wave.open(io.BytesIO(wav), "rb") as reader:
            self.assertEqual((reader.getnchannels(), reader.getsampwidth(), reader.getframerate(),
                              reader.getnframes()), (1, 2, rate, len(pcm) // 2))
            self.assertEqual(reader.readframes(reader.getnframes()), pcm)
        receipt, headers = self.call("/api/take.json?id=" + take["id"])
        receipt = json.loads(receipt)
        self.assertEqual(receipt["pcm_sha256"], hashlib.sha256(pcm).hexdigest())
        self.assertEqual(receipt["wav_sha256"], hashlib.sha256(wav).hexdigest())
        self.assertEqual(receipt["native_binary_sha256"], hashlib.sha256(self.binary.read_bytes()).hexdigest())
        self.assertEqual(receipt["engine_source_revision"], take["sourceRevision"])
        self.assertEqual(receipt["generation"], take["generation"])
        self.assertEqual(receipt["frames"], len(pcm) // 2)
        self.assertEqual(receipt["sample_rate"], rate)
        self.assertEqual(receipt["take_id"], take["id"])
        self.assertIn(take["id"] + ".json", headers["Content-Disposition"])
        self.assertEqual(wav, self.call(path)[0], "repeat download must be immutable")

    def test_real_44100_pcm_stop_and_generation_isolation(self):
        self.refuse("/api/take", {"action": "start"})
        self.control("profile", "zaaggenz-native")
        self.control("transport", "wifi")
        self.control("connect")
        self.refuse("/api/take", {"action": "start"})
        self.connect()
        self.note(60)
        self.assertTrue(self.status()["canRecord"])
        take = self.action("start")
        self.refuse("/api/take", {"action": "start"})
        self.refuse("/api/take", {"action": "discard"})
        self.refuse("/api/take.wav?id=" + take["id"], code=409)
        captured = b"".join(self.pcm(n) for n in (333, 4096, 1024))
        self.assertTrue(any(captured))
        self.control("panic")
        sealed = self.status()
        self.assertFalse(sealed["active"])
        self.assertIn("generation changed", sealed["reason"])
        self.assertEqual(self.pcm(1024), bytes(2048))
        self.verify_download(sealed, captured, 44100)
        self.refuse("/api/take", {"action": "start"})
        self.action("discard")
        self.note(67)
        replacement = self.action("start")
        self.assertNotEqual(replacement["id"], take["id"])
        fresh = self.pcm(2048)
        stopped = self.action("stop")
        self.assertFalse(stopped["active"])
        self.assertTrue(any(self.pcm(1024)), "recording stop must not stop performance")
        self.verify_download(stopped, fresh, 44100)
        self.refuse("/api/take.wav?id=" + take["id"], code=409)
        self.refuse("/api/take.json?id=" + take["id"], code=409)
        self.assertEqual(self.status()["frames"], 2048)

    def test_stale_tab_cannot_stop_or_clear_replacement(self):
        self.connect()
        self.note(60)
        a = self.action("start")
        self.pcm(1024)
        self.post("/api/take", {"action": "stop", "id": a["id"]})
        self.post("/api/take", {"action": "discard", "id": a["id"]})
        self.note(67)
        b = self.action("start")
        pcm = self.pcm(2048)
        self.assertTrue(any(pcm))
        self.refuse("/api/take", {"action": "stop", "id": a["id"]})
        self.assertTrue(self.status()["active"])
        self.post("/api/take", {"action": "stop", "id": b["id"]})
        self.refuse("/api/take", {"action": "discard", "id": a["id"]})
        self.refuse("/api/take", {"action": "discard"})
        self.verify_download(self.status(), pcm, 44100)
        self.post("/api/take", {"action": "discard", "id": b["id"]})
        self.assertFalse(self.status()["occupied"])

    def test_ecophon_real_24000_pcm_bounded_take(self):
        self.control("eco", "on")
        self.control("audio-clock", "on")
        self.assertTrue(self.tap(30, 220)["eco"]["running"])
        started = self.action("start")
        self.assertTrue(self.tap(190, 9)["eco"]["arcActive"])
        expected = bytearray()
        target = 60 * 24000 * 2
        # The last actual block crosses the recording cap. Keep consuming
        # actual PCM after the cap and verify those extra samples are excluded.
        while len(expected) < target:
            expected.extend(self.pcm(4096))
        self.pcm(1024)
        final = self.status()
        self.assertEqual(final["id"], started["id"])
        self.assertFalse(final["active"])
        self.assertEqual(final["frames"], 60 * 24000)
        self.assertIn("limit", final["reason"])
        self.assertTrue(any(expected))
        self.verify_download(final, bytes(expected[:target]), 24000)
        self.assertTrue(self.engine.state["eco"]["running"])

    def test_remaining_native_consumers_use_same_export(self):
        self.connect("xenoresonator-native")
        self.note(48)
        xeno = self.action("start")
        raw = self.pcm(4096)
        self.assertTrue(any(raw))
        stopped = self.action("stop")
        self.verify_download(stopped, raw, xeno["rate"])
        self.action("discard")
        self.control("audio-clock", "off")
        self.control("chrono", "on")
        self.control("audio-clock", "on")
        self.assertTrue(self.tap(45, 220)["chrono"]["playing"])
        chrono = self.action("start")
        raw = self.pcm(4096)
        self.assertTrue(any(raw))
        self.control("panic")
        final = self.status()
        self.assertFalse(final["active"])
        self.verify_download(final, raw, 24000)
        self.assertEqual(chrono["id"], final["id"])

    def test_watchdog_seals_without_replaying_or_overwriting(self):
        self.connect("grimoire-native")
        self.note(45)
        take = self.action("start")
        pcm = self.pcm(2048)
        self.assertTrue(any(pcm))
        deadline = time.monotonic() + 3
        while self.status()["active"] and time.monotonic() < deadline:
            time.sleep(.08)
        final = self.status()
        self.assertFalse(final["active"])
        self.assertEqual(final["id"], take["id"])
        self.assertEqual(final["frames"], 2048)
        self.control("audio-clock", "on")
        self.assertEqual(self.pcm(2048), bytes(4096))
        self.verify_download(final, pcm, 24000)


if __name__ == "__main__":
    unittest.main(verbosity=2)
