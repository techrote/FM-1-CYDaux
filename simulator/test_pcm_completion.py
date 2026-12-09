"""A successful native audio reply requires a successful destination close."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from run import find_binary


class PcmCompletionTests(unittest.TestCase):
    @unittest.skipUnless(Path("/dev/full").is_char_device(), "requires a failing Linux output device")
    def test_buffered_output_failure_is_reported_without_replay(self):
        binary = find_binary(os.environ.get("FM1_CYD_SIMULATOR"))
        starts = {
            name: ["profile " + name, "transport native", "connect", "audio-clock on", "note 48 100"]
            for name in ("grimoire-native", "xenoresonator-native", "zaaggenz-native")
        }
        starts.update({name: [name + " on", "audio-clock on", "tap 50 220"] for name in ("chrono", "eco")})
        with tempfile.TemporaryDirectory(prefix="cyd PCM completion ") as folder:
            root = Path(folder)
            prefix, block, continuation = (root / name for name in ("prefix.pcm", "block.pcm", "next.pcm"))

            def take(start, count, fail):
                commands = start + [f"audio 389 {prefix}",
                                    f"audio {count} {'/dev/full' if fail else block}",
                                    "state", f"audio 4096 {continuation}", "quit"]
                p = subprocess.run([str(binary), "--stdio"], input="\n".join(commands) + "\n",
                                   text=True, capture_output=True, timeout=15)
                rows = [json.loads(line) for line in p.stdout.splitlines()]
                self.assertEqual(len(rows), len(commands), p.stderr)
                self.assertTrue(all(r["ok"] for r in rows[:-4] + rows[-3:]), p.stdout)
                self.assertEqual(rows[-4]["ok"], not fail)
                if fail:
                    self.assertEqual(rows[-4]["error"], "cannot write PCM")
                else:
                    self.assertEqual(block.stat().st_size, count * 2)
                self.assertEqual(p.returncode, int(fail), p.stderr)
                samples = continuation.read_bytes()
                self.assertEqual(len(samples), 8192)
                # Short resonator impulses can decay before the continuation.
                prefix_samples = prefix.read_bytes()
                self.assertTrue(any(prefix_samples) or any(samples), "nonvacuous performance required")
                return rows[-3], rows[-2], prefix_samples, samples

            for name, start in starts.items():
                for count in (1, 128, 4095, 4096):
                    with self.subTest(profile=name, frames=count):
                        reference = take(start, count, False)
                        # A late failure consumes the block; report it, never silently replay it.
                        self.assertEqual(take(start, count, True), reference)


if __name__ == "__main__":
    unittest.main()
