"""Malformed direct touch commands must not start or alter live performances."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


class NativeTouchTokenTests(unittest.TestCase):
    def test_touch_grammar(self):
        binary = os.environ.get("FM1_CYD_SIMULATOR")
        if not binary:
            from run import find_binary
            binary = str(find_binary(None))
        with tempfile.TemporaryDirectory(prefix="cyd touch ") as folder:
            path = Path(folder) / "take.pcm"

            def take(mode, before, after, invalid=None):
                commands = [mode + " on", "audio-clock on"] + before + ["state"]
                checkpoint = len(commands) - 1
                if invalid is not None:
                    commands.append(invalid)
                commands += ["state"] + after + [f"audio 4096 {path}", "quit"]
                result = subprocess.run([binary, "--stdio"], input="\n".join(commands) + "\n",
                                        capture_output=True, text=True, timeout=10)
                states = [json.loads(line) for line in result.stdout.splitlines()]
                self.assertEqual(len(states), len(commands), result.stderr)
                self.assertTrue(all(s["ok"] for i, s in enumerate(states)
                                    if invalid is None or i != checkpoint + 1), states)
                if invalid is not None:
                    self.assertFalse(states[checkpoint + 1]["ok"], invalid)
                    self.assertEqual(result.returncode, 1)
                    self.assertEqual(states[checkpoint], states[checkpoint + 2])
                else:
                    self.assertEqual(result.returncode, 0)
                pcm = path.read_bytes()
                self.assertEqual(len(pcm), 8192)
                self.assertTrue(any(pcm), "sounding reference required")
                return states[-2], pcm

            for mode in ("eco", "chrono"):
                start = ["tap +050 0220"]
                reference = take(mode, [], start)
                for invalid in ("tap 50 220junk", "tap 50 220 extra", "tap 50+220",
                                "tap 50 220.5", "tap 50 4097", "tap 50 -4097"):
                    with self.subTest(mode=mode, invalid=invalid):
                        self.assertEqual(take(mode, [], start, invalid), reference)
                if mode == "eco":
                    before = start + ["tap 180 8", "down 40 130"]
                    after = ["move -4096 4096", "up +4096 -4096"]
                else:
                    before = start + ["tap 180 10", "down 40 50"]
                    after = ["move -4096 4096", "up +4096 -4096"]
                reference = take(mode, before, after)
                for invalid in ("move 300 125junk", "up 300 125 extra", "down 50+220"):
                    with self.subTest(mode=mode, invalid=invalid):
                        self.assertEqual(take(mode, before, after, invalid), reference)


if __name__ == "__main__":
    unittest.main()
