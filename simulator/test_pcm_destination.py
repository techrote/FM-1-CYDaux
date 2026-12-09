"""Native PCM destination failures must not consume musical time."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from run import find_binary


class PcmDestinationTests(unittest.TestCase):
    def test_open_failure_preserves_performance(self):
        binary = find_binary(os.environ.get("FM1_CYD_SIMULATOR"))
        starts = {
            name: ["profile " + name, "transport native", "connect", "audio-clock on", "note 60 100"]
            for name in ("grimoire-native", "xenoresonator-native", "zaaggenz-native")
        }
        starts.update({name: [name + " on", "audio-clock on", "tap 50 220"] for name in ("chrono", "eco")})
        with tempfile.TemporaryDirectory(prefix="cyd PCM destination ") as folder:
            root = Path(folder)
            pcm = root / "take.pcm"

            def take(start, invalid=None):
                commands = start + ["state"]
                if invalid is not None:
                    commands.append(f"audio 4096 {invalid}")
                commands += ["state", f"audio 4096 {pcm}", "quit"]
                p = subprocess.run([str(binary), "--stdio"], input="\n".join(commands) + "\n",
                                   text=True, capture_output=True, timeout=15)
                rows = [json.loads(line) for line in p.stdout.splitlines()]
                self.assertEqual(len(rows), len(commands), p.stderr)
                self.assertEqual(p.returncode, int(invalid is not None), p.stderr)
                self.assertEqual([r["error"] for r in rows if not r["ok"]],
                                 ["cannot open PCM path"] if invalid is not None else [])
                self.assertEqual(rows[len(start)]["audio"]["mode"], "native-engine")
                self.assertEqual(rows[len(start)], rows[-3])
                samples = pcm.read_bytes()
                self.assertEqual(len(samples), 8192)
                self.assertTrue(any(samples), "nonvacuous sounding reference required")
                return rows[-2], samples

            for name, start in starts.items():
                reference = take(start)
                for path in (root / "missing" / "take.pcm", root):
                    with self.subTest(profile=name, destination=str(path)):
                        self.assertEqual(take(start, path), reference)


if __name__ == "__main__":
    unittest.main()
