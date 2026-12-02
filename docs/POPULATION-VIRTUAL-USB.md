# Population virtual USB paired evaluator (staged, not qualified)

This evaluator connects the existing C++ CandidateSession to the actual authenticated Python bridge and the pinned fm1-emu USB endpoint. It uses corrected PLATFORM artifact [15556180172](https://github.com/techrote/FM-1-VIBEWARE/actions/runs/46776114193/artifacts/15556180172), validates the archive and both XIP SHA-256 pins, and never rebuilds or flashes FM-1 firmware. The Rust adapter is a host harness, not a new wire protocol.

Linux: use the authorized extracted archive ZIP, clean fm1-emu checkout 736aded65c8e2e9d652cf595fca248734483a877, installed Rust 1.95.0 and cached Cargo dependencies (the PLATFORM evaluator uses these same local crates), Python 3 and g++. Run:

    python tools/population_virtual_usb.py --artifact /path/population-virtual-target.zip --emu /path/fm1-emu --out /new/evidence-directory

Expected: actual endpoint identity (EmulatedFirmware), both speech admissions, full-width Herald canonical/history, actual applied pitch/owner, nonzero target PCM and panic tail silence, timeout and new authenticated socket. Save the exchanges and stderr. This is an author integration candidate, not a successful execution receipt. No virtual or physical acceptance until executed; standalone coverage is inherited only at its own exact PLATFORM evidence tier. Existing corrective #24 stays separate while its mandatory checks run. No registry activation, release or flash.
