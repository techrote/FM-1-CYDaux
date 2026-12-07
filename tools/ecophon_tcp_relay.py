"""Real localhost TCP relay for the pinned Ecophon actual-USB witness."""
from collections import deque
import json
from pathlib import Path
import select
import socket
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bridge.protocol import encode_frame
from bridge.server import BridgeServer, ECOPHON_CANDIDATE

class Endpoint:
    connected = True
    detail = "Ecophon virtual USB relay"
    def __init__(self):
        self.tx, self.rx = deque(), deque()
    def send(self, data):
        assert not self.tx, "unexpected second USB request"
        self.tx.append(bytes(data))
    def receive(self):
        result = list(self.rx)
        self.rx.clear()
        return result
    def tick(self, now):
        pass

class Relay:
    def __init__(self):
        self.ms = 0
        self.endpoint = Endpoint()
        self.bridge = BridgeServer(self.endpoint, "ecophon-fixture", port=0,
            mode="midi", population_candidate=ECOPHON_CANDIDATE,
            clock=lambda: self.ms / 1000)
        self.sock = self.stream = None
    def until(self, predicate):
        for _ in range(200):
            self.bridge.step(.005)
            if predicate():
                return
        raise RuntimeError("bounded relay wait expired")
    def readable(self):
        return bool(select.select([self.sock], [], [], 0)[0])
    def read(self):
        self.until(self.readable)
        data = self.stream.readline(8192)
        assert data.endswith(b"\n"), "incomplete TCP response"
        return json.loads(data)
    def frame(self, obj):
        self.sock.sendall(encode_frame(obj))
    def open(self, early=False):
        assert self.sock is None and not self.endpoint.tx
        self.sock = socket.create_connection(self.bridge.address, timeout=3)
        self.sock.settimeout(3)
        self.stream = self.sock.makefile("rb")
        self.bridge.step(.01)
        if early:
            assert self.read() == {"type":"error", "message":"Ecophon endpoint retirement in progress"}
            self.drop()
            return "GUARD"
        self.frame({"type":"hello","protocol":1,"token":"ecophon-fixture"})
        r = self.read()
        assert r["type"] == "hello" and r["ready"] and r["mode"] == "midi", r
        return "OPEN"
    def drop(self):
        assert self.sock is not None
        self.stream.close()
        self.sock.close()
        self.sock = self.stream = None
        self.until(lambda: self.bridge.client is None)
        assert not self.endpoint.tx, "unexpected synthetic panic or replay"
        return "DROP"
    def send(self, data):
        assert self.sock is not None and not self.endpoint.tx
        self.frame({"type":"midi","data":list(data)})
        self.until(lambda: bool(self.endpoint.tx))
        actual = self.endpoint.tx.popleft()
        assert actual == data
        for _ in range(4):
            self.bridge.step(0)
        assert not self.readable(), "reply before actual USB"
        return "TX " + actual.hex()
    def reply(self, data, stale=False):
        assert self.sock is not None
        self.endpoint.rx.append(tuple(data))
        if stale:
            for _ in range(10):
                self.bridge.step(0)
            assert not self.readable(), "retired reply reached fresh session"
            return "STALE"
        r = self.read()
        assert r["type"] == "midi" and bytes(r["data"]) == data, r
        return "RX " + bytes(r["data"]).hex()
    def close(self):
        try:
            if self.sock is not None:
                self.drop()
        finally:
            self.bridge.close()

def main():
    relay = Relay()
    try:
        for line in sys.stdin:
            parts = line.split()
            if parts == ["QUIT"]:
                print("QUIT", flush=True)
                return
            op, ms, *args = parts
            clock = int(ms)
            assert clock >= relay.ms, "target clock regressed"
            relay.ms = clock
            if op in ("OPEN","EARLY","DROP"):
                assert not args
                result = relay.drop() if op == "DROP" else relay.open(op == "EARLY")
            elif op in ("SEND","REPLY","STALE"):
                assert len(args) == 1
                data = bytes.fromhex(args[0])
                assert 15 <= len(data) <= 63
                result = relay.send(data) if op == "SEND" else relay.reply(data, op == "STALE")
            else:
                raise RuntimeError("unknown relay command")
            print(result, flush=True)
    finally:
        relay.close()

if __name__ == "__main__":
    main()
