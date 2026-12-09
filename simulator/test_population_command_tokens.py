"""Native candidate command grammar; synthetic identity frames, not target/audio QA."""
import json
import subprocess
import sys


def run(exe, commands):
    proc = subprocess.run([exe, "--population-stdio"],
                          input="\n".join(commands + ["quit"]) + "\n",
                          text=True, capture_output=True, timeout=10)
    rows = [json.loads(line) for line in proc.stdout.splitlines()]
    assert len(rows) == len(commands) + 1, (proc.stderr, rows)
    assert rows[-1] == {"ok": True, "quit": True}
    assert proc.returncode == int(any(not row["ok"] for row in rows))
    return rows[:-1]


def identity(discovery, profile):
    data = bytearray.fromhex(discovery)
    assert data[6] == 1 and data[13] == 1
    payload = [6, 1, 0, 2, 3, 2] if profile == "chimeravox" else [7, 1, 0, 0, 6, 2]
    data[6], data[13] = 2, len(payload)
    return (data[:14] + bytes(payload) + b"\xf7").hex()


def qualify(exe):
    failures = []
    count = 0
    for profile in ("chimeravox", "semantic_herald"):
        begin = f"begin {profile} 4294967295 268435455"
        tx = run(exe, [begin, "take"])[-1]["tx"]
        response = identity(tx, profile)
        prefix = [begin, "take"]
        accept = "rx 4294967295 " + response
        ready = prefix + [accept]
        assert run(exe, ready)[-1]["ready"]
        suffix = ["state", "take", "lost 4294967295", "state", "take"]
        cases = [([], f"begin {profile} {args}", ["state", "take"]) for args in (
            "1+2", "+1 2", "-1 2", "1 +2", "4294967296 2",
            "4294967297 2", "1 268435456", "1 4294967297", "1 2junk", "0 2")]
        cases += [(prefix, cmd, [accept] + suffix) for cmd in (
            "rx -1 " + response, "rx +4294967295 " + response,
            "rx 4294967295" + response, "rx 4294967296 " + response,
            "tick +1000", "tick -0", "tick 60001")]
        cases += [(ready, cmd, suffix) for cmd in (
            "lost -1", "send-failed -1", "lost +4294967295",
            "send-failed 4294967296", "tap 25+220", "down +25 220",
            "move 25 220junk", "up 25 240")]
        for before, command, after in cases:
            count += 1
            ref = run(exe, before + after)
            got = run(exe, before + [command] + after)
            if got[len(before)]["ok"] or got[:len(before)] + got[len(before)+1:] != ref:
                failures.append((profile, command, got[len(before)]))
        # Canonical/padded positive boundary and generation retirement.
        padded = [f"begin {profile} 0004294967295 000268435455", "take",
                  "rx 0004294967295 " + response, "tick 0000", "tap 00025 00220",
                  "send-failed 4294967295", "lost 4294967295", "take"]
        canonical = [begin, "take", accept, "tick 0", "tap 25 220",
                     "send-failed 4294967295", "lost 4294967295", "take"]
        actual = run(exe, padded)
        assert actual == run(exe, canonical) and all(row["ok"] for row in actual)
        assert actual[2]["ready"] and actual[5]["close"] and not actual[-1]["active"] and not actual[-1]["tx"]
    print(f"{count-len(failures)}/{count} malformed cases; 2 canonical/padded flows")
    for failure in failures:
        print(failure[0], failure[1], "accepted=" + str(failure[2]["ok"]))
    return not failures


if __name__ == "__main__":
    sys.exit(0 if qualify(sys.argv[1]) else 1)
