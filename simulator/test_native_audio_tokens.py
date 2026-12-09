"""Malformed direct native audio commands must not consume musical state or create files."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


class NativeAudioTokens(unittest.TestCase):
    def test_audio_tokens(self):
        binary = str(Path(os.environ["FM1_CYD_SIMULATOR"]).resolve())
        setups = {
            name: ["profile " + name + "-native", "transport native", "connect",
                   "sequence", "tick 1", "tick 249", "audio-clock on"]
            for name in ("grimoire", "xenoresonator", "zaaggenz")
        }
        setups.update({name: [mode + " on", "audio-clock on", "tap 50 220"]
                       for name, mode in (("chronomorph", "chrono"), ("ecophon", "eco"))})
        invalid = ("audio 64junk unwanted.pcm", "audio 64.5 unwanted.pcm",
                   "audio 64+8 unwanted.pcm", "audio +64 unwanted.pcm",
                   "audio -64 unwanted.pcm", "audio 0 unwanted.pcm",
                   "audio 4097 unwanted.pcm", "audio 64",
                   "audio-clock off extra", "audio-clock on extra")

        def run(setup, bad=None):
            with tempfile.TemporaryDirectory(prefix="cyd audio tokens ") as tmp:
                commands = setup + ["audio 1024 warm.pcm", "state"]
                if bad is not None:
                    commands += [bad, "state"]
                commands += ["audio 0004096 final take.pcm", "state", "quit"]
                result = subprocess.run([binary, "--stdio"], cwd=tmp,
                                        input="\n".join(commands) + "\n", text=True,
                                        capture_output=True, timeout=20)
                rows = [json.loads(line) for line in result.stdout.splitlines()]
                self.assertEqual(len(rows), len(commands), result.stderr)
                self.assertTrue(all(row["ok"] for row in rows[:len(setup)+2]))
                files = {p.name for p in Path(tmp).iterdir()}
                pcm = (Path(tmp) / "final take.pcm").read_bytes()
                self.assertEqual(len(pcm), 8192)
                return result.returncode, rows, files, pcm

        for instrument, setup in setups.items():
            status, ref, files, pcm = run(setup)
            self.assertEqual(status, 0)
            self.assertEqual(files, {"warm.pcm", "final take.pcm"})
            self.assertTrue(any(pcm), instrument)
            for bad in invalid:
                with self.subTest(instrument=instrument, command=bad):
                    status, rows, actual_files, actual_pcm = run(setup, bad)
                    offset = len(setup) + 2
                    self.assertEqual(status, 1)
                    self.assertFalse(rows[offset]["ok"])
                    self.assertEqual(rows[offset+1], ref[offset-1])
                    self.assertEqual(rows[-2], ref[-2])
                    self.assertEqual(actual_files, files)
                    self.assertEqual(actual_pcm, pcm)


if __name__ == "__main__":
    unittest.main()
