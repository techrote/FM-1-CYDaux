#!/usr/bin/env python3
"""Execute CYD native touchscreen -> pinned PLATFORM local ingress fixture.

This is a test-only semantic bridge: no device producer, CY1 wire encoding,
USB, emulator, physical or remote-telemetry claim. Use exact reviewed source.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

PLATFORM = "45708e906616dd2a4201b4fd69665191b26e394e"
GEN = "d72ae0401464a7fc6df68ec9c7a28e96996f8998"
PLATFORM_FILES = {
    "chrono_ingress.h": "81ed8bb6bb3beafd51ade3f90fc551dba9fa1132",
    "chrono_runtime.h": "f8eb3d2374e52f13f7a047f1cd457d7ea114a341",
    "rate.h": "5f568b0e76df2f1082c5b6c037617674c95c5629",
}
GEN_FILES = {
    "chrono.c": "f02f04f6ec61ab98ec100dcde30a5bfcbc17ba9c",
    "chrono.h": "1ec13770d7818277e4b82ab0dcc8e545fe926b21",
    "performance.h": "73b01eb8d94eb443a0b10a538b1c445aee119568",
    "sample_score.h": "a3148bc5a5b42f99a37628253f9f021afbdd0ba8",
    "scene_memory.h": "6c174805817db72f86af344e39322f84f2fade48",
    "control7.h": "fe7e53b736a3c8441325d1bb7423f246d6f0e4c7",
    "score_control.h": "74bb80da5b22dbcaff96daa17e981ba6fa061536",
}


def stage(source, dest, pins):
    dest.mkdir()
    for name, expected in pins.items():
        data = (source / name).read_bytes().replace(b"\r\n", b"\n")
        actual = hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
        if actual != expected:
            raise RuntimeError(f"Unreviewed source: {name}: {actual}")
        (dest / name).write_bytes(data)


def trace(binary, preset):
    commands = ["chrono on", f"tap {45+103*preset} 192", "tap 180 10"]
    specs = [None]*len(commands)
    for k, field, lo, span in ((0,"bpm",40,180),(1,"warp",-60,120),(2,"variation",0,100)):
        for code in range(128):
            x = 8+(code*303+63)//127
            commands.append(f"tap {x} {55+54*k}")
            specs.append(("K",k,code,field,lo+(code*span+63)//127))
    commands.append("tap 180 10")
    specs.append(None)
    # Extend each lane to 16, toggle bit 15, shorten to 15 (truncation),
    # then toggle bit zero. Send detached complete lane masks, never a stale scene.
    for k in range(3):
        for _ in range(16):
            commands.append(f"tap 290 {30+38*k}")
            specs.append(("P",k,"grow"))
        for x,y,action in ((300,48+38*k,"high"),(230,30+38*k,"shrink"),(16,48+38*k,"low")):
            commands.append(f"tap {x} {y}")
            specs.append(("P",k,action))
    run = subprocess.run([str(binary),"--stdio"],input="\n".join(commands+["quit"])+"\n",text=True,capture_output=True,check=True,timeout=90)
    states = [json.loads(line) for line in run.stdout.splitlines()]
    if len(states)!=len(commands)+1 or not all(s.get("ok") for s in states):
        raise RuntimeError("Native simulator command failure")
    rows = [str(preset)]
    for i,(state,spec) in enumerate(zip(states,specs)):
        ch=state["chrono"]
        if ch["origin"]!="native-engine" or ch["preset"]!=preset:
            # chrono on initially selects preset 0; permit only that first command.
            if spec is not None or state is not states[0] or ch["preset"]!=0:
                raise RuntimeError("Wrong native instrument or preset")
        if not spec:
            continue
        if spec[0]=="K":
            _,k,code,field,expected=spec
            if ch[field]!=expected:
                raise RuntimeError(f"Touch mapping mismatch {field} {code}: {ch[field]} != {expected}")
            rows.append(f"K {k} {code} {ch[field]}")
        else:
            _,k,action=spec
            lane=ch["lanes"][k]
            before=states[i-1]["chrono"]["lanes"][k]
            length,mask=before["length"],before["mask"]
            if action=="grow":
                length=min(16,length+1)
            elif action=="high":
                if length!=16:
                    raise RuntimeError("Full-width lane was not reached")
                mask ^= 1<<15
            elif action=="shrink":
                length-=1
                mask &= (1<<length)-1
            else:
                mask ^= 1
            if (lane["length"],lane["mask"])!=(length,mask):
                raise RuntimeError(f"Lane gesture mismatch: {k} {action}")
            rows.append(f"P {k} {lane['length']} {lane['mask']}")
    return "\n".join(rows)+"\n"


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--binary",type=Path,required=True)
    p.add_argument("--platform",type=Path,required=True,help=f"platform/emulator at {PLATFORM}")
    p.add_argument("--engine",type=Path,required=True,help=f"instruments/chronomorph at {GEN}")
    p.add_argument("--cc",default="gcc")
    args=p.parse_args()
    with tempfile.TemporaryDirectory(prefix="chrono-ingress-") as td:
        root=Path(td)
        stage(args.platform,root/"platform",PLATFORM_FILES)
        stage(args.engine,root/"engine",GEN_FILES)
        exe=root/"witness"
        subprocess.run([args.cc,"-std=c11","-O2","-Wall","-Wextra","-Werror","-fsanitize=undefined","-fno-sanitize-recover=all","-I",str(root/"platform"),"-I",str(root/"engine"),str(Path(__file__).with_suffix(".c")),str(root/"engine"/"chrono.c"),"-o",str(exe)],check=True,timeout=90)
        for preset in range(3):
            subprocess.run([str(exe)],input=trace(args.binary.resolve(),preset),text=True,check=True,timeout=30)


if __name__=="__main__":
    main()
