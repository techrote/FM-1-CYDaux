### Ecophon virtual desktop (Linux source-built; Draft/HOLD)

Run `python3 tools/ecophon_tcp_gui.py` from the candidate checkout with the existing console build prerequisites plus Python Tk. Each launch writes a separate session directory under `ecophon-owner-results/gui-takes`. PLAY/HOME are local FM-1 controls; CONNECT enables shared DRY/RAIN interventions. Capture writes actual stereo WAVs; open a selected verified take in the system player. No continuous playback or live telemetry, no physical transport. CI invokes the same widgets against the already-built pinned target and checks receipts, reconnect and HOME silence; component mock results do not establish target execution. RAIN/DRY + 500 ms audition is a correlated edit followed by one capture; no automatic replay. Retain the frozen #54 source and exact #158 target. Standalone idle-autonomy and paired full FIFO pressure are distinct evidence scopes.

### Selectable actual backend in the common Studio launcher (Draft/HOLD)

From a full Linux source checkout with the existing pinned target build prerequisites:

```sh
python3 simulator/run.py --actual-ecophon
```

The ordinary launcher without this switch retains its unchanged native engine path. The actual mode is separate at process startup, not a live hot switch; no native engine is started. It uses the same step-clock console and pinned target, with browser controls for PLAY/HOME, CONNECT/DISCONNECT, DRY/RAIN, and 100/500/1000 ms captures. Each session uses a unique take directory under `ecophon-owner-results/studio-takes`, separate from the reserved CI output tree. WAV bytes are validated and served as immutable captures; the page displays historical application receipts, not live ecological telemetry. It is loopback-only, with fixed commands and one outstanding action; ambiguous command timeout retires the session, never replaying it. Ctrl+C closes the server/target. The 120-action budget preserves the console's 256-line limit. There is no continuous streaming or physical path, and the prebuilt Windows Studio remains native-only.

Local component witness: `python3 tools/ecophon_tcp_studio_check.py` (mock console; actual HTTP/subprocess, not actual FM-1). The existing focused target build additionally invokes `ecophon_tcp_studio_browser.py` with its already-built emulator/XIP, browser buttons, receipt and decoded WAV checks; no second target compilation. The #54 [focused paired run](https://github.com/techrote/FM-1-CYDaux/actions/runs/47507431951) passed actual GUI and Chromium interactions, reconnect, correlated edits and decoded PCM including HOME silence; [QA144 independent scoped acceptance](https://github.com/techrote/FM-1-VIBEWARE/issues/9#issuecomment-7436772248) accepted the scoped virtual/software evidence. The exact frozen PLATFORM #158 binding is `4a3586a805dd0486046ea79458a5de2bae781d24`; do not repin for host-only reconciliation. Physical and release HOLD remain.
