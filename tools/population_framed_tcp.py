"""Actual C++ CandidateSession -> authenticated TCP -> actual native FM-1 endpoint.
The endpoint adapter is native, not USB or physical hardware.
"""
import ctypes as C
import json
from pathlib import Path
import socket
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from bridge.server import BridgeServer
from bridge.protocol import encode_frame

BytePtr=C.POINTER(C.c_uint8)
Exchange=C.CFUNCTYPE(C.c_size_t,BytePtr,C.c_size_t,C.c_uint32,BytePtr)

class Endpoint:
    connected=True
    detail="actual native population endpoint"
    dropped_input=0
    def __init__(self,lib):
        self.lib=lib
        self.now=0
        self.incoming=[]
        self.sent=[]
    def tick(self,now):
        pass
    def send(self,data):
        self.sent.append(tuple(data))
        raw=(C.c_uint8*len(data))(*data)
        out=(C.c_uint8*63)()
        n=self.lib.actual_receive(raw,len(data),self.now,out)
        assert 15<=n<=63
        self.incoming.append(tuple(out[:n]))
    def receive(self,limit=128):
        out,self.incoming=self.incoming[:limit],self.incoming[limit:]
        return out

def main():
    lib=C.CDLL(sys.argv[1])
    profile=sys.argv[2]
    lib.actual_receive.argtypes=[BytePtr,C.c_size_t,C.c_uint32,BytePtr]
    lib.actual_receive.restype=C.c_size_t
    lib.set_framed_transport.argtypes=[Exchange]
    lib.set_framed_transport.restype=None
    lib.run_framed_controller.argtypes=[C.c_int,C.POINTER(C.c_char_p)]
    lib.run_framed_controller.restype=C.c_int
    endpoint=Endpoint(lib)
    server=BridgeServer(endpoint,"fixture-token",port=0,mode="midi",
                        population_candidate=7 if profile=="herald" else 6,
                        clock=lambda:0.0)
    sock=socket.create_connection(server.address,timeout=2)
    sock.settimeout(2)
    stream=sock.makefile("rb")
    def send(frame,expected):
        sock.sendall(encode_frame(frame))
        for _ in range(4):
            server.step(.01)
        reply=json.loads(stream.readline())
        assert reply["type"]==expected,reply
        return reply
    def connect():
        server.step(.01)
        assert send({"type":"hello","protocol":1,"token":"fixture-token"},"hello")["ready"]
    connect()
    @Exchange
    def exchange(data,n,now,out):
        try:
            endpoint.now=now
            message=list(data[:n])
            # The controller retires its wire session on timeout. A new
            # discovery uses a new authenticated socket, never the old epoch.
            session=sum(message[7+i]<<(7*i) for i in range(4))
            if message[6]==1 and server.client.session.companion_session not in (0,session):
                stream.close()
                sock.close()
                for _ in range(4):
                    server.step(.01)
                assert server.client is None
                reopen()
            reply=send({"type":"midi","data":message},"midi")["data"]
            assert 15<=len(reply)<=63
            for i,b in enumerate(reply):
                out[i]=b
            return len(reply)
        except Exception:
            import traceback
            traceback.print_exc()
            return 0
    def reopen():
        nonlocal sock,stream
        sock=socket.create_connection(server.address,timeout=2)
        sock.settimeout(2)
        stream=sock.makefile("rb")
        connect()
    try:
        lib.set_framed_transport(exchange)
        argv=(C.c_char_p*2)(b"paired",profile.encode())
        assert lib.run_framed_controller(2,argv)==0
        assert any(m[6]==(12 if profile=="herald" else 11) for m in endpoint.sent)
        assert any(m[6]==16 for m in endpoint.sent)
        print("AUTHENTICATED_TCP_PASS profile="+profile,flush=True)
    finally:
        stream.close()
        sock.close()
        server.close()

if __name__=="__main__":
    main()
