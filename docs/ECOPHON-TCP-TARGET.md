# Ecophon TCP / actual virtual USB qualification (Draft/HOLD)

Focused qualification successor of #48 9c240a5b740c695da51b04149f9eed082a02b330.
Pin PLATFORM #154 14e0b11c6cf91576aee0640a085910a0aa69e903, the reset-atomic successor of frozen #152.
Reuse its target build recipe, engine, C++ pair wrapper and toolchain pins.
No target runtime, registry, physical CLI or wire change.

Rust owns the actual virtual CPU, USB and target clock. Python uses the
existing BridgeServer and an authenticated loopback TCP socket. Outgoing
TCP requests must emerge unchanged before injection into USB; only actual
USB replies may return through the bridge. No optimistic receipt or
synthesized panic. Reconnect guard uses modeled target time. A previously
captured actual ACK is injected at the relay boundary after reconnect:
this tests stale filtering, not actual target delayed-queue/reset timing.

Linux: run `bash tools/ecophon_tcp_target_ci.sh`. The focused workflow is
additional to existing gates; no repeated unchanged native campaign.
No XIP/ELF/executable is included in evidence. Virtual FIFO BUSY is reported
as reached/not reached. Touchscreen, radio, physical, Windows and independent
qualification remain separate. New integration is not yet accepted.
