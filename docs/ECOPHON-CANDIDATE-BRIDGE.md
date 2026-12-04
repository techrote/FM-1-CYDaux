# Ecophon candidate bridge (Draft/HOLD)

Pinned companion predecessor #47 `62129f8fee0ff215d771a100dd74c1bbf0990ccd`;
PLATFORM #149 target `57f259dfdf2c0c83b6125c38cfefa0c3499b49d4`;
paired actual virtual USB evidence #152 `74385518f0ee3415d2d7200d4a3f8ebafc18a90d`.
This change only admits the agreed source-2 candidate on the authenticated
TCP bridge; it does not add a production profile, CLI switch, physical
route or remote panic. The evaluator constructs BridgeServer with mode
"midi", default metadata and population_candidate=8 using its explicit
emulated endpoint. No mock mode or default registry change.

Discover, atomic 8-bit SET/TAKEOVER, POLL and terminal ACK only. No basic
MIDI, speech commands, raw fallback or synthesized receipt/panic. Actual
matching-session endpoint responses are forwarded unchanged. The C++ link
still owns source, sequence, operation, ticket, terminal/ACK correlation
and fresh wire identity allocation. The bridge rejects immediate retired
session reuse; it is not a global session allocator. Ambiguous send
retires the authenticated TCP lifetime and drops remaining input frames.
After close, the bridge drains incoming bytes while refusing reconnection
for 1600 ms (target lease 1500 ms). This guard is not proof that an
arbitrarily delayed backend has drained; qualify actual target retirement
and timing before enabling a user-facing route.

Run: python -m unittest discover -s tests/bridge -v.
Recorder/socket tests are not actual USB, audio, firmware or independent
acceptance. Next integrate the pinned #152 actual target and #47 link
through this TCP bridge, then bind the shared touchscreen gestures.
