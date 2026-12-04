"""Ecophon explicit evaluator bridge, actual localhost sockets / recorder only."""
import unittest

from bridge.midi_io import EndpointUnavailable, MockMidi
from bridge.protocol import encode_frame
from bridge.server import BridgeServer, ECOPHON_CANDIDATE, Session
from test_server import Clock, Peer, cy


class EcophonBridgeTests(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.endpoint = MockMidi(echo=False)
        self.server = BridgeServer(self.endpoint, "eco-test", mode="midi",
                                   port=0, clock=self.clock,
                                   population_candidate=ECOPHON_CANDIDATE)
        self.peer = Peer(self.server)

    def tearDown(self):
        self.peer.close()
        self.server.close()

    def hello(self):
        self.peer.send({"type": "hello", "protocol": 1, "token": "eco-test"})
        self.assertEqual(self.peer.next()["type"], "hello")

    def midi(self, message):
        self.peer.send({"type": "midi", "data": list(message)})

    def barrier(self):
        self.peer.send({"type": "ping", "id": 11})
        self.assertEqual(self.peer.next(), {"type": "pong", "id": 11})

    def test_scoped_requests_and_real_readback_only(self):
        self.hello()
        ticket = (127, 127, 127, 127, 15)
        discover = cy(1, 42, 0, (8,))
        submit = cy(5, 42, 1, ticket + (1, 127, 1, 92, 1, 0, 0))
        poll = cy(14, 42, 2, ticket)
        ack = cy(16, 42, 3, ticket)
        self.midi(submit)
        self.assertEqual(self.peer.next()["type"], "error")
        self.midi(discover)
        for bad in (cy(1, 42, 0, (6,)), cy(8, 42, 1),
                    cy(5, 42, 1, (0,) * 12),
                    cy(5, 42, 1, ticket + (2, 127, 1, 92, 1, 0, 0)),
                    cy(5, 42, 1, ticket + (1, 127, 2, 92, 1, 0, 0)),
                    cy(14, 42, 2, (1, 0, 0, 0, 16)),
                    cy(16, 43, 3, ticket), (0x90, 60, 100)):
            self.midi(bad)
            self.assertEqual(self.peer.next()["type"], "error")
        for message in (submit, poll, ack):
            self.midi(message)
        self.barrier()
        self.assertEqual(list(self.endpoint.sent), [discover, submit, poll, ack])
        # No bridge-generated receipt. Wrong-source and old-session responses
        # are discarded; the actual endpoint bytes are delivered unchanged.
        for bad in (cy(2, 42, 0, (8, 1, 0, 0, 8, 1)),
                    cy(15, 41, 2, ticket + (3,)), cy(7, 42, 3, (60, 100)),
                    cy(17, 42, 3, ticket + (0,))):
            self.endpoint.inject(bad)
        for reply in (cy(2, 42, 0, (8, 1, 0, 0, 8, 2)),
                      cy(13, 42, 1, ticket + (2,)),
                      cy(15, 42, 2, ticket + (3,)),
                      cy(17, 42, 3, ticket + (1,))):
            self.endpoint.inject(reply)
            self.assertEqual(self.peer.next(), {"type": "midi", "data": list(reply)})
        self.barrier()

    def test_close_guard_stale_session_and_no_panic_or_replay(self):
        self.hello()
        discover = cy(1, 42, 0, (8,))
        submit = cy(5, 42, 1, (1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 127, 1))
        self.midi(discover)
        self.midi(submit)
        self.barrier()
        self.peer.close()
        for _ in range(5):
            self.server.step(0.001)
        self.assertIsNone(self.server.client)
        self.assertEqual(list(self.endpoint.sent), [discover, submit])
        self.endpoint.inject(cy(13, 42, 1, (1, 0, 0, 0, 0, 3)))
        self.clock.value += 1.59
        self.peer = Peer(self.server)
        self.assertEqual(self.peer.next()["message"], "Ecophon endpoint retirement in progress")
        self.peer.close()
        self.clock.value += 0.02
        self.peer = Peer(self.server)
        self.hello()
        self.midi(discover)
        self.assertEqual(self.peer.next()["type"], "error")
        self.midi(cy(1, 43, 0, (8,)))
        self.barrier()
        self.assertEqual(list(self.endpoint.sent), [discover, submit, cy(1, 43, 0, (8,))])

    def test_ambiguous_send_retires_even_when_backend_reports_ready(self):
        self.hello()
        discover = cy(1, 42, 0, (8,))
        self.midi(discover)
        self.barrier()
        attempts = []
        def ambiguous(data):
            attempts.append(tuple(data))
            raise EndpointUnavailable("ambiguous test send")
        self.endpoint.send = ambiguous
        submit = cy(5, 42, 1, (1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 127, 1))
        poll = cy(14, 42, 2, (1, 0, 0, 0, 0))
        self.peer.socket.sendall(encode_frame({"type": "midi", "data": list(submit)})
                                 + encode_frame({"type": "midi", "data": list(poll)}))
        self.assertEqual(self.peer.next()["type"], "error")
        self.assertIsNone(self.peer.next())
        self.assertEqual(attempts, [submit])

    def test_ambiguous_first_discover_reserves_retired_identity(self):
        self.hello()
        original_send = self.endpoint.send
        def ambiguous(data):
            original_send(data)  # simulate delivery followed by a send error
            raise EndpointUnavailable("ambiguous first discovery")
        self.endpoint.send = ambiguous
        discover = cy(1, 42, 0, (8,))
        self.midi(discover)
        self.assertEqual(self.peer.next()["type"], "error")
        self.assertIsNone(self.peer.next())
        self.assertEqual(list(self.endpoint.sent), [discover])
        self.peer.close()
        self.endpoint.send = original_send
        self.clock.value += 1.61
        self.peer = Peer(self.server)
        self.hello()
        self.midi(discover)
        self.assertEqual(self.peer.next()["type"], "error")
        self.midi(cy(1, 43, 0, (8,)))
        self.barrier()
        self.assertEqual(list(self.endpoint.sent), [discover, cy(1, 43, 0, (8,))])

    def test_legacy_and_speech_do_not_admit_ecophon(self):
        for candidate in (0, 6, 7):
            ep = MockMidi(echo=False)
            session = Session(ep, "token", "midi", "sloop",
                              authenticated=True, population_candidate=candidate)
            self.assertEqual(session.handle({"type": "midi", "data": list(cy(1, 42, 0, (8,)))})[0]["type"], "error")
            self.assertFalse(ep.sent)
        with self.assertRaises(ValueError):
            BridgeServer(self.endpoint, "token", port=0, mode="mock",
                         population_candidate=8)


if __name__ == "__main__":
    unittest.main()
