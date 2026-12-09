"""Reusable native simulator supervisor for the pinned virtual FM-1 route.

The simulator owns the CY1 session and touch model. This adapter owns the
authenticated socket, actual USB process, and virtual sample-clock advancement.
No physical endpoint, replay or host synthesis. Commands are synchronous.
"""
import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import secrets
import socket

import population_virtual_usb as witness


# Pinned PLATFORM #58 cyd_endpoint.h: lease 1500 ms. A TCP drop or
# panic does not disconnect USB. Allow 10 ms of virtual clock margin.
RECONNECT_GUARD_MS = 1510
FRAME_HEADER = b"P6\n320 240\n255\n"
FRAME_SIZE = len(FRAME_HEADER) + 320 * 240 * 3


def verify_framebuffer(path):
    """Require a complete native RGB8 capture, not just a successful ACK."""
    try:
        with path.open("rb") as stream:
            data = stream.read(FRAME_SIZE + 1)
    except OSError as exc:
        raise RuntimeError(f"cannot read framebuffer: {path}") from exc
    witness.require(len(data) == FRAME_SIZE and data.startswith(FRAME_HEADER),
                    f"invalid framebuffer: {path}")


class SimulatorRoute:
    def __init__(self, simulator, usb, image, name, out):
        self.name = name
        self.out = out.resolve()
        self.stack = ExitStack()
        self.target = self.client = self.server = self.sock = self.stream = None
        self.clock = self.generation = self.capture_index = 0
        self.session = 0
        self.retired_at = None
        self.lease_wait = None
        self.trace = []
        self.out.mkdir(parents=True, exist_ok=False)
        try:
            ulog = self.stack.enter_context((self.out / "usb.stderr").open("w"))
            slog = self.stack.enter_context((self.out / "simulator.stderr").open("w"))
            self.target = witness.Process([str(usb), str(image), str(self.out)], ulog)
            self.endpoint = witness.Endpoint(self.target, int(self.target.read("CYDAUX_USB READY ")))
            self.token = secrets.token_hex(16)
            self.server = witness.BridgeServer(
                self.endpoint, self.token, port=0, mode="midi",
                population_candidate=7 if name == "semantic_herald" else 6,
                clock=lambda: self.endpoint.now / 1000)
            self.client = witness.Process([str(simulator), "--population-stdio"], slog)
        except BaseException:
            self.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def command(self, line):
        witness.require(len(self.trace) < 10000, "command budget exhausted; start a new evaluation")
        self.client.send(line)
        state = json.loads(self.client.read())
        self.trace.append({"command": line, "state": state})
        witness.require(state["ok"], repr(state))
        parts = line.split(None, 1)
        if parts and parts[0] == "frame":
            witness.require(len(parts) == 2, "frame requires a path")
            verify_framebuffer(Path(parts[1]))
        return state

    def sync(self):
        witness.require(self.endpoint.now >= self.clock, "clock moved backwards")
        while self.endpoint.now != self.clock:
            step = min(self.endpoint.now - self.clock, 60000)
            self.command("tick " + str(step))
            self.clock += step

    def exchange(self, message, kind):
        self.sock.sendall(witness.encode_frame(message))
        for _ in range(4):
            self.server.step(.01)
        response = json.loads(self.stream.readline())
        witness.require(response["type"] == kind, repr(response))
        return response

    def connect(self, session):
        witness.require(self.sock is None and self.session < session < (1 << 28),
                        "fresh session required")
        # Only on explicit reconnect, expire the old firmware lease without
        # issuing MIDI or refreshing it. Record the real target PCM.
        self.lease_wait = None
        if self.retired_at is not None:
            remaining = RECONNECT_GUARD_MS - (self.endpoint.now - self.retired_at)
            if remaining > 0:
                self.lease_wait = self.advance(remaining)
        self.generation += 1
        self.session = session
        try:
            self.sock = socket.create_connection(self.server.address, timeout=3)
            self.sock.settimeout(3)
            self.stream = self.sock.makefile("rb")
            self.server.step(.01)
            witness.require(self.exchange({"type":"hello","protocol":1,"token":self.token},
                                          "hello")["ready"], "bridge refused")
            self.sync()
            self.command(f"begin {self.name} {self.generation} {session}")
            state = self.flush(1)
            witness.require(state["ready"], "identity not admitted")
            return state
        except BaseException:
            self.retire()
            raise

    def retire(self):
        if self.sock is None:
            return
        # Drop the socket even if the simulator has already failed. Never retry
        # an ambiguous frame, never carry queued mutation across a generation.
        try:
            if self.client is not None and self.generation and self.client.p.poll() is None:
                self.command(f"lost {self.generation}")
        finally:
            try:
                if self.stream is not None:
                    self.stream.close()
            except BaseException:
                # A failed makefile close can retain the descriptor even after
                # socket.close(). End the connection before releasing ownership.
                try:
                    self.sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass  # Already disconnected; still attempt socket.close().
                raise
            finally:
                self.stream = None
                self.sock.close()
                self.sock = None
                if self.server is not None:
                    for _ in range(4):
                        self.server.step(.01)
                    witness.require(self.server.client is None, "old socket not retired")
                    self.retired_at = self.endpoint.now

    def flush(self, expected=None, allow_empty=False):
        witness.require(self.sock is not None, "not connected")
        try:
            self.sync()
            state = self.command("take")
            witness.require(not state["close"], "candidate requested transport retirement")
            tx = state["tx"]
            if not tx and allow_empty:
                return None
            witness.require(bool(tx), "expected real frame")
            response = self.exchange({"type":"midi","data":list(bytes.fromhex(tx))}, "midi")["data"]
            self.sync()
            state = self.command(f"rx {self.generation} " + bytes(response).hex())
            witness.require(not state["close"] and state["reply"] != 0, "invalid or retired reply: " + repr(state))
            if expected is not None:
                witness.require(state["reply"] == expected, "unexpected typed reply: " + repr(state))
            return state
        except BaseException:
            self.retire()
            raise

    def drain(self):
        for _ in range(16):
            state = self.flush(allow_empty=True)
            if state is None:
                return self.command("state")
        self.retire()
        raise RuntimeError("bounded transaction drain exceeded")

    def advance(self, ms):
        witness.require(1 <= ms <= 2000 and self.capture_index < 512, "advance requires 1..2000 ms; maximum 512 captures")
        try:
            self.target.send(f"ADVANCE {ms}")
            receipt = self.target.read("CYDAUX_USB PCM ")
            self.endpoint.now = int(receipt.split()[0])
            self.capture_index += 1
            capture = witness.verify_capture(self.out / f"advance-{self.capture_index:02}.wav", receipt)
            self.sync()
            return capture
        except BaseException:
            self.retire()
            raise

    def close(self):
        try:
            if self.sock is not None:
                self.retire()
        finally:
            try:
                if self.server is not None:
                    if self.target.p.poll() is not None:
                        self.endpoint.connected = False
                    self.server.close()
            finally:
                try:
                    with ExitStack() as children:
                        for child in (self.target, self.client):
                            if child is not None:
                                children.callback(child.close)
                finally:
                    try:
                        (self.out / "command-trace.json").write_text(json.dumps(self.trace, indent=2) + "\n")
                    finally:
                        self.stack.close()


