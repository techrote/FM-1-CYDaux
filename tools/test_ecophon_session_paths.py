#!/usr/bin/env python3
"""Exercise the shell driver's session routing; no compiler, network, or target execution."""
import concurrent.futures
import os
from pathlib import Path
import subprocess
import tempfile

SOURCE = Path(__file__).with_name('ecophon_tcp_target_ci.sh')


def make_fixture(source, path):
    # Execute the production path-selection code and final interactive invocation,
    # with a synthetic writer replacing the expensive target build/harness.
    prologue, _ = source.split('# CI-only component checks', 1)
    invocation = source.split(
        'cargo build --release --offline --manifest-path "$TMP/harness/Cargo.toml"\n', 1
    )[1].split('\nelse\n', 1)[0]
    path.parent.mkdir(parents=True)
    path.write_text(prologue + '''printf '%s\\n' "$RUN_ID" > "$RES/pins.txt"
mkdir -p "$TMP/source" "$TMP/harness/target/release"
cat > "$TMP/harness/target/release/ecophon-cyd-usb" <<'STUB'
#!/bin/bash
set -eu
mkdir -p -- "$2"
printf '%s\\n' "$RUN_ID" > "$2/take-001.wav"
STUB
chmod +x "$TMP/harness/target/release/ecophon-cyd-usb"
cd "$TMP/source"
''' + invocation + '\nelse\n    printf "CI results: %s\\n" "$RES"\nfi\n')


def main():
    with tempfile.TemporaryDirectory(prefix='cydaux session fixture ') as tmp:
        root = Path(tmp)
        driver = root / 'repo' / 'tools' / 'driver.sh'
        caller = root / 'caller with spaces'
        caller.mkdir()
        make_fixture(SOURCE.read_text(), driver)

        def run(run_id, *args):
            return subprocess.run(['bash', str(driver), *args], cwd=caller,
                                  env={**os.environ, 'RUN_ID': run_id},
                                  capture_output=True, text=True, timeout=15)

        def take_dir(result):
            assert result.returncode == 0, (result.returncode, result.stdout, result.stderr)
            return Path(next(line[7:] for line in result.stdout.splitlines()
                             if line.startswith('Takes: ')))

        def assert_receipts(path, identity):
            for file in ('pins.txt', 'take-001.wav'):
                assert (path / file).read_text() == identity + '\n'

        ci_root = driver.parent.parent / 'ecophon-tcp-results'
        owner_root = driver.parent.parent / 'ecophon-owner-results'
        # A fresh explicit owner launch must not claim any CI destination.
        alias = caller / 'CI alias'
        alias.symlink_to(ci_root, target_is_directory=True)
        for path in (ci_root, ci_root / 'console', ci_root / 'gui-takes' / 'session-test',
                     ci_root / 'studio-browser', alias, alias / 'console',
                     ci_root / '..' / ci_root.name, driver.parent.parent):
            assert run('collision', '--interactive', str(path)).returncode == 2, path
        assert not ci_root.exists()
        # A pre-existing legacy claim (including nested claims) must survive CI.
        for path in (ci_root, ci_root / 'console'):
            path.mkdir(parents=True, exist_ok=True)
            (path / '.cydaux-session').mkdir()
            (path / 'pins.txt').write_text('owner\n')
            assert run('ci', 'ci').returncode == 2, path
            assert (path / 'pins.txt').read_text() == 'owner\n'
            (path / 'pins.txt').unlink()
            (path / '.cydaux-session').rmdir()
            path.rmdir()
        # CI must not follow a fixed output symlink into an owner directory.
        owner_root.mkdir()
        (owner_root / 'pins.txt').write_text('owner\n')
        (ci_root / 'pins.txt').symlink_to(owner_root / 'pins.txt')
        assert run('ci', 'ci').returncode == 2
        assert (owner_root / 'pins.txt').read_text() == 'owner\n'
        (ci_root / 'pins.txt').unlink()
        (owner_root / 'pins.txt').unlink()
        ci_root.rmdir()
        ci_root.symlink_to(owner_root, target_is_directory=True)
        assert run('ci', 'ci').returncode == 2
        assert not (owner_root / 'pins.txt').exists()
        ci_root.unlink()

        a = take_dir(run('first', '--interactive'))
        b = take_dir(run('second', '--interactive'))
        assert a != b
        assert a.parent == b.parent == owner_root
        assert_receipts(a, 'first')
        assert_receipts(b, 'second')
        relative = take_dir(run('relative', '--interactive', 'relative output'))
        assert relative == caller / 'relative output'
        assert_receipts(relative, 'relative')
        empty = owner_root / 'gui-takes' / 'session-test'
        empty.mkdir(parents=True)
        assert take_dir(run('gui', '--interactive', str(empty))) == empty
        assert run('overwrite', '--interactive', str(empty)).returncode == 2
        assert_receipts(empty, 'gui')
        studio = owner_root / 'studio-takes' / 'session-test'
        studio.mkdir(parents=True)
        assert take_dir(run('studio', '--interactive', str(studio))) == studio
        assert_receipts(studio, 'studio')
        legacy = root / 'legacy takes'
        legacy.mkdir()
        (legacy / 'take-001.wav').write_text('previous')
        assert run('overwrite', '--interactive', str(legacy)).returncode == 2
        assert (legacy / 'take-001.wav').read_text() == 'previous'
        same = root / 'same session'
        same.mkdir()
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(
                lambda identity: run(identity, '--interactive', str(same)), ('raceA', 'raceB')))
        assert sorted(r.returncode for r in results) == [0, 2]
        assert (same / 'take-001.wav').read_text() == (same / 'pins.txt').read_text()
        ci = run('ci', 'ci')
        assert ci.returncode == 0
        assert f'CI results: {driver.parent.parent}/ecophon-tcp-results' in ci.stdout
        assert_receipts(a, 'first')
        assert_receipts(empty, 'gui')
        assert_receipts(studio, 'studio')
        assert run('bad', '--bad').returncode == 2
    print('PASS: interactive output isolation, caller-relative paths, empty-directory '
          'compatibility, no overwrite, concurrent claim, reserved CI root/subtrees/aliases, '
          'legacy claim and symlink refusal, unchanged CI root and invalid mode')


if __name__ == '__main__':
    main()
