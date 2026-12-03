#!/usr/bin/env python3
"""Actual #39 native touch -> #140 audio-owner transaction component; no wire.
Usage: python simulator/eco_transaction_witness.py EXTRACTED_LINUX39 VIBEWARE_CHECKOUT --cc gcc
"""
import argparse
import hashlib
import json
import pathlib
import subprocess
import tempfile

CONTROLLER = '7614eb34bd39deb407e5afe980559e045f050c35'
TARGET = 'c9c94323c1cc8dc5d832862a0262c73e03f1aa27'
BLOBS = {
    'instruments/ecophon/ecophon.c': 'b64a48903a0d7e6723e02ef1c360745292d9a84a',
    'instruments/ecophon/ecophon.h': '99425a68f9184999e05b3a8cceafe94a636e5fbe',
    'instruments/ecophon/environment_memory.h': '5d6016956c5aa423f6dd0f349471dcca5bb62b4c',
    'instruments/ecophon/habitat_arc.h': '55baa29993949ec1b659c3554d64f3495dbbcbc0',
    'instruments/ecophon/population_tide.h': 'f687bbafec2c2d0647ea7a438d0ba0c25fa98255',
    'instruments/ecophon/sample_performance.h': 'c4ebf441268e2bd214d296cd068bb0acac22061b',
    'instruments/ecophon/target_performance.h': '0bcb36e07bf8b963c518fab1bbb0b85979e19336',
    'platform/emulator/rate.h': '5f568b0e76df2f1082c5b6c037617674c95c5629',
    'platform/emulator/ecophon_panel_runtime.h': '3df685477c24b40a0b549a740bade65f63747a1c',
    'platform/emulator/ecophon_transaction.h': '10f890e97acfbcbca5b7fc31c0109e36da0c97eb',
}

def triple(s):
    return [s[k] for k in ('fertility', 'sharing', 'pressure')]

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('controller', type=pathlib.Path)
    p.add_argument('target', type=pathlib.Path)
    p.add_argument('--cc', default='gcc')
    a = p.parse_args()
    root = a.controller.resolve()
    m = json.loads((root/'manifest.json').read_text())
    assert m['source_commit'] == CONTROLLER and not m['source_dirty']
    for path, entry in m['files'].items():
        data = (root/path).read_bytes()
        assert len(data) == entry['size'] and hashlib.sha256(data).hexdigest() == entry['sha256'], path
    with subprocess.Popen([str(root/'fm1-simulator'), '--stdio'], cwd=root, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as proc:
        def cmd(c):
            proc.stdin.write(c+'\n'); proc.stdin.flush()
            j = json.loads(proc.stdout.readline()); assert j['ok'], j
            return j['eco']
        cmd('eco on'); cmd('audio-clock on'); cmd('tap 45 220')
        dry = triple(cmd('tap 95 220'))
        assert cmd('tap 180 8')['arcActive']
        same = cmd('tap 95 220'); assert triple(same) == dry and not same['arcActive']
        rain = triple(cmd('tap 220 220'))
        proc.stdin.close(); assert proc.wait(timeout=5) == 0
    assert dry == [0,0,255] and rain == [255,220,0]
    here = pathlib.Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory() as temp:
        d = pathlib.Path(temp)
        for rel, expected in BLOBS.items():
            src = a.target/rel
            if not src.is_file(): src = a.target/pathlib.Path(rel).name
            data = src.read_bytes().replace(b'\r\n', b'\n')
            assert hashlib.sha1(f'blob {len(data)}\0'.encode()+data).hexdigest() == expected, rel
            (d/src.name).write_bytes(data)
        exe = d/'witness'
        subprocess.run([a.cc,'-std=c11','-O2','-Wall','-Wextra','-Wpedantic','-Werror','-fsanitize=undefined',
                        '-fno-sanitize-recover=all','-I'+str(here.parent/'include'),'-I'+str(d),
                        str(here/'eco_transaction_witness.c'),str(d/'ecophon.c'),'-o',str(exe)],check=True)
        result = subprocess.run([str(exe)],input=' '.join(map(str,dry+rain))+'\n',text=True,check=True,capture_output=True)
    print(json.dumps({'controller':CONTROLLER,'target':TARGET,'verified_controller_files':len(m['files']),
                      'verified_target_blobs':len(BLOBS),'dry':dry,'rain':rain,'compiler':a.cc,
                      'result':result.stdout.strip(),'scope':'native component, no wire or target firmware'},indent=2))

if __name__ == '__main__': main()