def bounded_decimal(token, maximum):
    if not token.isascii() or not token.isdecimal():
        return None
    digits = token.lstrip("0") or "0"
    if len(digits) > len(str(maximum)):
        return None
    value = int(digits)
    return value if value <= maximum else None


def run_interactive(route):
    session = 71
    route.connect(session)
    print("Touch: tap/down/move/up X Y; advance MS; frame; state; drop; reconnect; quit")
    print("Virtual time advances on MIDI, advance, or explicit reconnect lease expiry; WAVs are target excerpts.")
    while True:
        try:
            parts = input("CYDaux> ").split()
        except EOFError:
            break
        if not parts:
            continue
        command = parts[0]
        if command == "advance":
            ms = bounded_decimal(parts[1], 2000) if len(parts) == 2 else None
            if ms is None or ms == 0:
                print("Advance requires one integer in 1..2000 ms.")
                continue
            print(route.advance(ms))
            if route.sock is not None:
                print(route.drain())
        elif command in ("tap", "down", "move", "up"):
            x = bounded_decimal(parts[1], 319) if len(parts) == 3 else None
            y = bounded_decimal(parts[2], 239) if len(parts) == 3 else None
            if x is None or y is None:
                print("Touch requires integer X (0..319) and Y (0..239).")
                continue
            print(route.command(f"{command} {x} {y}"))
            if route.sock is not None:
                print(route.drain())
        elif command in ("quit", "drop", "reconnect", "frame", "cancel", "state"):
            if len(parts) != 1:
                print(f"{command} accepts no arguments.")
                continue
            if command == "quit":
                break
            if command == "drop":
                route.retire()
            elif command == "reconnect":
                if route.sock is not None:
                    print("Already connected; use drop before reconnect.")
                    continue
                session += 1
                print(route.connect(session))
                if route.lease_wait is not None:
                    print({"lease_wait": route.lease_wait})
            elif command == "frame":
                print(route.command("frame " + str(route.out / "screen.ppm")))
            else:
                print(route.command(command))
                if route.sock is not None:
                    print(route.drain())
        else:
            print("Unknown command; use documented commands only.")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--simulator", type=Path, required=True)
    p.add_argument("--usb", type=Path, required=True, help="verified PLATFORM #98 prebuilt host")
    p.add_argument("--artifact", type=Path, required=True, help="original pinned #58 ZIP")
    p.add_argument("--profile", choices=tuple(witness.IMAGES), required=True)
    p.add_argument("--out", type=Path, required=True, help="new evidence directory")
    args = p.parse_args()
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        images = witness.extract(args.artifact, Path(tmp))
        with SimulatorRoute(args.simulator.resolve(), args.usb.resolve(),
                            images[args.profile], args.profile, args.out) as route:
            run_interactive(route)


if __name__ == "__main__":
    main()
