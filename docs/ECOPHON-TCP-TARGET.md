# Ecophon TCP / actual virtual USB qualification (Draft/HOLD)

The independently accepted scoped paired baseline is CYDaux #54 b33f360886ac7c0c177d7364a229fb6d842ae6a6.
Pin frozen PLATFORM #158 `4a3586a805dd0486046ea79458a5de2bae781d24`, tree `92c490c4dcf348e5618a2e3d3d0770742ac3e37a`.
The guarded build applies the three ordered overlays and checks the 61,788-byte XIP SHA-256
`72073996b72a42218c4a169a45b1abfb0f14c8b20648e114af003108f7c5b981` before execution. Retain its engine, C++ pair wrapper and toolchain pins.
No target runtime, registry, physical CLI or wire change.

Rust owns the actual virtual CPU, USB and target clock. Python uses the
existing BridgeServer and an authenticated loopback TCP socket. Outgoing
TCP requests must emerge unchanged before injection into USB; only actual
USB replies may return through the bridge. No optimistic receipt or
synthesized panic. Reconnect guard uses modeled target time. A previously
captured actual ACK is injected at the relay boundary after reconnect:
this tests stale filtering, not actual target delayed-queue/reset timing. The later
actual virtual cable-retirement witness separately proves explicit fresh-session
recovery and a new DRY acknowledgement without stale replay.

Linux: run `bash tools/ecophon_tcp_target_ci.sh`. The focused workflow is
additional to existing gates; no repeated unchanged native campaign.
No XIP/ELF/emulator executable is included in paired evidence. Actual paired TCP/USB,
cable retirement, GUI/Chromium acknowledgement and decoded PCM/HOME silence passed
[focused paired run](https://github.com/techrote/FM-1-CYDaux/actions/runs/47507431951); [mandatory CI](https://github.com/techrote/FM-1-CYDaux/actions/runs/47507431957) also passed. [QA144 independent scoped acceptance](https://github.com/techrote/FM-1-VIBEWARE/issues/9#issuecomment-7436772248) accepted this scope.
Paired full FIFO BUSY was NOT_REACHED; separate PLATFORM FIFO evidence is retained.
Native Windows qualification is not a Windows paired-target run. Physical touchscreen,
radio, release and formal promotion remain HOLD.
