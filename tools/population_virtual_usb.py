"""Paired controller -> real authenticated bridge -> actual pinned USB emulator.
Linux source-only evaluator; requires the corrected PLATFORM archive and a
reviewed fm1-emu checkout. No firmware flashing, target rebuild or network use.
"""
import argparse
import hashlib
import json
from pathlib import Path
import queue
import socket
import subprocess
import sys
import tempfile
import threading
import zipfile
import wave
import struct

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from bridge.server import BridgeServer
from bridge.protocol import encode_frame
from bridge.midi_io import EndpointUnavailable

ARCHIVE_SHA="0d14a439567d3a843f932f763acb190a63a086d3d2dfa9e38b50eca7229986f2"
EMU_REV="736aded65c8e2e9d652cf595fca248734483a877"
IMAGES={
    "chimeravox":"4fecfa921eb4e9b15dc3bc56d01e4cfd7cbd9b99b0b3afd8a11561ee00795987",
    "semantic_herald":"fb5ee1499c69eeeb6a917b3729b96ea8040eaf262035f2653b7f43cb38335de0",
}

def require(ok,message):
    if not ok:
        raise RuntimeError(message)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def extract(archive,directory):
    require(sha(archive.read_bytes())==ARCHIVE_SHA,"wrong PLATFORM archive")
    images={}
    with zipfile.ZipFile(archive) as z:
        require(z.testzip() is None,"archive CRC failure")
        for name,pin in IMAGES.items():
            filename=name+"-companion-emulator.xip.bin"
            found=[n for n in z.namelist() if Path(n).name==filename]
            require(len(found)==1,"missing/ambiguous image "+filename)
            data=z.read(found[0])
            require(sha(data)==pin,"wrong image "+filename)
            images[name]=directory/filename
            images[name].write_bytes(data)
    return images

def verify_capture(path, response):
    """Recompute the original receipt directly from the captured target PCM."""
    now, samples, nonzero, tail = map(int, response.split())
    with wave.open(str(path), "rb") as f:
        require((f.getnchannels(), f.getsampwidth(), f.getframerate()) == (2, 2, 44100),
                "unexpected target PCM format")
        require(f.getnframes() * 2 == samples, "target sample count mismatch")
        raw = f.readframes(f.getnframes())
    require(len(raw) == samples * 2, "truncated PCM")
    values = [v[0] for v in struct.iter_unpack("<h", raw)]
    require(sum(v != 0 for v in values) == nonzero, "target nonzero mismatch")
    require(sum(v != 0 for v in values[-4410:]) == tail, "target tail mismatch")
    return {"file": path.name, "sha256": sha(path.read_bytes()), "stereo_frames": samples // 2,
            "nonzero_samples": nonzero, "tail_nonzero_samples": tail, "time_ms": now}


class Process:
    def __init__(self,args,log):
        self.p=subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                                stderr=log,text=True,bufsize=1)
        self.lines=queue.Queue(maxsize=256)
        self.stopping=threading.Event()
        def enqueue(line):
            while not self.stopping.is_set():
                try:
                    self.lines.put(line,timeout=.05)
                    return True
                except queue.Full:
                    pass
            return False
        def read():
            for line in self.p.stdout:
                if not enqueue(line.rstrip("\n")):
                    return
            enqueue(None)
        self.reader=threading.Thread(target=read,daemon=True)
        self.reader.start()
    def send(self,line):
        self.p.stdin.write(line+"\n")
        self.p.stdin.flush()
    def read(self,prefix=""):
        for _ in range(128):
            line=self.lines.get(timeout=120)
            require(line is not None,"child closed response stream")
            if line.startswith(prefix):
                return line[len(prefix):]
        raise RuntimeError("excess unrelated child output")
    def close(self):
        self.stopping.set()
        if self.p.poll() is None:
            self.p.kill()
        self.p.wait(timeout=10)
        self.p.stdin.close()
        self.reader.join(timeout=10)
        require(not self.reader.is_alive(),"child response reader did not stop")
        self.p.stdout.close()

class Endpoint:
    connected=True
    detail="actual emulated USB endpoint"
    dropped_input=0
    def __init__(self,process,now):
        self.process=process
        self.now=now
        self.incoming=[]
    def tick(self,now):
        pass
    def receive(self,limit=128):
        out,self.incoming=self.incoming[:limit],self.incoming[limit:]
        return out
    def send(self,data):
        try:
            self.process.send("MIDI "+bytes(data).hex())
            reply=self.process.read("CYDAUX_USB MIDI ").split()
            self.now=int(reply[0])
            self.incoming.append(tuple(bytes.fromhex(reply[1])))
        except Exception as exc:
            self.connected=False
            raise EndpointUnavailable("virtual USB failed") from exc

