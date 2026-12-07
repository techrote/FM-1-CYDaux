"""Opt-in candidate bridge admission; recorder only, no target claim."""
import unittest
from bridge.midi_io import MockMidi
from bridge.server import Session

def cy(op,seq,p=(),session=42):
    return (240,125,67,89,1,0,op,session,0,0,0,seq,0,len(p),*p,247)

class PopulationCandidateTest(unittest.TestCase):
    def test_legacy_and_wrong_candidate_refuse(self):
        for candidate in (0,6):
            ep=MockMidi(echo=False)
            s=Session(ep,"token","midi","sloop",authenticated=True,population_candidate=candidate)
            self.assertEqual(s.handle({"type":"midi","data":list(cy(1,0,(7,)))})[0]["type"],"error")
            self.assertFalse(ep.sent)
    def test_herald_event_tracks_release_and_read_sequence(self):
        ep=MockMidi(echo=False)
        s=Session(ep,"token","midi","sloop",authenticated=True,population_candidate=7)
        for m in (cy(1,0,(7,)),cy(12,1,(0,)*16),cy(16,2,(0,))):
            self.assertEqual(s.handle({"type":"midi","data":list(m)}),[])
        for m in (cy(12,3,(0,)*15),cy(5,3,(0,1)),cy(16,3,(2,)),cy(16,3,(0,),session=43)):
            self.assertEqual(s.handle({"type":"midi","data":list(m)})[0]["type"],"error")
        s.release()
        self.assertEqual(ep.sent[-1],cy(8,3))
        self.assertEqual(len(ep.sent),4)
    def test_chimera_rejects_herald_operation(self):
        ep=MockMidi(echo=False)
        s=Session(ep,"token","midi","sloop",authenticated=True,population_candidate=6)
        self.assertEqual(s.handle({"type":"midi","data":list(cy(1,0,(6,)))}),[])
        self.assertEqual(s.handle({"type":"midi","data":list(cy(12,1,(0,)*16))})[0]["type"],"error")
        self.assertEqual(len(ep.sent),1)
if __name__=="__main__":
    unittest.main()
