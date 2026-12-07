import tempfile
import unittest
from pathlib import Path
import wave
import struct
from ecophon_tcp_retirement_check import verify, COMMANDS

READY='STATUS ready=true (historical receipt)'
DOWN='STATUS disconnected; no live telemetry'
TX='TX ms=1400 bytes=[f0, 7d, 43, 59, 01, 00, 05, 51, 00, 00, 00, 02, 00, 0c, 02, 00, 00, 00, 00, 01, 00, 00, 00, 01, 00, 00, f7]'
RX='RX ms=1401 bytes=[f0, 7d, 43, 59, 01, 00, 09, 51, 00, 00, 00, 02, 00, 01, 03, f7]'
BLOCKS=[['LOCAL PLAY',DOWN],['LINK ready generation=1',READY],['RECEIPT rain generation=1 ticket=1 APPLIED acknowledged',READY],['CAPTURE take-001.wav values=8704 nonzero=8704',READY],['WITNESS actual virtual cable reset ms=10',TX,RX,'LINK disconnected','REFUSED intervention outcome unknown: correlated session retirement; no replay; connect explicitly',DOWN],['REFUSED disconnected; connect first',DOWN],['LINK ready generation=2',READY],['RECEIPT dry generation=2 ticket=1 APPLIED acknowledged',READY],['CAPTURE take-002.wav values=8704 nonzero=8704',READY],['LOCAL HOME',DOWN],['CAPTURE take-003.wav values=8704 nonzero=0',DOWN]]
BASE='\n'.join(x for b in BLOCKS for x in b)+'\nEND virtual console; BUSY count=0\n'

class TestVerifier(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='retirement test ')
        self.addCleanup(self.tmp.cleanup)
        self.out=Path(self.tmp.name)
        for i in range(1,4):
            with wave.open(str(self.out/f'take-{i:03}.wav'),'wb') as w:
                w.setparams((2,2,44100,0,'NONE','not compressed'))
                w.writeframes(struct.pack('<8704h',*([5]*8704 if i<3 else [0]*8704)))
    def test_positive(self):
        self.assertEqual(COMMANDS[6:8], ('connect', 'dry'))
        verify(BASE,self.out)
    def test_unchanged_is_not_fresh_apply(self):
        with self.assertRaises(AssertionError): verify(BASE.replace('dry generation=2 ticket=1 APPLIED','dry generation=2 ticket=1 UNCHANGED'),self.out)
    def test_no_automatic_replay_on_reconnect(self):
        with self.assertRaises(AssertionError): verify(BASE.replace('LINK ready generation=2','LINK ready generation=2\n'+TX),self.out)
    def test_bad_correlated_reply(self):
        with self.assertRaises(AssertionError): verify(BASE.replace(RX,RX.replace('51,','52,')),self.out)
    def test_disconnected_wire(self):
        with self.assertRaises(AssertionError): verify(BASE.replace('REFUSED disconnected; connect first',TX+'\nREFUSED disconnected; connect first'),self.out)
    def test_fabricated_receipt(self):
        with self.assertRaises(AssertionError): verify(BASE.replace('LINK disconnected','RECEIPT dry generation=1 ticket=2 APPLIED acknowledged\nLINK disconnected'),self.out)
    def test_stale_generation(self):
        with self.assertRaises(AssertionError): verify(BASE.replace('dry generation=2','rain generation=1'),self.out)
    def test_pcm_mismatch(self):
        with self.assertRaises(AssertionError): verify(BASE.replace('take-003.wav values=8704 nonzero=0','take-003.wav values=8704 nonzero=1'),self.out)
    def test_trailing_replay(self):
        with self.assertRaises(AssertionError): verify(BASE+TX+'\n',self.out)
    def test_no_actual_reset_marker(self):
        with self.assertRaises(AssertionError): verify(BASE.replace('WITNESS actual virtual cable reset','MOCK reset'),self.out)

if __name__=='__main__': unittest.main()
