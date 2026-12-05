# Ecophon virtual target owner console (Draft/HOLD)

Opt-in source-built evaluator on scoped independently accepted companion #54 `b33f360886ac7c0c177d7364a229fb6d842ae6a6`, with frozen PLATFORM #158 `4a3586a805dd0486046ea79458a5de2bae781d24`. Existing historical scripted evidence is preserved. No new target or wire code, no physical routing and no installable images.

On Linux with the same Git, Rust/Cargo, C++ and Python prerequisites as the focused qualification run:

```sh
bash tools/ecophon_tcp_target_ci.sh --interactive
```

The existing pinned build recipe builds locally, then accepts explicit commands:
play, connect, rain, dry, status, capture 1000, disconnect, home, quit.
Each capture writes a 44.1 kHz stereo PCM WAV into the unique directory printed above. The default creates a unique `ecophon-owner-results/owner-takes.XXXXXX` directory. An optional second argument selects a new or empty directory (absolute or relative to the caller). Recordings and build receipts are kept together. Owner output cannot be the reserved `ecophon-tcp-results` CI root, its descendants or a directory containing it (including canonical aliases). CI refuses legacy owner markers or symlinks under its result root; use a fresh checkout for CI and retain earlier recordings untouched. An existing nonempty or previously claimed directory is refused; a failed launch retains its directory and marker, so retry with a new directory. Preserve old takes rather than deleting them. This is step-clock audition, not real-time audio streaming or desktop touchscreen delivery. DRY/RAIN use the existing actual shared touch binding, and receipts are emitted after acknowledgement, never on queue admission. Status reports historical application, not live telemetry. No remote panic. Local PLAY/HOME disconnect the companion first. Idle expiry requires an explicit reconnect; no replay. A session is limited to 256 commands and individual captures to 1000 virtual ms.

The #54 [focused paired run](https://github.com/techrote/FM-1-CYDaux/actions/runs/47507431951) passed scripted console and actual virtual cable-retirement witnesses with WAV/receipt checks. [QA144 independent scoped acceptance](https://github.com/techrote/FM-1-VIBEWARE/issues/9#issuecomment-7436772248) accepted the scoped paired evidence: fresh generation, no stale replay, acknowledged DRY and HOME silence. Paired full FIFO BUSY was NOT_REACHED; retain the separate PLATFORM FIFO evidence. This is not physical qualification or complete OTA-transaction fencing. No target binaries are distributed in paired evidence.
