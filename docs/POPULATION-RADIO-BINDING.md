# Experimental shared CYD speech radio binding (Draft/HOLD)

One ordinary CYD firmware, with its nine legacy/extended registry profiles unchanged.
The setup portal offers a volatile explicit choice for Chimeravox or Semantic Herald,
with expected emulated or physical endpoint source report. Boot always restores
legacy behavior. No automatic connection, firmware installation, new wire protocol,
or per-instrument image.

The existing radio task uses authenticated Wi-Fi/TCP and neutral sloop metadata.
A candidate-specific bridge must be deliberately started with matching
`--population-candidate chimeravox` or `--population-candidate semantic-herald`
and explicit MIDI input and output. The controller verifies the typed identity,
version, capabilities and declared source before enabling mutations. A source report
is not proof of physical hardware qualification.

After saving setup, select WIFI and CONNECT on the normal Link page. When the
bridge reports ready the shared candidate touchscreen replaces that page. Short
BOOT press/release exits the candidate and retires its socket; a long hold retains
the original calibration function, after transport retirement. To return to
normal profiles choose Legacy in Setup (or reboot). Reconnection is explicit,
with a fresh generation/session and a conservative 1600 ms guard after link closure.
No mutation is replayed. An ambiguous send or timeout retires the connection.
The typed bridge owns its emergency release sequence; the legacy transport tracker
must not inject a conflicting panic. The target lease remains the final fallback.

This is source/target-build qualification only until actual radio hardware and
paired owner acceptance. Native lifecycle tests exercise the same CandidateRadio
binding with recorder sends and typed identity frames; they do not prove Wi-Fi,
FreeRTOS scheduling, USB physical transport, hardware heap/stack or actual audio.
The previously qualified actual simulator route remains separately pinned.
