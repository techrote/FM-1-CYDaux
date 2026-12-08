#!/usr/bin/env python3
"""Opt-in Companion Studio actual virtual Ecophon backend; no physical route."""
import argparse
import hmac
import io
import json
import os
from pathlib import Path
import re
import secrets
import signal
import struct
import sys
import subprocess
import tempfile
import threading
import time
import wave
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
from ecophon_studio_audition import AuditionGate, AUDITIONS

COMMANDS = ('play', 'home', 'connect', 'disconnect', 'dry', 'rain',
            'capture 100', 'capture 500', 'capture 1000')
# The pinned target emits whole 256-frame stereo DMA halves (512 values).
# Allow one half plus 2 ms of step-clock rounding and the DAC-rate offset.
# 768 values (8.71 ms at WAV rate) is a bounded correlation window, not
# a claim of exact-duration capture. The WAV retains its actual frame count.
CAPTURE_TOLERANCE_VALUES = 768
CAPTURE = re.compile(r'CAPTURE (take-\d{3}\.wav) values=(\d+) nonzero=(\d+)')
RECEIPT = re.compile(r'RECEIPT (dry|rain) generation=\d+ ticket=\d+ (APPLIED|UNCHANGED) acknowledged')
TERMINAL_STATUS = re.compile(r'STATUS ready=(?:true|false) idle=(?:true|false) last_ack=(?:true|false) ticket=[0-9]+ outcome=[0-9]+ \(historical receipt; not live telemetry\)')
ROOT = Path(__file__).resolve().parent.parent


