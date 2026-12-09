"""Reject malformed selection/sequence commands before mutating a live performance."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


class NativeControlTokens(unittest.TestCase):
    def test_control_tokens(self):
        binary = str(Path(os.environ['FM1_CYD_SIMULATOR']).resolve())
        invalid = ('profile melodee extra', 'page mix extra', 'transport demo extra',
                   'bank extra', 'sequence extra', 'echo off extra')
        for name in ('grimoire', 'xenoresonator', 'zaaggenz'):
            setup = ['profile ' + name + '-native', 'transport native', 'connect',
                     'sequence', 'tick 1', 'tick 249', 'audio-clock on',
                     'audio 1024 warm.pcm', 'state']

            def run(command=None):
                commands = setup + ([command, 'state'] if command else [])
                commands += ['audio 4096 final.pcm', 'state', 'quit']
                with tempfile.TemporaryDirectory(prefix='cyd controls ') as tmp:
                    result = subprocess.run([binary, '--stdio'], cwd=tmp,
                                            input='\n'.join(commands) + '\n', text=True,
                                            capture_output=True, timeout=20)
                    rows = [json.loads(line) for line in result.stdout.splitlines()]
                    self.assertEqual(len(rows), len(commands), result.stderr)
                    self.assertTrue(all(row['ok'] for row in rows[:len(setup)]))
                    pcm = (Path(tmp) / 'final.pcm').read_bytes()
                    self.assertEqual(len(pcm), 8192)
                    return result.returncode, rows, pcm

            status, ref, pcm = run()
            self.assertEqual(status, 0)
            self.assertTrue(any(pcm), name)
            for command in invalid:
                with self.subTest(instrument=name, command=command):
                    status, rows, actual = run(command)
                    offset = len(setup)
                    self.assertEqual(status, 1)
                    self.assertFalse(rows[offset]['ok'])
                    self.assertEqual(rows[offset+1], ref[offset-1])
                    self.assertEqual(rows[-2], ref[-2])
                    self.assertEqual(actual, pcm)
            for command in ('profile ' + name + '-native', 'page mix', 'transport native',
                            'bank', 'sequence', 'echo off'):
                with self.subTest(instrument=name, valid=command):
                    status, rows, _ = run(command)
                    self.assertEqual(status, 0)
                    self.assertTrue(rows[len(setup)]['ok'])


if __name__ == '__main__':
    unittest.main()
