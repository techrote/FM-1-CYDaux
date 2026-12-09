"""Failed native PCM delivery must not keep Ecophon performance alive."""
import os
from pathlib import Path
import struct
import time
import unittest

from run import Engine, find_binary


class AudioLeaseFailureTests(unittest.TestCase):
    def test_failed_requests_do_not_renew_audio_lease(self):
        engine = Engine(find_binary(os.environ.get("FM1_CYD_SIMULATOR"), build=False))
        try:
            for command in ("eco on", "audio-clock on", "tap 30 220", "tap 200 8"):
                state = engine.command(command)
            self.assertTrue(state["eco"]["arcActive"])
            # Successful blocks keep the score alive beyond the lease timeout.
            deadline = time.monotonic() + 1.25
            while time.monotonic() < deadline:
                block = engine.audio(4096)
                self.assertEqual(len(block), 24 + 8192)
                self.assertTrue(engine.state["eco"]["running"])
                time.sleep(0.08)
            self.assertTrue(any(block[24:]))
            self.assertTrue(engine.state["audio"]["clockRunning"])
            previous_serial = engine.audio_serial
            path = engine.audio_path
            engine.audio_path = path.parent / "absent-parent" / "audio.pcm"
            # Repeat failed requests faster than the watchdog timeout.
            deadline = time.monotonic() + 1.6
            failures = 0
            while time.monotonic() < deadline:
                with self.assertRaises((ValueError, OSError, RuntimeError)):
                    engine.audio(128)
                failures += 1
                time.sleep(0.08)
            self.assertGreaterEqual(failures, 5)
            self.assertEqual(engine.audio_serial, previous_serial)
            state = engine.command("state")
            self.assertFalse(state["audio"]["clockRunning"])
            self.assertFalse(state["eco"]["running"])
            self.assertFalse(state["eco"]["arcActive"])
            ticks = state["eco"]["ticks"]
            engine.audio_path = path
            block = engine.audio(4096)
            self.assertEqual(struct.unpack_from("<I", block, 16)[0], (previous_serial + 1) & 0xffffffff)
            self.assertEqual(block[24:], bytes(8192))
            self.assertEqual(engine.state["eco"]["ticks"], ticks)
            engine.command("audio-clock on")
            engine.command("tap 30 220")
            self.assertTrue(any(engine.audio(4096)[24:]))
            self.assertFalse(engine.state["eco"]["arcActive"])
        finally:
            engine.close()


if __name__ == "__main__":
    unittest.main()
