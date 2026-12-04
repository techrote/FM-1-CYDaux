# Ecophon virtual target owner console (Draft/HOLD)

Opt-in source-built evaluator based on exact companion #50 add9d317e2915add6aff207c67de313266bd5576 and PLATFORM #154 14e0b11c6cf91576aee0640a085910a0aa69e903. Existing qualified #50 scripted witness remains unchanged in behavior. No new target or wire code, no physical routing and no installable images.

On Linux with the same Git, Rust/Cargo, C++ and Python prerequisites as the focused qualification run:

```sh
bash tools/ecophon_tcp_target_ci.sh --interactive
```

The existing pinned build recipe builds locally, then accepts explicit commands:
play, connect, rain, dry, status, capture 1000, disconnect, home, quit.
Each capture writes a 44.1 kHz stereo PCM WAV into ecophon-tcp-results/owner-takes. Copy the takes elsewhere before another session. This is step-clock audition, not real-time audio streaming or desktop touchscreen delivery. DRY/RAIN use the existing actual shared touch binding, and receipts are emitted after acknowledgement, never on queue admission. Status reports historical application, not live telemetry. No remote panic. Local PLAY/HOME disconnect the companion first. Idle expiry requires an explicit reconnect; no replay. A session is limited to 256 commands and individual captures to 1000 virtual ms.

The focused hosted job executes the previous witness and an additional scripted console session with WAV/receipt checks. A green build is not independent or physical qualification. Full virtual FIFO BUSY remains a separate PLATFORM/QA gate, as does the newer target reset-generation work. No binaries are distributed in the evidence.
