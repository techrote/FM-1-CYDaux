# Chronomorph native adapter — first slice (Draft/HOLD)

Pinned original core/profile from VIBEWARE #14 at `7fa9a16b55b321a1a8b46e174ed15e927aeaece6`; upstream native CI 46081835047 passed. Owner-authorized local integration, no general redistribution grant asserted. Not relicensed by CYDaux MIT. No changes to engine or wire format.

The host-only `ChronoAdapter` exposes actual BPM, signed warp, variation, all three full 16-bit masks and lengths, start/stop/reset, atomic scene updates, and exact lane step, cycle, clock, ticks and hits. Scene application copies bounded core state, validates all edits before committing, preserves clocks, and rejects invalid changes atomically. Disconnect is immediate stop/mute. Actual core PCM; max 4096 frames per call. No physical endpoint, verified MIDI, CY1 profile, companion UI or device telemetry is claimed yet. No native engine linked into ESP32 firmware. The adapter is a separate native test target, not advertised in the current evaluator until shared controller integration is complete.

Regression covers split-block PCM/state equality, real temporal divergence, full-width masks, invalid edit rollback, preserved clocks, distinct control-dependent audio and exact silence after disconnect. New CI pending. Next: coordinate GEN and PLATFORM on shared native profile and pattern editing with explicit transport/release semantics; do not squeeze a 16-bit mask into a 7-bit parameter or advertise unsupported Pattern capability.

## Native touchscreen editor (successor candidate)
Open the existing CYDaux evaluator and choose **Open Chronomorph native editor**. Enable sound, then tap START. Three lanes expose independent full 16-bit masks, length 1–16, active step, cycle and actual local clock phase; BPM/warp/variation controls and three preset scenes are directly mapped to the pinned C core. Tap STOP or Panic for immediate release; reset and scene selection stop and reset the engine. Pattern/length/parameter edits preserve clock phase except the core's documented length modulo adjustment. A shorter lane clears truncated bits. The same native simulator process, Canvas drawing primitives, HTTP PCM stream and audio lease/watchdog are used; this editor is not installed in the ESP32 firmware and not a new CY1 profile or FM-1 transport claim. Use Return to firmware profiles to leave the editor. One local evaluator session at a time. Physical HOLD and independent QA remain.

## Normalized macro performance page

In the native editor tap **MACROS** above the lane grid. Three full-width sliders provide BPM 40–220, warp −60..60 and variation 0–100 via the exact GEN normalized knob contract; the applied integer and canonical 0–127 code are shown separately. Drag captures only its original slider, even across START/STOP; cancellation retires capture. **PATTERN** returns to the full-width pattern editor and precise ±5 controls. Edits preserve running state, clock phase and patterns; Start/Stop/Reset remain accessible. The canonical code is not an exact representation of every integer BPM, and opening the page does not quantize an existing local value. The source header is pinned in UPSTREAM.json; no new wire IDs, MIDI CC assignment, ESP32 profile or remote pattern/telemetry claims. Local PCM and native panel gesture tests plus extracted-package qualification are required. Physical and independent QA HOLD.

## Detached Chronomorph integration witness (local semantic boundary only)

A source-pinned test fixture now sends actual native touch gestures through the
delivered companion executable and checks the resulting semantic requests
against PLATFORM's real bounded audio-owner ingress at
`45708e906616dd2a4201b4fd69665191b26e394e`, with independently native-qualified
GEN engine `d72ae0401464a7fc6df68ec9c7a28e96996f8998`. It tests all 128 codes
for each of three macros and detached 16-bit lane edits across all three
presets. Requests are assembled by the test harness from native UI state and
known touch geometry, **not emitted by a device transport**. Admission is
distinct from applied receipts; canonical code and exact applied integer are
checked separately. Panel-owned audio is compared byte-for-byte across remote
STOP and loss; fresh global Panic must be silent. All ten upstream source
blobs are checked before compilation. No upstream code is vendored by this
fixture; owner-private evaluation only, existing unspecified rights retained.

Reproduce with the native simulator and exact source directories:

```sh
python simulator/chrono_ingress_witness.py --binary build/fm1-simulator \
  --platform /path/to/platform/platform/emulator \
  --engine /path/to/gen/instruments/chronomorph --cc gcc
# Repeat with --cc clang
```

Author local: downloaded Linux evaluator 15278474084, source 526e434f, SHA256
c878a554c0245230b4ec783aed7d0db11908304944de7b5f36f808002e479de0;
100 manifest entries verified. Actual platform headers reconstructed from
repository text, seven GEN files from archive 15273508419 normalized to LF;
all ten Git blob hashes match exact reviewed pins. Both strict GCC and Clang
nonrecovering UBSan runs passed 1,152 macro and 171 pattern receipts each,
three presets, panel PCM preservation and Panic silence. This is host execution,
not an actual FM-1 emulator/USB endpoint or a new CY1 capability. Target
producer, profile negotiation, device readback and QA remain outstanding.
Existing qualified integration pins remain unchanged.