class Backend:
    """One outstanding command; status delimiter; ambiguous results never replayed."""
    def __init__(self, argv, takes, timeout=120):
        self.takes = Path(takes)
        self.timeout = timeout
        self.cv = threading.Condition()
        self.ready = self.connected = self.pending = self.closed = False
        self.remaining = 120  # console has a 256-line input limit; two lines/action
        self.status = 'Starting pinned virtual target'
        self.receipt = ''
        self.notice = ''
        self.retirement = ''  # historical; reconnect cannot adjudicate an abandoned edit
        self.files = {}
        self.pending_command = None
        self.capture_files = {}
        self.capture_contaminated = False
        self.capture_ms = None
        self.gate = AuditionGate(self)
        self.p = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, text=True, encoding='utf-8',
                                  errors='replace', bufsize=1, start_new_session=True)
        self.reader = threading.Thread(target=self.read, daemon=True)
        self.reader.start()

    def snapshot(self):
        with self.cv:
            return dict(ready=self.ready, connected=self.connected, pending=self.pending,
                        closed=self.closed, remaining=self.remaining, status=self.status,
                        receipt=self.receipt, notice=self.notice, retirement=self.retirement,
                        manual_available=self.gate.manual_available(),
                        audition_available=self.gate.available(),
                        takes=[dict(name=n, values=v, nonzero=z, label=self.gate.labels.get(n, '')) for n, (_, v, z) in self.files.items()])

    def fail(self, reason):
        self.ready = self.connected = self.pending = False
        self.closed = True
        self.pending_command = None
        self.capture_files.clear()
        self.capture_ms = None
        self.receipt = ''
        self.status = reason
        self.cv.notify_all()

    def read(self):
        try:
            for line in self.p.stdout:
                with self.cv:
                    if self.closed:
                        break
                    self.consume(line.rstrip())
                    self.cv.notify_all()
        finally:
            with self.cv:
                if not self.closed:
                    self.fail('Target exited; no live state; no automatic replay')

    def consume(self, line):
        # An unsolicited receipt cannot advance the session ticket, even when
        # its generation and ticket would otherwise be the next valid pair.
        if RECEIPT.fullmatch(line) and self.pending_command not in ('rain', 'dry'):
            self.gate.generation, self.gate.receipt = None, None
            self.receipt = ''
            self.notice = 'Unsolicited receipt; disconnect and reconnect explicitly'
            self.retirement = self.notice
            if self.capture_ms is not None:
                self.capture_contaminated = True
                self.capture_files.clear()
            return
        self.gate.observe(line)
        if line.startswith('COMMANDS '):
            self.ready = True
            self.status = 'Ready; connect explicitly'
        elif line.startswith('LINK ready generation='):
            self.connected = True
            self.receipt = ''
        elif line.startswith(('LINK disconnected', 'LINK idle retirement')):
            self.connected = False
            self.receipt = ''
        elif RECEIPT.fullmatch(line):
            # The command owner publishes only after matching terminal STATUS.
            if self.gate.receipt is None:
                self.receipt = ''
                self.notice = 'Uncorrelated receipt; disconnect and reconnect explicitly'
        elif line.startswith('STATUS ') and self.pending:
            # Only the pinned console's complete status forms delimit a command.
            # A malformed delimiter leaves stream ownership unknown; close it
            # rather than publishing provisional audio or accepting more input.
            if line != 'STATUS disconnected; no live telemetry' and not TERMINAL_STATUS.fullmatch(line):
                self.fail('Malformed terminal status; outcome unknown; restart explicitly')
                return
            self.connected = line.startswith('STATUS ready=true')
            if not self.connected:
                self.receipt = ''
            # STATUS ends console I/O, not the Studio transaction. Only the
            # command owner may publish the provisional batch after validation.
            if self.capture_contaminated:
                self.capture_files.clear()
            self.pending = False
            self.pending_command = None
            self.capture_ms = None
            self.status = line
        elif line.startswith('REFUSED '):
            self.notice = line
            if line.startswith(('REFUSED intervention outcome unknown:', 'REFUSED discovery retired:')):
                self.retirement = line
        elif (match := CAPTURE.fullmatch(line)):
            if self.capture_contaminated:
                return
            name, count, nonzero = match.groups()
            count, nonzero = int(count), int(nonzero)
            if (self.capture_ms is None or
                    abs(count - self.capture_ms * 88200 // 1000) > CAPTURE_TOLERANCE_VALUES):
                self.notice = 'Capture duration not correlated; no automatic retry'
                return
            path = self.takes / name
            try:
                if (name in self.files or name in self.capture_files or not 0 < count <= 100000
                        or not 0 <= nonzero <= count or path.is_symlink()):
                    raise ValueError('Invalid or duplicate capture')
                if path.stat().st_size > 201000:
                    raise ValueError('Oversize WAV')
                payload = path.read_bytes()
                with wave.open(io.BytesIO(payload), 'rb') as wav:
                    if (wav.getnchannels(), wav.getsampwidth(), wav.getframerate(), wav.getnframes()*2) != (2, 2, 44100, count):
                        raise ValueError('Invalid PCM format')
                    pcm = wav.readframes(wav.getnframes())
                if len(pcm) != count*2 or sum(v != 0 for (v,) in struct.iter_unpack('<h', pcm)) != nonzero:
                    raise ValueError('Invalid PCM data')
                self.capture_files[name] = (payload, count, nonzero)
            except (OSError, EOFError, ValueError, wave.Error):
                self.notice = 'Capture failed verification'
        elif line.startswith('CAPTURE '):
            self.notice = 'Capture failed verification'

    def command(self, cmd):
        return self.gate.execute(cmd)

    def _command(self, cmd):
        with self.cv:
            if cmd not in COMMANDS:
                raise ValueError('Unsupported command')
            if not self.ready or self.closed or self.pending or not self.remaining:
                raise RuntimeError('Backend unavailable or command outstanding')
            if cmd in ('dry', 'rain') and not self.connected:
                raise RuntimeError('Connect explicitly first')
            self.remaining -= 1
            self.pending = True
            self.pending_command = cmd
            self.capture_files.clear()
            self.capture_contaminated = False
            self.capture_ms = int(cmd.split()[1]) if cmd.startswith('capture ') else None
            self.notice = ''
            try:
                self.p.stdin.write(cmd + '\nstatus\n')
                self.p.stdin.flush()
            except (OSError, ValueError):
                self.fail('Command outcome unknown; no replay')
                raise RuntimeError(self.status)
            if not self.cv.wait_for(lambda: not self.pending, self.timeout):
                self.fail('Command timed out; outcome unknown; restart explicitly')
            if self.closed:
                raise RuntimeError(self.status)
            return self.snapshot()

    def close(self):
        with self.cv:
            self.fail('Session closed')
            try:
                self.p.stdin.write('quit\n'); self.p.stdin.flush(); self.p.stdin.close()
            except (OSError, ValueError):
                pass
        try:
            self.p.wait(timeout=5)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(self.p.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            self.p.wait(timeout=5)
        self.reader.join(timeout=2)
        if self.reader.is_alive():
            try:
                os.killpg(self.p.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            self.reader.join(timeout=2)
        if not self.reader.is_alive():
            self.p.stdout.close()


PAGE = '''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Companion Studio | Ecophon</title>
<style>body{font:16px system-ui;background:#15202b;color:#e5eaf0;max-width:760px;margin:2rem auto;padding:1rem}button{font:inherit;padding:.8rem;margin:.2rem;border-radius:.4rem}button:disabled{opacity:.45}section{background:#233444;padding:1rem;margin:1rem 0;border-radius:.6rem}small{color:#bac7cf}audio{max-width:100%;display:block;margin:.6rem 0}</style>
<h1>Companion Studio / Ecophon</h1><p>Actual virtual FM-1 · step-clock audition · no live telemetry, continuous streaming or physical route.</p><section><p id="status">Starting…</p><p id="receipt"></p><p id="notice" role="status"></p><p id="retirement"></p><small id="budget"></small></section><section id="controls"></section><section><h2>Verified target takes</h2><div id="takes"></div></section><small>Close this server with Ctrl+C. Relaunch the standard Studio without --actual-ecophon to use native instruments.</small>
<script>const token='TOKEN', commands=COMMANDS;let busy=false,state=null,epoch=0;const buttons=new Map(),listed=new Map();const el=id=>document.getElementById(id);
for(const cmd of commands){const b=document.createElement('button');b.textContent=cmd.startsWith('audition ')?cmd.split(' ')[1].toUpperCase()+' + 500 ms audition':cmd.toUpperCase();b.disabled=true;b.onclick=()=>send(cmd);el('controls').append(b);buttons.set(cmd,b)}
function render(s){state=s;el('status').textContent=s.status;el('receipt').textContent=s.receipt?'Historical receipt: '+s.receipt:'No acknowledged receipt in this session';el('notice').textContent=s.notice;el('retirement').textContent=s.retirement&&s.retirement!==s.notice?'Last session retirement: '+s.retirement:'';el('budget').textContent=s.remaining+' actions remaining';for(const [c,b] of buttons)b.disabled=busy||!s.ready||s.pending||s.closed||!s.remaining||(['dry','rain'].includes(c)&&!s.manual_available)||(c.startsWith('audition ')&&!s.audition_available);for(const t of s.takes){const label=t.name+' · '+(t.values/88200).toFixed(3)+' s · '+t.nonzero+'/'+t.values+' nonzero'+(t.label?' · '+t.label:'');if(listed.has(t.name)){listed.get(t.name).textContent=label;continue}const p=document.createElement('p');p.textContent=label;listed.set(t.name,p);const a=document.createElement('audio');a.controls=true;a.preload='none';a.src='/takes/'+t.name;el('takes').append(p,a)}}
async function refresh(){if(busy)return;const e0=++epoch;try{const r=await fetch('/state',{cache:'no-store'});if(!r.ok)throw Error('State unavailable');const s=await r.json();if(!busy&&e0===epoch)render(s)}catch(e){if(!busy&&e0===epoch){for(const b of buttons.values())b.disabled=true;el('notice').textContent=e.message}}}
async function send(cmd){if(busy)return;busy=true;++epoch;render(state);let error='';try{const r=await fetch('/command',{method:'POST',headers:{'Content-Type':'application/json','X-Studio-Token':token},body:JSON.stringify({command:cmd})});const s=await r.json();if(!r.ok)throw Error(s.error);render(s)}catch(e){error=e.message}finally{busy=false;await refresh();if(error)el('notice').textContent=error}}
refresh();setInterval(refresh,750);</script></html>'''


def server_for(backend, port=0):
    token = secrets.token_hex(24)
    page = PAGE.replace('TOKEN', token).replace('COMMANDS', json.dumps(COMMANDS + AUDITIONS)).encode()
    class Handler(BaseHTTPRequestHandler):
        def allowed(self):
            return self.headers.get('Host') == f'127.0.0.1:{self.server.server_port}'

        def reply(self, code, content, mime='application/json'):
            self.send_response(code)
            self.send_header('Content-Type', mime)
            self.send_header('Content-Length', str(len(content)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('X-Frame-Options', 'DENY')
            self.end_headers()
            self.wfile.write(content)

        def obj(self, code, data):
            self.reply(code, json.dumps(data).encode())

        def do_GET(self):
            if not self.allowed():
                return self.obj(403, {'error': 'Loopback only'})
            path = urlsplit(self.path).path
            if path == '/':
                self.reply(200, page, 'text/html; charset=utf-8')
            elif path == '/state':
                self.obj(200, backend.snapshot())
            elif path.startswith('/takes/'):
                name = path[len('/takes/'):]
                with backend.cv:
                    item = backend.files.get(name)
                if item:
                    self.reply(200, item[0], 'audio/wav')
                else:
                    self.obj(404, {'error': 'Unknown verified take'})
            else:
                self.obj(404, {'error': 'Not found'})

        def do_POST(self):
            if (not self.allowed() or self.headers.get('Origin') != 'http://' + self.headers.get('Host', '')
                    or not hmac.compare_digest(self.headers.get('X-Studio-Token', ''), token)):
                return self.obj(403, {'error': 'Use this Studio page'})
            if self.path != '/command':
                return self.obj(404, {'error': 'Not found'})
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length <= 256 or self.headers.get_content_type() != 'application/json':
                    raise ValueError('Invalid request')
                data = json.loads(self.rfile.read(length))
                if not isinstance(data, dict) or not isinstance(data.get('command'), str):
                    raise ValueError('Invalid command')
                self.obj(200, backend.command(data['command']))
            except (ValueError, UnicodeError) as error:
                self.obj(400, {'error': str(error)})
            except RuntimeError as error:
                self.obj(409, {'error': str(error)})

    server = ThreadingHTTPServer(('127.0.0.1', port), Handler)
    server.daemon_threads = True
    return server


def serve(port=8781, no_open=False):
    if not sys.platform.startswith('linux'):
        raise RuntimeError('Actual Ecophon is a Linux source-build mode; use native Studio on Windows')
    out = ROOT / 'ecophon-owner-results' / 'studio-takes'
    out.mkdir(parents=True, exist_ok=True)
    takes = Path(tempfile.mkdtemp(prefix='session-', dir=out)).resolve()
    backend = Backend(['bash', str(ROOT / 'tools/ecophon_tcp_target_ci.sh'), '--interactive', str(takes)], takes)
    server = None
    try:
        server = server_for(backend, port)
        url = f'http://127.0.0.1:{server.server_port}/'
        print(f'Companion Studio actual virtual Ecophon: {url}\nTakes: {takes}', flush=True)
        if not no_open:
            webbrowser.open(url)
        server.serve_forever(poll_interval=.2)
    except KeyboardInterrupt:
        pass
    finally:
        if server:
            server.server_close()
        backend.close()
    return 0
