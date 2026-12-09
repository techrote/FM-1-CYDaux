"""Regression for paired simulator retirement with real local sockets."""
import socket
from types import SimpleNamespace
import unittest

import population_simulator_route as route_module


class FaultStream:
    def __init__(self, stream, mode):
        self.stream = stream
        self.mode = mode

    def close(self):
        if self.mode != "before":
            self.stream.close()
        if self.mode != "normal":
            raise OSError("injected stream close")


class StreamRetirementTest(unittest.TestCase):
    def test_stream_close_and_lost_combinations(self):
        for mode in ("normal", "before", "after", "absent"):
            for fail_lost in (False, True):
                for peer_closed in (False, True):
                    with self.subTest(mode=mode, fail_lost=fail_lost,
                                      peer_closed=peer_closed):
                        self.exercise(mode, fail_lost, peer_closed)

    def exercise(self, mode, fail_lost, peer_closed):
        local, peer = socket.socketpair()
        stream = local.makefile("rb") if mode != "absent" else None
        route = route_module.SimulatorRoute.__new__(route_module.SimulatorRoute)
        route.sock = local
        route.stream = FaultStream(stream, mode) if stream is not None else None
        route.generation = 7
        route.retired_at = None
        route.endpoint = SimpleNamespace(now=1234)
        route.client = SimpleNamespace(p=SimpleNamespace(poll=lambda: None))
        calls = []
        def command(line):
            calls.append(line)
            if fail_lost:
                raise RuntimeError("injected lost")
        route.command = command
        server = SimpleNamespace(client=object())
        def step(timeout):
            calls.append(timeout)
            if peer_closed or not peer.recv(1):
                server.client = None
        server.step = step
        route.server = server
        peer.settimeout(.1)
        if peer_closed:
            peer.close()
        try:
            if mode in ("before", "after"):
                with self.assertRaisesRegex(OSError, "injected stream close"):
                    route.retire()
            elif fail_lost:
                with self.assertRaisesRegex(RuntimeError, "injected lost"):
                    route.retire()
            else:
                route.retire()
            self.assertIsNone(route.sock)
            self.assertIsNone(route.stream)
            self.assertIsNone(server.client)
            self.assertEqual(route.retired_at, 1234)
            self.assertEqual(calls, ["lost 7"] + [.01] * 4)
            route.retire()
            self.assertEqual(len(calls), 5)
            if not peer_closed:
                self.assertEqual(peer.recv(1), b"")
        finally:
            if stream is not None:
                stream.close()
            local.close()
            peer.close()
        self.assertEqual(local.fileno(), -1)


if __name__ == "__main__":
    unittest.main()
