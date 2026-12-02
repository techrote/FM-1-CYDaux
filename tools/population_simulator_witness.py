"""Actual native simulator mode through the frozen virtual USB endpoint.
Called by the existing pinned virtual evaluator, not a mock speech engine."""
import json
import socket
from pathlib import Path

def exercise_simulator(simulator, usb, image, name, out, witness):
    require = witness.require
    out = out / ("simulator-" + name)
    out.mkdir()
    with (out / "usb.stderr").open("w") as ulog, (out / "simulator.stderr").open("w") as slog:
        target = witness.Process([str(usb), str(image), str(out.resolve())], ulog)
        client = None
        server = None
        sock = None
        stream = None
        trace = []
        try:
            endpoint = witness.Endpoint(target, int(target.read("CYDAUX_USB READY ")))
            server = witness.BridgeServer(endpoint, "fixture-token", port=0, mode="midi",
                population_candidate=7 if name == "semantic_herald" else 6,
                clock=lambda: endpoint.now / 1000)
            sock = socket.create_connection(server.address, timeout=3)
            sock.settimeout(3)
            stream = sock.makefile("rb")
            server.step(.01)
            def exchange(message, kind):
                sock.sendall(witness.encode_frame(message))
                for _ in range(4):
                    server.step(.01)
                reply = json.loads(stream.readline())
                require(reply["type"] == kind, repr(reply))
                return reply
            require(exchange({"type":"hello","protocol":1,"token":"fixture-token"}, "hello")["ready"],
                "bridge refused")
            client = witness.Process([str(simulator), "--population-stdio"], slog)
            clock = 0
            def command(line):
                client.send(line)
                state = json.loads(client.read())
                require(state["ok"], repr(state))
                trace.append({"command": line, "state": state})
                return state
            def sync():
                nonlocal clock
                require(endpoint.now >= clock, "clock moved backwards")
                if endpoint.now != clock:
                    command("tick " + str(endpoint.now - clock))
                    clock = endpoint.now
            def flush():
                sync()
                tx = command("take")["tx"]
                require(bool(tx), "expected real frame")
                response = exchange({"type":"midi","data":list(bytes.fromhex(tx))}, "midi")["data"]
                sync()
                return command("rx 1 " + bytes(response).hex())
            sync()
            command("begin " + name + " 1 71")
            require(flush()["ready"], "identity not admitted")
            if name == "semantic_herald":
                command("tap 80 180")
                flush()
                command("tap 280 220")
            else:
                command("tap 289 42")
                command("down 150 125")
                command("up 150 125")
                flush()
                command("tap 75 220")
                command("tap 25 180")
                # AA1 via the shared phonetic keyboard
                command("tap 34 124")
                command("tap 34 124")
                command("tap 267 149")
                command("tap 289 180")
                flush()
                flush()
                command("tap 130 220")
            target.send("ADVANCE 160")
            receipt = target.read("CYDAUX_USB PCM ")
            endpoint.now = int(receipt.split()[0])
            capture = witness.verify_capture(out / "advance-01.wav", receipt)
            require(capture["nonzero_samples"] > 256, "no actual speech PCM")
            sync()
            command("tap 155 145" if name == "semantic_herald" else "tap 55 178")
            state = flush()
            require("SESSION" in state["audio"], "no applied session observation")
            command("frame " + str((out / "applied.ppm").resolve()))
            require((out / "applied.ppm").stat().st_size > 230400, "missing framebuffer")
            command("tap 240 180" if name == "semantic_herald" else "tap 260 178")
            flush()
            target.send("ADVANCE 150")
            receipt = target.read("CYDAUX_USB PCM ")
            endpoint.now = int(receipt.split()[0])
            panic = witness.verify_capture(out / "advance-02.wav", receipt)
            require(panic["tail_nonzero_samples"] == 0, "panic did not silence")
            sync()
            command("lost 1")
            require(not command("state")["ready"] and not command("take")["tx"], "stale replay")
            command("quit")
            require(client.p.wait(timeout=10) == 0, "simulator exit")
            (out / "trace.json").write_text(json.dumps({"commands":trace,"speech":capture,"panic":panic},indent=2)+"\n")
            print("POPULATION_SIMULATOR_PASS", name, flush=True)
        finally:
            if stream is not None: stream.close()
            if sock is not None: sock.close()
            if server is not None:
                if target.p.poll() is not None: endpoint.connected=False
                server.close()
            if client is not None: client.close()
            target.close()
