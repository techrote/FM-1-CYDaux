"""Native recording Start context witness; actual compiled core and loopback HTTP."""
import io
import json
import threading
import unittest
import wave
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from run import Engine, ThreadingHTTPServer, find_binary, handler_factory


class TakeStartContextTest(unittest.TestCase):
    def setUp(self):
        self.engine = Engine(find_binary())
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
            return response.read()

    def action(self, action, **fields):
        return json.loads(self.call("/api/take", {"action": action, **fields}))["take"]

    def state(self):
        return json.loads(self.call("/api/state"))

    def control(self, name, value=""):
        return json.loads(self.call("/api/control", {"name": name, "value": value}))

    def arm(self, profile):
        self.control("profile", profile)
        self.control("transport", "native")
        self.control("connect")
        self.control("audio-clock", "on")
        return self.state()

    def refuse(self, token):
        with self.assertRaises(HTTPError) as e:
            self.action("start", startToken=token)
        self.assertEqual(e.exception.code, 400)
        e.exception.close()
        self.assertFalse(self.state()["take"]["occupied"])

    def test_generation_and_vacancy_context(self):
        a = self.arm("zaaggenz-native")
        b = self.arm("xenoresonator-native")
        self.assertNotEqual(a["audio"]["generation"], b["audio"]["generation"])
        self.assertEqual((a["audio"]["sampleRate"], b["audio"]["sampleRate"]), (44100, 24000))
        token_a = a["take"]["startToken"]
        token_b = b["take"]["startToken"]
        self.assertIsInstance(token_a, str)
        self.assertNotEqual(token_a, token_b)
        self.assertEqual(token_b, self.state()["take"]["startToken"], "poll must not rotate context")
        self.refuse(token_a)
        self.refuse(None)
        self.refuse("not-the-current-context")
        take = self.action("start", startToken=token_b)
        self.assertEqual(take["name"], b["audio"]["name"])
        self.assertIsNone(take["startToken"])
        self.call("/api/note", {"note": 48, "velocity": 100})
        pcm = self.call("/api/audio", {"frames": 2048})[24:]
        self.assertTrue(any(pcm))
        self.action("stop", id=take["id"])
        wav = self.call("/api/take.wav?id=" + take["id"])
        with wave.open(io.BytesIO(wav), "rb") as reader:
            self.assertEqual(reader.getframerate(), 24000)
            self.assertEqual(reader.readframes(2048), pcm)
        self.action("discard", id=take["id"])
        c = self.state()
        self.assertEqual(c["audio"]["generation"], b["audio"]["generation"])
        token_c = c["take"]["startToken"]
        self.assertNotEqual(token_c, token_b)
        self.refuse(token_b)
        replacement = self.action("start", startToken=token_c)
        self.assertNotEqual(replacement["id"], take["id"])
        self.action("stop", id=replacement["id"])
        self.action("discard", id=replacement["id"])
        # The original explicit current-engine automation API remains supported.
        legacy = self.action("start")
        self.assertEqual(legacy["name"], b["audio"]["name"])
        self.action("stop", id=legacy["id"])
        self.action("discard", id=legacy["id"])
        d = self.state()["take"]["startToken"]
        self.control("audio-clock", "off")
        self.refuse(d)
        self.assertIsNone(self.state()["take"]["startToken"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
