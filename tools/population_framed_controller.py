"""Candidate common C++ framing/session -> exact actual FM-1 app -> PCM.
Native only: no virtual USB, touchscreen, physical or independent claim.
"""
import argparse
import hashlib
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
TARGET = {
    "instruments/voxform/voxform.c": "5733f00a82d889d63d409c43763485bfacb32fd1",
    "instruments/voxform/voxform.h": "f63cbd1df532a452e71e741f7ce8b20ba75a1d69",
    "instruments/tts_population/population.c": "648d23fd5ecfc6a2441a9db54129ced05bd4df55",
    "instruments/tts_population/population.h": "233dffb5bb70c203133a389ddfb23a9c358801df",
    "instruments/tts_population/fm1_app.h": "1aac9d07f3846de068772ebc392214a9a398065f",
    "platform/companion/population_endpoint.h": "d88e661cc2c8e61933afa075cee722419f68437e",
    "platform/companion/population_receipt.h": "ea5382b7dd956d349dd010c565b23fe2a50ae451",
    "platform/companion/population_origin.h": "0a41fc6a41868226aa1b37a3fefb978dbe6b755c",
    "platform/companion/population_wire.h": "4eb4e563753addf412816f96db8853996545cec0",
    "platform/emulator/rate.h": "5f568b0e76df2f1082c5b6c037617674c95c5629",
    "platform/companion/cyd_endpoint.c": "04fbcd4a5c760f04dddee285da02622c252b8082",
    "platform/companion/cyd_endpoint.h": "9a88162a21e8ec1255971793bc6f23a3f38b18b5"
}
REV = "e6809bb4b91e29dd92898dbb7a6b4fb67c79c2a5"
DRIVER = r'''
#include <stdint.h>
#include <assert.h>
#include "population_endpoint.h"
#include "population_receipt.h"
#include "population_wire.h"
#include "population_origin.h"
#include "cyd_endpoint.h"
#include "rate.h"
#define RING_PUBLISH() ((void)0)
static uint32_t fm1_ticks(void){return 0;}
#include "adapter.inc"
static CydEndpoint endpoint;
static PopFrameLease lease;
int actual_init(void){
#ifdef POP_HERALD
    sh_init(&context);
#endif
    return population_frame_init(&endpoint,&lease,1);
}
size_t actual_receive(const uint8_t *msg,size_t len,uint32_t now,uint8_t *out){
    size_t n=0;
    assert(cyd_endpoint_receive(&endpoint,msg,len,now,out,&n));
    assert(!endpoint.reply_pending);
    return n;
}
unsigned actual_pcm(void){
    unsigned nonzero=0;
    for(unsigned b=0;b<8;b++){
        int32_t out[512]={0};
        app_audio(out,256);
        for(unsigned i=0;i<512;i+=2){
            assert(out[i]==out[i+1]); nonzero+=out[i]!=0;
        }
    }
    return nonzero;
}
void actual_tick(uint32_t now){cyd_endpoint_tick(&endpoint,now);}
void actual_disconnect(void){cyd_endpoint_disconnect(&endpoint);}
'''
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("--cc",choices=["gcc","clang"],required=True)
    parser.add_argument('--tcp',action='store_true',help='route C++ frames through actual authenticated bridge')
    args=parser.parse_args()
    source=args.source.resolve()
    assert subprocess.check_output(["git","-C",str(source),"rev-parse","HEAD"],text=True).strip()==REV
    for path,expected in TARGET.items():
        data=(source/path).read_bytes()
        blob=hashlib.sha1(("blob %d\0"%len(data)).encode()+data).hexdigest()
        assert blob==expected,"changed dependency: "+path
    data=(source/"instruments/tts_population/fm1_app.h").read_bytes()
    start=data.index(b"enum { CAP=4 };")
    end=data.index(b"static unsigned adjust",start)
    cxx={"gcc":"g++","clang":"clang++"}[args.cc]
    flags=["-O2","-Wall","-Wextra","-Werror","-fsanitize=undefined","-fsanitize-undefined-trap-on-error"]
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)
        (d/"adapter.inc").write_bytes(data[start:end])
        (d/"driver.c").write_text(DRIVER)
        for herald in (False,True):
            objects=[]
            for i,path in enumerate([d/"driver.c",source/"instruments/voxform/voxform.c",
                                     source/"instruments/tts_population/population.c",
                                     source/"platform/companion/cyd_endpoint.c"]):
                obj=d/f"{i}.o"
                subprocess.run([args.cc,"-std=c11",*flags,"-Wno-unused-function","-Wno-unused-variable",
                                "-DPOP_TYPED_FRAME_CANDIDATE",*(["-fPIC"] if args.tcp else []),*(["-DPOP_HERALD"] if herald else []),
                                "-I"+str(source/"platform/companion"),"-I"+str(source/"platform/emulator"),
                                "-c",str(path),"-o",str(obj)],check=True)
                objects.append(str(obj))
            exe=d/("paired.so" if args.tcp else "paired")
            subprocess.run([cxx,"-std=c++17",*flags,*(["-shared","-fPIC","-DPOP_FRAMED_LIBRARY"] if args.tcp else []),"-I"+str(ROOT/"include"),
                            str(ROOT/"src/companion.cpp"),str(ROOT/"tools/population_framed_controller.cpp"),
                            *objects,"-o",str(exe)],check=True)
            if args.tcp:
                subprocess.run(["python3",str(ROOT/"tools/population_framed_tcp.py"),str(exe),"herald" if herald else "chimera"],check=True)
            else:
                subprocess.run([str(exe),"herald" if herald else "chimera"],check=True)
    print("PLATFORM "+REV)
if __name__=="__main__":
    main()
