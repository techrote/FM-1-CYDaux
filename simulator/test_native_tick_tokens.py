"""Reject malformed explicit ticks before advancing musical time."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from run import find_binary


class NativeTickTokenTests(unittest.TestCase):
    def test_invalid_tick_preserves_sequence_and_pcm(self):
        binary = find_binary(os.environ.get("FM1_CYD_SIMULATOR"))
        profiles = ("grimoire-native", "xenoresonator-native", "zaaggenz-native")
        malformed = ("500junk", "500.5", "500 extra", "+500", "-1", "60001", "", "9999999999999999999999")
        with tempfile.TemporaryDirectory(prefix="cyd tick ") as folder:
            path = Path(folder) / "take.pcm"

            def take(profile, token=None):
                commands = ["profile " + profile, "transport native", "connect", "sequence", "tick 1", "state"]
                if token is not None:
                    commands.append("tick " + token)
                commands += ["state", "tick 000249", "tick 0", f"audio 4096 {path}", "quit"]
                result = subprocess.run([str(binary), "--stdio"], input="\n".join(commands) + "\n",
                                        capture_output=True, text=True, timeout=10)
                states = [json.loads(line) for line in result.stdout.splitlines()]
                self.assertEqual(len(states), len(commands), result.stderr)
                self.assertTrue(states[2]["companionReady"])
                self.assertTrue(states[3]["sequence"]["running"])
                self.assertTrue(all(s["ok"] for i, s in enumerate(states) if token is None or i != 6), states)
                if token is not None:
                    self.assertFalse(states[6]["ok"], (token, states[6].get("milliseconds")))
                    self.assertEqual(result.returncode, 1)
                    self.assertEqual(states[5], states[7])
                else:
                    self.assertEqual(result.returncode, 0)
                self.assertEqual(states[-4]["milliseconds"], 250)
                self.assertEqual(states[-3]["milliseconds"], 250)
                pcm = path.read_bytes()
                self.assertEqual(len(pcm), 8192)
                self.assertTrue(any(pcm), "sounding reference required")
                return states[-2], pcm

            for profile in profiles:
                reference = take(profile)
                for token in malformed:
                    with self.subTest(profile=profile, token=token):
                        self.assertEqual(take(profile, token), reference)


if __name__ == "__main__":
    unittest.main()
