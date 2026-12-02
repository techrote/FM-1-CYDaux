# Native speech route — interactive console evaluator (Draft/HOLD)

This is the actual native common touchscreen controller through authenticated local TCP and the actual emulated FM-1 USB endpoint. It is not a physical radio adapter, registry activation, live audio player or host speech synthesizer.

Build `fm1-simulator` with CMake as usual. Obtain and independently verify the frozen PLATFORM target ZIP ([#58 artifact](https://github.com/techrote/FM-1-VIBEWARE/actions/runs/46776114193/artifacts/15556180172), SHA256 `0d14a439567d3a843f932f763acb190a63a086d3d2dfa9e38b50eca7229986f2`) and the prebuilt host archive ([#98 artifact](https://github.com/techrote/FM-1-VIBEWARE/actions/runs/46799954324/artifacts/15565502064), SHA256 `1f06428a6834d4cf23ad2e844eececaa7a3b900be98a722f95ff39cc746c8fd8`). Verify the extracted executable against its internal manifest. The route accepts that verified executable; it verifies the target ZIP and target XIP internally. Use the matching host OS; this is not a Windows-host qualification claim.

```sh
python tools/population_simulator_route.py --simulator build/fm1-simulator --usb /path/to/verified-host --artifact /path/to/target.zip --profile chimeravox --out evaluation-chimera
```

Use `frame` and open `screen.ppm` to see the actual 320x240 renderer. Coordinates are native pixels; `tap X Y`, `down X Y`, `move X Y`, `up X Y`, `cancel` operate the shared touch surface. `state` exposes provenance and typed observations; `advance 160` produces a target WAV excerpt and advances the virtual clock. Use the on-screen panic control, then advance and inspect the PCM receipt. `drop` retires the current generation; `reconnect` explicitly opens a new authenticated session. No automatic retry. Quit with `quit`. Select `semantic_herald` on a separate invocation for typed event and voice controls. Each invocation requires a new output directory. Command traces and WAVs are evidence, not real-time audio. This console route is a stepping stone to a graphical interactive application; physical and independent new-head gates remain separate.