def exercise(controller,usb,image,name,out):
    with (out/(name+"-usb.stderr")).open("w") as ulog, (out/(name+"-controller.stderr")).open("w") as clog:
        captures=out/name
        captures.mkdir()
        capture_index=0
        target=Process([str(usb),str(image),str(captures.resolve())],ulog)
        client=None
        server=None
        sock=None
        stream=None
        trace=[]
        try:
            endpoint=Endpoint(target,int(target.read("CYDAUX_USB READY ")))
            server=BridgeServer(endpoint,"fixture-token",port=0,mode="midi",
                                population_candidate=7 if name=="semantic_herald" else 6,
                                clock=lambda:endpoint.now/1000)
            def frame(message,kind):
                sock.sendall(encode_frame(message))
                for _ in range(4):
                    server.step(.01)
                response=json.loads(stream.readline())
                require(response["type"]==kind,"bridge response: "+repr(response))
                return response
            def connect():
                nonlocal sock,stream
                sock=socket.create_connection(server.address,timeout=3)
                sock.settimeout(3)
                stream=sock.makefile("rb")
                server.step(.01)
                require(frame({"type":"hello","protocol":1,"token":"fixture-token"},"hello")["ready"],
                        "bridge not ready")
            def drop():
                nonlocal sock,stream
                stream.close(); sock.close(); stream=sock=None
                for _ in range(4):
                    server.step(.01)
                require(server.client is None,"old socket not retired")
            connect()
            client=Process([str(controller),name],clog)
            client.send(str(endpoint.now))
            for _ in range(64):
                command=client.read()
                if command=="PASS "+name:
                    require(client.p.wait(timeout=10)==0,"controller failure")
                    target.send("QUIT")
                    require(target.p.wait(timeout=10)==0,"emulator failure")
                    (out/(name+"-exchanges.json")).write_text(json.dumps(trace,indent=2)+"\n")
                    print("VIRTUAL_USB_CONTROLLER_PASS",name,flush=True)
                    return
                op,value=command.split()
                if op=="MIDI":
                    msg=list(bytes.fromhex(value))
                    session=sum(msg[7+i]<<(7*i) for i in range(4))
                    if msg[6]==1 and server.client.session.companion_session not in (0,session):
                        drop(); connect()
                    result=frame({"type":"midi","data":msg},"midi")["data"]
                    response=bytes(result).hex()
                    trace.append({"request":value,"reply":response,"time_ms":endpoint.now})
                    client.send(str(endpoint.now)+" "+response)
                elif op=="DROP":
                    require(value=="0" and sock is not None,"invalid explicit retirement")
                    drop(); trace.append({"transport":"retired","time_ms":endpoint.now})
                    client.send(str(endpoint.now))
                elif op=="CONNECT":
                    require(value=="0" and sock is None,"invalid explicit connection")
                    connect(); trace.append({"transport":"authenticated","time_ms":endpoint.now})
                    client.send(str(endpoint.now))
                elif op=="ADVANCE":
                    target.send(command)
                    response=target.read("CYDAUX_USB PCM ")
                    endpoint.now=int(response.split()[0])
                    capture_index+=1
                    capture=verify_capture(captures/f"advance-{capture_index:02}.wav",response)
                    trace.append({"advance_ms":int(value),"pcm":response,"capture":capture})
                    client.send(response)
                else:
                    raise RuntimeError("unexpected controller command")
            raise RuntimeError("controller exceeded bounded transaction count")
        finally:
            # Retire the socket and bridge while the virtual endpoint still exists.
            if stream is not None: stream.close()
            if sock is not None: sock.close()
            if server is not None:
                if target.p.poll() is not None: endpoint.connected=False
                server.close()
            if client is not None: client.close()
            target.close()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--artifact",required=True,type=Path)
    p.add_argument("--emu",required=True,type=Path)
    p.add_argument("--out",required=True,type=Path)
    p.add_argument("--simulator",type=Path,help="optional built native simulator candidate route")
    args=p.parse_args()
    emu=args.emu.resolve()
    require(subprocess.check_output(["git","-C",str(emu),"rev-parse","HEAD"],text=True).strip()==EMU_REV,
            "wrong emulator revision")
    require(not subprocess.check_output(["git","-C",str(emu),"status","--porcelain","--untracked-files=no"],text=True).strip(),
            "dirty tracked emulator source")
    args.out.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)
        images=extract(args.artifact,d)
        controller=d/"controller"
        subprocess.run(["g++","-std=c++17","-O2","-Wall","-Wextra","-Werror","-fsanitize=undefined",
                        "-fsanitize-undefined-trap-on-error","-I"+str(ROOT/"include"),
                        str(ROOT/"src/companion.cpp"),str(ROOT/"src/ui.cpp"),str(ROOT/"src/profiles.cpp"),
                        str(ROOT/"tools/population_virtual_controller.cpp"),
                        "-o",str(controller)],check=True)
        radio_controller=d/"radio-controller"
        subprocess.run(["g++","-std=c++17","-O2","-Wall","-Wextra","-Werror","-fsanitize=undefined",
                        "-fsanitize-undefined-trap-on-error","-I"+str(ROOT/"include"),
                        str(ROOT/"src/companion.cpp"),str(ROOT/"src/ui.cpp"),str(ROOT/"src/profiles.cpp"),
                        str(ROOT/"tools/population_radio_controller.cpp"),
                        "-o",str(radio_controller)],check=True)
        radio_out=args.out/"radio-binding"
        radio_out.mkdir()
        # Same pinned Rust and local path crates used by PLATFORM; offline only.
        project=d/"usb"
        (project/"src").mkdir(parents=True)
        (project/"src/main.rs").write_bytes((ROOT/"tools/population_virtual_usb.rs").read_bytes())
        manifest='[package]\nname="cydaux-population-usb"\nversion="0.1.0"\nedition="2021"\n[dependencies]\n'
        for crate in ("fm1-soc","fm1-core"):
            manifest+=crate+"={path="+json.dumps(str(emu/"crates"/crate))+"}\n"
        (project/"Cargo.toml").write_text(manifest)
        subprocess.run(["rustup","run","1.95.0","cargo","build","--release","--offline",
                        "--manifest-path",str(project/"Cargo.toml")],check=True)
        usb=project/"target/release/cydaux-population-usb"
        for name,image in images.items():
            exercise(controller,usb,image,name,args.out)
            exercise(radio_controller,usb,image,name,radio_out)
            print("POPULATION_RADIO_BINDING_PASS",name,flush=True)
            if args.simulator:
                from population_simulator_witness import exercise_simulator
                exercise_simulator(args.simulator.resolve(),usb,image,name,args.out,sys.modules[__name__])
        if args.simulator:
            from population_gesture_witness import exercise as exercise_gestures
            exercise_gestures(args.simulator.resolve(),usb,images["chimeravox"],args.out/"gesture-chimeravox")
    (args.out/"START-HERE.txt").write_text(
        "Actual FM-1 emulated target PCM, not physical audio or a host synthesizer.\n"
        "Open chimeravox/advance-01.wav and semantic_herald/advance-01.wav for first speech.\n"
        "advance-02 = panic; advance-03 = expired session; advance-04 = new speech; advance-05 = final panic.\n"
        "First Chimeravox speech is driven by shared native touch hit-testing (pitch, keyboard, send, read, panic).\n"
        "Herald initial and reconnected events are driven by shared native touch hit-testing. Chimeravox reconnect remains scripted. No physical touch or live device UI claim.\n"
        "Each WAV is unmodified stereo target PCM at 44100 Hz. These are bounded excerpts, not complete phrases.\n"
        "See exchanges.json (per instrument) for exact PCM counts, hashes, and request/reply frames.\n"
        "radio-binding/ additionally exercises the actual loop-owned CandidateRadio adapter via TCP and virtual USB.\n"
        "Its advance-03/04 are lease-expiry and fresh-idle silence; advance-05 is explicit fresh speech.\n"
        "No ESP32 radio/FreeRTOS scheduling or physical claim is implied by the native radio-binding witness.\n"
        "No installation, flashing, subjective audition or independent acceptance is implied.\n")
    (args.out/"pins.json").write_text(json.dumps({"archive_sha256":ARCHIVE_SHA,"emulator":EMU_REV,
        "images":IMAGES,"controller_revision":subprocess.check_output(["git","-C",str(ROOT),"rev-parse","HEAD"],text=True).strip(),
        "scope":"actual emulated USB; no physical or independent acceptance"},indent=2)+"\n")

if __name__=="__main__":
    main()
