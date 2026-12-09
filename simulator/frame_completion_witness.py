"""Linux native and population framebuffer delivery fault witness (no target claims)."""
import json
import pathlib
import resource
import signal
import subprocess
import sys
import tempfile


SIZE = len(b"P6\n320 240\n255\n") + 320 * 240 * 3


def run(exe, mode, prefix, path, limit=None):
    def constrain():
        signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
        resource.setrlimit(resource.RLIMIT_FSIZE, (limit, limit))

    commands = prefix + [f"frame {path}", "state", "quit"]
    p = subprocess.run([exe, mode], input="\n".join(commands) + "\n",
                       text=True, capture_output=True, timeout=10,
                       preexec_fn=constrain if limit is not None else None,
                       restore_signals=False)
    rows = [json.loads(line) for line in p.stdout.splitlines()]
    assert len(rows) == len(commands), (p.stderr, rows)
    assert all(row["ok"] for row in rows[:len(prefix)])
    assert rows[-2]["ok"] and rows[-1]["ok"]
    return p.returncode, rows[len(prefix)], rows[-2]


def qualify(exe):
    cases = [("--stdio", []), ("--stdio", ["profile sloop"]),
             ("--population-stdio", ["begin chimeravox 1 1"]),
             ("--population-stdio", ["begin semantic_herald 1 1"])]
    failures = []
    with tempfile.TemporaryDirectory() as d:
        for i, (mode, prefix) in enumerate(cases):
            root = pathlib.Path(d)
            good = root / f"{i} valid frame.ppm"
            rc, row, state = run(exe, mode, prefix, good)
            assert rc == 0 and row["ok"]
            data = good.read_bytes()
            assert len(data) == SIZE and data.startswith(b"P6\n320 240\n255\n")
            for limit in (SIZE - 1, SIZE - 15, 1000):
                bad = root / f"{i}-{limit}.ppm"
                rc, row, after = run(exe, mode, prefix, bad, limit)
                assert bad.stat().st_size == limit
                if rc != 1 or row.get("ok") or row.get("error") != "cannot write frame" or after != state:
                    failures.append((mode, prefix, limit, rc, row.get("ok"), after == state))
            repeat = root / f"{i} repeat.ppm"
            rc, row, after = run(exe, mode, prefix, repeat)
            assert rc == 0 and row["ok"] and after == state and repeat.read_bytes() == data
    print(f"{12-len(failures)}/12 fault cases; 8/8 valid captures")
    for failure in failures:
        print(failure)
    return not failures


if __name__ == "__main__":
    sys.exit(0 if qualify(sys.argv[1]) else 1)
