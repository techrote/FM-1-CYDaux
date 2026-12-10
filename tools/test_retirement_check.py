import tempfile
import unittest
from pathlib import Path
import wave
import struct
from ecophon_tcp_retirement_check import verify, COMMANDS

READY='STATUS ready=true (historical receipt)'
DOWN='STATUS disconnected; no live telemetry'
TX='TX ms=1400 bytes=[f0, 7d, 43, 59, 01, 00, 05, 51, 00, 00, 00, 02, 00, 0c, 02, 00, 00, 00, 00, 01, 00, 00, 00, 00, 7f, 01, f7]'
RX='RX ms=1401 bytes=[f0, 7d, 43, 59, 01, 00, 09, 51, 00, 00, 00, 02, 00, 01, 03, f7]'
BLOCKS=[['LOCAL PLAY',DOWN],['LINK ready generation=1',READY],['RECEIPT rain generation=1 ticket=1 APPLIED acknowledged',READY],['CAPTURE take-001.wav values=8704 nonzero=8704',READY],['WITNESS actual virtual cable reset ms=10',TX,RX,'LINK disconnected','REFUSED intervention outcome unknown: correlated session retirement; no replay; connect explicitly',DOWN],['REFUSED disconnected; connect first',DOWN],['LINK ready generation=2',READY],['RECEIPT dry generation=2 ticket=1 APPLIED acknowledged',READY],['CAPTURE take-002.wav values=8704 nonzero=8704',READY],['LOCAL HOME',DOWN],['CAPTURE take-003.wav values=8704 nonzero=0',DOWN]]
# Canonical first-frame Discover/Identity pair from the scoped CY1 codec.
def discovery(session):
    prefix=f'f0, 7d, 43, 59, 01, 00'
    correlation=f'{session:02x}, 00, 00, 00, 00, 00'
    return [f'TX ms=100 bytes=[{prefix}, 01, {correlation}, 01, 08, f7]',
            f'RX ms=101 bytes=[{prefix}, 02, {correlation}, 06, 08, 01, 00, 00, 08, 02, f7]']

FIRST, FRESH = discovery(81), discovery(82)
BLOCKS[1][:0] = FIRST
BLOCKS[6][:0] = FRESH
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
    def test_discovery_wire_evidence(self):
        for generation, frames in ((1,FIRST),(2,FRESH)):
            tx, rx = frames
            ready=f'LINK ready generation={generation}'
            pair=tx+'\n'+rx
            for label, replacement in (
                ('missing pair', ''), ('missing TX', rx), ('missing RX', tx),
                ('duplicate RX', pair+'\n'+rx), ('reversed order', rx+'\n'+tx),
                ('wrong discovery opcode', pair.replace('00, 01, '+f'{80+generation:02x}', '00, 03, '+f'{80+generation:02x}',1)),
                ('wrong identity opcode', tx+'\n'+rx.replace('00, 02, '+f'{80+generation:02x}', '00, 09, '+f'{80+generation:02x}',1)),
                ('wrong sequence', pair.replace('00, 00, 00, 00, 00, 01, 08','00, 00, 00, 01, 00, 01, 08',1)),
                ('wrong instrument', pair.replace('01, 08, f7','01, 07, f7',1)),
                ('wrong source', pair.replace('08, 02, f7','08, 03, f7',1)),
                ('malformed wire', tx+'\n'+rx.replace('f7]','zz]')),
                ('wrong version', pair.replace('43, 59, 01, 00','43, 59, 01, 01',1)),
                ('ready before wire', ready+'\n'+pair),
                ('wrong session', '\n'.join(discovery(82 if generation==1 else 81))),
            ):
                with self.subTest(generation=generation,case=label):
                    changed=BASE.replace(pair+'\n'+ready, replacement+'\n'+ready if label!='ready before wire' else replacement,1)
                    self.assertNotEqual(changed,BASE)
                    with self.assertRaises(AssertionError): verify(changed,self.out)
    def test_retired_request_identity_and_order(self):
        pair=TX+'\n'+RX
        reset='WITNESS actual virtual cable reset ms=10'
        cases={
            'other session': BASE.replace(pair, pair.replace('51, 00, 00, 00,','52, 00, 00, 00,')),
            'zero sequence': BASE.replace(pair, pair.replace('51, 00, 00, 00, 02, 00','51, 00, 00, 00, 00, 00')),
            'wrong ticket': BASE.replace(TX, TX.replace('0c, 02,','0c, 01,')),
            'wrong intent': BASE.replace(TX, TX.replace('00, 01, 00, 00, 00, 00, 7f, 01','00, 00, 00, 00, 00, 00, 7f, 01')),
            'wrong pressure': BASE.replace(TX, TX.replace('7f, 01, f7','7e, 01, f7')),
            'wrong sharing': BASE.replace(TX, TX.replace('00, 00, 7f, 01, f7','01, 00, 7f, 01, f7')),
            'reversed': BASE.replace(pair, RX+'\n'+TX),
            'reset after reply': BASE.replace(reset+'\n'+pair, pair+'\n'+reset),
            'duplicated reset': BASE.replace(reset, reset+'\n'+reset),
            'invalid duration': BASE.replace(reset, reset.replace('10','1000')),
            'non-numeric duration': BASE.replace(reset, reset.replace('10','oops')),
            'malformed extra wire': BASE.replace(pair, pair+'\nTX malformed'),
            'early disconnect': BASE.replace(pair+'\nLINK disconnected','LINK disconnected\n'+pair),
            'disconnected malformed wire': BASE.replace('REFUSED disconnected; connect first','TX malformed\nREFUSED disconnected; connect first'),
            'disconnected receipt': BASE.replace('REFUSED disconnected; connect first','RECEIPT dry generation=1 ticket=2 APPLIED acknowledged\nREFUSED disconnected; connect first'),
            'trailing malformed wire': BASE+'RX malformed\n',
        }
        for label, changed in cases.items():
            with self.subTest(case=label):
                self.assertNotEqual(changed,BASE)
                with self.assertRaises(AssertionError): verify(changed,self.out)
        # Sequence may vary with earlier BUSY/poll traffic; do not overfit 2.
        verify(BASE.replace(pair, pair.replace('51, 00, 00, 00, 02, 00','51, 00, 00, 00, 09, 00')), self.out)
    def test_receipt_ownership(self):
        # Every receipt belongs to the explicit intervention that produced it.
        receipts = (BLOCKS[2][0], BLOCKS[7][0],
                    'RECEIPT dry generation=1 ticket=2 APPLIED acknowledged')
        for index in range(len(BLOCKS)):
            for receipt in receipts:
                with self.subTest(command=COMMANDS[index], index=index, receipt=receipt):
                    changed = [block[:] for block in BLOCKS]
                    changed[index].insert(-1, receipt)
                    log = '\n'.join(x for block in changed for x in block)+'\nEND virtual console; BUSY count=0\n'
                    with self.assertRaises(AssertionError): verify(log,self.out)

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
