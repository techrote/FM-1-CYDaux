# Population virtual USB paired evaluator (Draft/HOLD)

This evaluator connects the existing C++ CandidateSession to the actual authenticated Python bridge and the pinned fm1-emu USB endpoint. It uses corrected PLATFORM artifact [15556180172](https://github.com/techrote/FM-1-VIBEWARE/actions/runs/46776114193/artifacts/15556180172), validates the archive and both XIP SHA-256 pins, and never rebuilds or flashes FM-1 firmware. The Rust adapter is a host harness, not a new wire protocol.

Linux: use the authorized extracted archive ZIP, clean fm1-emu checkout 736aded65c8e2e9d652cf595fca248734483a877, installed Rust 1.95.0 and cached Cargo dependencies (the PLATFORM evaluator uses these same local crates), Python 3 and g++. Run:

    python tools/population_virtual_usb.py --artifact /path/population-virtual-target.zip --emu /path/fm1-emu --out /new/evidence-directory

The preceding exact CYDaux candidate [3d775164d2a7](https://github.com/techrote/FM-1-CYDaux/commit/3d775164d2a75c1aae848ca25b3910347dae6d44) passed the [actual common-controller virtual USB campaign](https://github.com/techrote/FM-1-CYDaux/actions/runs/46791721120) for both instruments. Its immutable [receipt artifact](https://github.com/techrote/FM-1-CYDaux/actions/runs/46791721120/artifacts/15560498952) contains correlated exchanges and PCM counts, not listenable audio.

This additive evaluator successor retains those assertions and requires new speech after reconnect (a new Herald source/revision or a new Chimeravox phrase), actual audio history and final panic. It writes each ADVANCE interval as unmodified 44.1 kHz stereo signed 16-bit target PCM. The Python harness decodes each WAV and checks sample count, nonzero count, and last 4410 sample values against the existing Rust receipt before recording its SHA-256 in the exchange ledger. No host DSP or audio replacement.

Extract the successful successor artifact into a fresh folder. Read START-HERE.txt; listen to advance-01.wav and advance-04.wav in each instrument folder for initial/reconnected speech excerpts; the other three captures demonstrate panic, expiry and final panic. These are bounded excerpts, not complete phrases. No virtual acceptance for the successor before execution; standalone coverage is inherited only at its exact PLATFORM evidence tier. The native/target and independent gates remain distinct. No registry activation, release or flash.
