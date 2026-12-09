"""Redundant direct native starts must not stall the sounding sequencer."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from run import find_binary


class NativeClockRetryTests(unittest.TestCase):
    def test_repeated_start_preserves_sample_clock_and_sequence(self):
        binary = find_binary(os.environ.get("FM1_CYD_SIMULATOR"))
        profiles = ("grimoire-native", "xenoresonator-native", "zaaggenz-native")
        partitions = ([23] * 600, [17, 23, 31, 64] * 120)
        with tempfile.TemporaryDirectory(prefix="cyd native clock ") as folder:
            path = Path(folder) / "take.pcm"

            def take(profile, blocks, duplicate):
                process = subprocess.Popen([str(binary), "--stdio"], stdin=subprocess.PIPE,
                                           stdout=subprocess.PIPE, text=True)
                try:
                    def request(command):
                        process.stdin.write(command + "\n")
                        process.stdin.flush()
                        result = json.loads(process.stdout.readline())
                        self.assertTrue(result["ok"], result)
                        return result

                    request("profile " + profile)
                    request("transport native")
                    self.assertTrue(request("connect")["companionReady"])
                    start = request("audio-clock on")
                    self.assertEqual(start["audio"]["mode"], "native-engine")
                    self.assertTrue(request("sequence")["sequence"]["running"])
                    pcm = bytearray()
                    for count in blocks:
                        if duplicate:
                            request("audio-clock on")
                        end = request(f"audio {count} {path}")
                        block = path.read_bytes()
                        self.assertEqual(len(block), count * 2)
                        pcm.extend(block)
                    expected_ms = sum(blocks) * 1000 // start["audio"]["sampleRate"]
                    self.assertEqual(end["milliseconds"] - start["milliseconds"], expected_ms)
                    self.assertGreater(end["sequence"]["playhead"], 0)
                    self.assertTrue(any(pcm), "nonvacuous sounding sequence required")
                    stopped = request("audio-clock off")
                    self.assertFalse(stopped["audio"]["clockRunning"])
                    self.assertFalse(stopped["sequence"]["running"])
                    request(f"audio 4096 {path}")
                    self.assertEqual(path.read_bytes(), bytes(8192))
                    restart = request("audio-clock on")
                    self.assertFalse(restart["sequence"]["running"])
                    request(f"audio 4096 {path}")
                    self.assertEqual(path.read_bytes(), bytes(8192))
                    request("quit")
                    self.assertEqual(process.wait(timeout=5), 0)
                    return end, bytes(pcm)
                finally:
                    if process.poll() is None:
                        process.kill()
                        process.wait(timeout=5)
                    process.stdin.close()
                    process.stdout.close()

            for profile in profiles:
                for blocks in partitions:
                    with self.subTest(profile=profile, frames=sum(blocks)):
                        self.assertEqual(take(profile, blocks, True), take(profile, blocks, False))


if __name__ == "__main__":
    unittest.main()
