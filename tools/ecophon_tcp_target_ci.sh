#!/usr/bin/env bash
# Focused companion integration; QA143/PLATFORM100 eligible frozen #158 build recipe.
set -euo pipefail
MODE="${1:-ci}"
OWNER_TAKES="${2:-}"
case "$MODE" in ci|--interactive) ;; *) echo "usage: $0 [--interactive [takes-directory]]" >&2; exit 2;; esac
export LC_ALL=C
CYD_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TARGET=4a3586a805dd0486046ea79458a5de2bae781d24
TARGET_TREE=92c490c4dcf348e5618a2e3d3d0770742ac3e37a
TARGET_XIP_SHA=72073996b72a42218c4a169a45b1abfb0f14c8b20648e114af003108f7c5b981
DINGHY=92f17b28f2d05f2f78fd1b160b58475d518902c8
EMU=736aded65c8e2e9d652cf595fca248734483a877
TC_SHA=cb896562418a2be93edb9bac26af4bc81a106a32974002a78e6b9fc203c93990
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
CI_PATH="$CYD_ROOT/ecophon-tcp-results"
CI_RES=$(realpath -m -- "$CI_PATH")
# Compare canonical destinations before creating or claiming any owner directory.
owner_path() {
    local path
    path=$(realpath -m -- "$1") || return 2
    case "$path" in /|"$CI_RES"|"$CI_RES"/*)
        echo "Owner takes cannot overlap CI results: $path" >&2; return 2;; esac
    case "$CI_RES" in "$path"/*)
        echo "Owner takes cannot contain CI results: $path" >&2; return 2;; esac
    printf '%s\n' "$path"
}
if [[ "$MODE" == "--interactive" ]]; then
    if [[ -n "$OWNER_TAKES" ]]; then
        RES=$(owner_path "$OWNER_TAKES")
        mkdir -p -- "$RES"
    else
        OWNER_ROOT=$(owner_path "$CYD_ROOT/ecophon-owner-results")
        mkdir -p -- "$OWNER_ROOT"
        RES=$(mktemp -d "$OWNER_ROOT/owner-takes.XXXXXX")
    fi
    # Never overwrite an earlier audition or its provenance. The permanent
    # marker also arbitrates simultaneous launches targeting the same directory.
    existing=$(find "$RES" -mindepth 1 -maxdepth 1 -print -quit)
    if [[ -n "$existing" ]] || ! mkdir -- "$RES/.cydaux-session"; then
        echo "Interactive takes directory must be new or empty: $RES" >&2
        exit 2
    fi
    printf 'Takes: %s\n' "$RES"
else
    # Preserve earlier #55 owner claims and never follow an output symlink.
    if [[ -L "$CI_PATH" ]]; then
        echo "CI results root must not be a symlink: $CI_PATH" >&2; exit 2
    fi
    RES="$CI_RES"
    mkdir -p -- "$RES"
    conflict=$(find "$RES" \( -name .cydaux-session -o -type l \) -print -quit)
    if [[ -n "$conflict" ]]; then
        echo "CI results contain an owner claim or symlink; use a fresh checkout: $conflict" >&2
        exit 2
    fi
fi
# CI-only component checks exercise synthetic console/PCM fixtures, not target evidence.
if [[ "$MODE" == "ci" ]]; then
    timeout 60 python3 "$CYD_ROOT/tools/test_ecophon_session_paths.py" 2>&1 | tee "$RES/session-paths-component.txt"
    timeout 60 python3 "$CYD_ROOT/tools/test_retirement_check.py" 2>&1 | tee "$RES/retirement-verifier-component.txt"
    timeout 60 python3 "$CYD_ROOT/tools/test_studio_retirement.py" 2>&1 | tee "$RES/studio-retirement-component.txt"
    timeout 60 xvfb-run -a python3 "$CYD_ROOT/tools/test_gui_retirement.py" 2>&1 | tee "$RES/gui-retirement-component.txt"
    timeout 60 xvfb-run -a python3 "$CYD_ROOT/tools/test_gui_timeout.py" 2>&1 | tee "$RES/gui-timeout-component.txt"
    timeout 60 python3 "$CYD_ROOT/tools/test_studio_audition_gate.py" 2>&1 | tee "$RES/studio-audition-gate-component.txt"
    timeout 60 python3 "$CYD_ROOT/tools/test_studio_manual_receipt.py" 2>&1 | tee "$RES/studio-manual-receipt-component.txt"
    timeout 60 python3 "$CYD_ROOT/tools/test_studio_audition_http.py" 2>&1 | tee "$RES/studio-audition-http-component.txt"
    timeout 60 python3 "$CYD_ROOT/tools/test_studio_capture_receipt.py" 2>&1 | tee "$RES/studio-capture-receipt-component.txt"
    timeout 60 python3 "$CYD_ROOT/tools/test_studio_atomic_capture.py" 2>&1 | tee "$RES/studio-atomic-capture-component.txt"
    timeout 60 python3 "$CYD_ROOT/tools/test_studio_status_delimiter.py" 2>&1 | tee "$RES/studio-status-delimiter-component.txt"
    timeout 60 xvfb-run -a python3 "$CYD_ROOT/tools/test_gui_audition.py" 2>&1 | tee "$RES/gui-audition-component.txt"
    timeout 60 xvfb-run -a python3 "$CYD_ROOT/tools/test_gui_status_delimiter.py" 2>&1 | tee "$RES/gui-status-delimiter-component.txt"
    timeout 60 xvfb-run -a python3 "$CYD_ROOT/tools/test_gui_malformed_capture.py" 2>&1 | tee "$RES/gui-malformed-capture-component.txt"
    timeout 60 xvfb-run -a python3 "$CYD_ROOT/tools/test_ecophon_tcp_gui_capture.py" 2>&1 | tee "$RES/gui-capture-correlation-component.txt"
    timeout 60 xvfb-run -a python3 "$CYD_ROOT/tools/test_ecophon_tcp_gui_edit.py" 2>&1 | tee "$RES/gui-edit-correlation-component.txt"
    timeout 60 xvfb-run -a python3 "$CYD_ROOT/tools/test_ecophon_tcp_gui_audition.py" 2>&1 | tee "$RES/gui-audition-correlation-component.txt"
    timeout 60 xvfb-run -a python3 "$CYD_ROOT/tools/test_ecophon_tcp_gui_capture_receipt.py" 2>&1 | tee "$RES/gui-capture-receipt-correlation-component.txt"
fi
checkout() {
    git init -q "$2"
    git -C "$2" remote add origin "$1"
    git -C "$2" fetch --depth=1 origin "$3"
    git -C "$2" checkout --detach FETCH_HEAD
    test "$(git -C "$2" rev-parse HEAD)" = "$3"
}
checkout https://github.com/techrote/FM-1-VIBEWARE.git "$TMP/platform" "$TARGET"
ROOT="$TMP/platform"
test "$(git -C "$ROOT" rev-parse 'HEAD^{tree}')" = "$TARGET_TREE"
HERE="$ROOT/platform/companion"
ENGINE="$ROOT/instruments/ecophon"
PLATFORM="$ROOT/platform/emulator"
test "$(git -C "$CYD_ROOT" hash-object bridge/server.py)" = 635f7d744f04248e5564920ee943246a867382a5
printf 'platform=%s\nplatform_tree=%s\ncompanion=%s\ncompanion_tree=%s\ndinghy=%s\nemulator=%s\ntoolchain_archive=%s\n' "$TARGET" "$(git -C "$ROOT" rev-parse 'HEAD^{tree}')" "$(git -C "$CYD_ROOT" rev-parse HEAD)" "$(git -C "$CYD_ROOT" rev-parse 'HEAD^{tree}')" "$DINGHY" "$EMU" "$TC_SHA" > "$RES/pins.txt"
export CYDAUX_TCP_RELAY="$CYD_ROOT/tools/ecophon_tcp_relay.py"
# Full original companion source, not reconstructed frame helpers.
for source in "$ROOT/qualification/ecophon_paired_codec.cpp" "$CYD_ROOT/src/companion.cpp" "$CYD_ROOT/tools/ecophon_tcp_touch.cpp"; do
    g++ -std=c++17 -O2 -Wall -Wextra -Werror -pedantic -I"$CYD_ROOT/include" \
        -c "$source" -o "$TMP/$(basename "$source" .cpp).o"
done
ar rcs "$TMP/libecopair.a" "$TMP/ecophon_paired_codec.o" "$TMP/companion.o" "$TMP/ecophon_tcp_touch.o"
checkout https://github.com/zvenson/dinghy.git "$TMP/dinghy" "$DINGHY"
checkout https://github.com/joakimeriksson/fm1-emu.git "$TMP/emu" "$EMU"
curl -fL --retry 2 --max-time 240 -o "$TMP/tc.tar.xz" https://github.com/jvitkauskas/pi32v2-llvm/releases/download/pi32v2-23.1.5-2/pi32v2-llvm-23.1.5-2-linux-x64.tar.xz
printf '%s  %s\n' "$TC_SHA" "$TMP/tc.tar.xz" | sha256sum -c -
mkdir "$TMP/tc" "$TMP/source"
tar -xJf "$TMP/tc.tar.xz" -C "$TMP/tc" --strip-components=1
TC="$TMP/tc/bin"
"$TC/clang" --version > "$RES/compiler.txt"
git -C "$TMP/dinghy" archive "$DINGHY" | tar -x -C "$TMP/source"
python3 "$HERE/prepare_platform.py" "$TMP/source"
python3 "$HERE/prepare_config_epoch.py" "$TMP/source"
python3 "$HERE/prepare_ota_epoch.py" "$TMP/source"
cp "$PLATFORM/ecophon_app.c" "$TMP/source/firmware/src/dinghy.c"
cd "$TMP/source"
"$TC/clang" -target pi32v2 -mcpu=ac791n -Os -ffunction-sections -fno-builtin -Wall -Wno-unused-function \
    -Ifirmware/hal -Ifirmware/src -Ifirmware/gen -I"$ENGINE" -I"$HERE" -I"$PLATFORM" -I"$PLATFORM/include" \
    -DVIBEWARE_ECOPHON_CYD_CANDIDATE=1 -DAPP_VER='"dev"' -DFELUCCA_ID='"FM-1_990"' -c firmware/src/dinghy.c -o "$TMP/app.o"
for source in "$ENGINE/ecophon.c" "$HERE/cyd_endpoint.c" "$HERE/arithmetic.c"; do
    "$TC/clang" -target pi32v2 -mcpu=ac791n -Os -ffreestanding -fno-builtin -ffunction-sections \
        -I"$PLATFORM/include" -I"$HERE" -Wall -Wextra -Werror -c "$source" -o "$TMP/$(basename "$source" .c).o"
done
for source in firmware/crt0.S firmware/hal/fm1_vec.S firmware/hal/fm1_isr.S; do
    "$TC/clang" -target pi32v2 -mcpu=ac791n -c "$source" -o "$TMP/$(basename "$source" .S).o"
done
"$TC/ld.lld" --gc-sections -e _start -T firmware/app.ld -Map="$RES/ecophon.map" \
    "$TMP/crt0.o" "$TMP/fm1_vec.o" "$TMP/fm1_isr.o" "$TMP/app.o" "$TMP/ecophon.o" "$TMP/cyd_endpoint.o" "$TMP/arithmetic.o" -o "$TMP/ecophon.elf"
test -z "$("$TC/llvm-nm" -u "$TMP/ecophon.elf")"
"$TC/llvm-size" -A "$TMP/ecophon.elf" | tee "$RES/target-size.txt"
"$TC/llvm-readelf" -h -l "$TMP/ecophon.elf" > "$RES/target-elf.txt"
python3 "$PLATFORM/elf_xip.py" "$TMP/ecophon.elf" "$TMP/ecophon.xip.bin" | tee "$RES/xip.json"
printf '%s  %s\n' "$TARGET_XIP_SHA" "$TMP/ecophon.xip.bin" | sha256sum -c - | tee "$RES/xip-identity.txt"
mkdir -p "$TMP/harness/src"
cp "$CYD_ROOT/tools/ecophon_tcp_target.rs" "$TMP/harness/src/main.rs"
cp "$CYD_ROOT/tools/ecophon_tcp_interactive.rs" "$TMP/harness/src/interactive.rs"
cat > "$TMP/harness/build.rs" <<'BUILD'
fn main() {
    println!("cargo:rustc-link-search=native={}",std::env::var("ECO_PAIR_LIB").unwrap());
    println!("cargo:rustc-link-lib=static=ecopair");
    println!("cargo:rustc-link-lib=dylib=stdc++");
}
BUILD
export ECO_PAIR_LIB="$TMP"
cat > "$TMP/harness/Cargo.toml" <<MANIFEST
[package]
name = "ecophon-cyd-usb"
version = "0.1.0"
edition = "2021"
[dependencies]
fm1-soc = { path = "$TMP/emu/crates/fm1-soc" }
fm1-core = { path = "$TMP/emu/crates/fm1-core" }
[profile.release]
opt-level = 3
MANIFEST
cargo build --release --offline --manifest-path "$TMP/harness/Cargo.toml"
BIN="$TMP/harness/target/release/ecophon-cyd-usb"
if [[ "$MODE" == "--interactive" ]]; then
    "$BIN" "$TMP/ecophon.xip.bin" "$RES" --interactive
else
    timeout 600 "$BIN" "$TMP/ecophon.xip.bin" "$RES" | tee "$RES/paired-virtual-usb.txt"
    printf '%s\n' play dry connect rain 'capture 100' status dry 'capture 100' 'capture 1000' 'capture 300' status rain connect rain 'capture 100' home 'capture 100' quit |
        timeout 600 "$BIN" "$TMP/ecophon.xip.bin" "$RES/console" --interactive | tee "$RES/console.txt"
    python3 "$CYD_ROOT/tools/ecophon_tcp_console_check.py" "$RES"
    # Actual virtual cable retirement witness; isolated output directory per execution.
    timeout 660 python3 "$CYD_ROOT/tools/ecophon_tcp_retirement_check.py" "$BIN" "$TMP/ecophon.xip.bin" "$RES" 2>&1 | tee "$RES/retirement-actual.txt"
    timeout 600 xvfb-run -a python3 "$CYD_ROOT/tools/ecophon_tcp_gui.py" --smoke "$BIN" "$TMP/ecophon.xip.bin" --output "$RES/gui-takes" | tee "$RES/gui.txt"
    python3 "$CYD_ROOT/tools/ecophon_tcp_studio_check.py" 2>&1 | tee "$RES/studio-component.txt"
    timeout 600 python3 "$CYD_ROOT/tools/ecophon_tcp_studio_browser.py" "$BIN" "$TMP/ecophon.xip.bin" "$RES/studio-browser" | tee "$RES/studio-browser.txt"
fi
# Deliberately no ELF/XIP or emulator binary in results.
