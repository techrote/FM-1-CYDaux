"""Exercise the real input loop with an observable route double, not target QA."""
from contextlib import redirect_stdout
import io
from pathlib import Path
import unittest
from unittest.mock import patch

from population_simulator_route import run_interactive
import population_simulator_route as supervisor


class Route:
    def __init__(self):
        self.sock = None
        self.lease_wait = None
        self.out = Path("directory with spaces")
        self.calls = []

    def connect(self, session):
        if self.sock is not None:
            raise RuntimeError("fresh session required")
        self.calls.append(("connect", session))
        self.sock = object()
        return {"ready": True}

    def retire(self):
        self.calls.append(("retire",))
        self.sock = None

    def advance(self, ms):
        if not 1 <= ms <= 2000:
            raise RuntimeError("invalid advance")
        self.calls.append(("advance", ms))
        return {"time_ms": ms}

    def command(self, line):
        self.calls.append(("command", line))
        if line.startswith(("tap ", "down ", "move ", "up ")):
            parts = line.split()
            if len(parts) != 3 or any(not s.isascii() or not s.isdecimal() for s in parts[1:]):
                raise RuntimeError("invalid touch")
            if int(parts[1]) > 319 or int(parts[2]) > 239:
                raise RuntimeError("invalid touch")
        if line.startswith(("state ", "cancel ")):
            raise RuntimeError("unexpected arguments")
        return {"ok": True}

    def drain(self):
        self.calls.append(("drain",))
        return {"ok": True}


class InteractiveTests(unittest.TestCase):
    def run_commands(self, lines, route=None):
        route = route if route is not None else Route()
        stream = io.StringIO()
        with patch("builtins.input", side_effect=lines + [EOFError()]), redirect_stdout(stream):
            run_interactive(route)
        return route.calls, stream.getvalue()

    def test_invalid_commands_do_not_mutate_or_end_session(self):
        invalid = ["advance", "advance nope", "advance 1 extra", "advance 0",
                   "advance 2001", "advance -1", "advance +1", "advance 1.5",
                   "advance 1_0", "advance ١", "advance " + "9" * 5000,
                   "tap 50+220", "tap 50 220 extra", "down +1 2", "move 320 0",
                   "up 1 240", "tap 0 -1", "tap ٠ 2", "state extra", "cancel extra",
                   "drop extra", "reconnect extra", "quit extra", "frame extra",
                   "reconnect"]
        for command in invalid:
            with self.subTest(command=command[:50]):
                calls, output = self.run_commands([command, "advance 10", "state", "quit"])
                self.assertEqual(calls, [("connect", 71), ("advance", 10), ("drain",),
                                         ("command", "state"), ("drain",)])
                self.assertNotIn("Unknown command", output)

    def test_valid_commands_and_disconnected_advance(self):
        calls, _ = self.run_commands(["advance\t0001", "tap 00319 00239", "down 0 0",
                                     "move 100 20", "up 0 0", "cancel", "frame", "drop",
                                     "advance 2000", "state", "reconnect", "state", "quit"])
        expected = [("connect", 71), ("advance", 1), ("drain",)]
        for command in ("tap 319 239", "down 0 0", "move 100 20", "up 0 0", "cancel"):
            expected += [("command", command), ("drain",)]
        expected += [("command", "frame " + str(Path("directory with spaces") / "screen.ppm")),
                     ("retire",), ("advance", 2000), ("command", "state"),
                     ("connect", 72), ("command", "state"), ("drain",)]
        self.assertEqual(calls, expected)

    def test_blank_input_eof_and_unknown(self):
        calls, output = self.run_commands(["", "  ", "unexpected"])
        self.assertEqual(calls, [("connect", 71)])
        self.assertIn("Unknown command", output)

    def test_entrypoint_selects_existing_profile_and_runs_loop(self):
        for profile in ("chimeravox", "semantic_herald"):
            route = Route()
            route_context = unittest.mock.MagicMock()
            route_context.__enter__.return_value = route
            argv = ["route", "--simulator", "sim", "--usb", "usb", "--artifact", "pin.zip",
                    "--profile", profile, "--out", "output dir"]
            with self.subTest(profile=profile), patch("sys.argv", argv), \
                    patch.object(supervisor.witness, "IMAGES", {profile: "pin"}, create=True), \
                    patch.object(supervisor.witness, "extract", return_value={profile: Path("image")}, create=True), \
                    patch.object(supervisor, "SimulatorRoute", return_value=route_context) as factory, \
                    patch("builtins.input", side_effect=["advance nope", "state", "quit"]), \
                    redirect_stdout(io.StringIO()):
                supervisor.main()
                self.assertEqual(factory.call_args.args[2:], (Path("image"), profile, Path("output dir")))
                self.assertEqual(route.calls, [("connect", 71), ("command", "state"), ("drain",)])
                route_context.__exit__.assert_called_once_with(None, None, None)

    def test_real_route_failure_is_not_swallowed(self):
        route = Route()
        with patch.object(route, "advance", side_effect=RuntimeError("target unavailable")):
            with self.assertRaisesRegex(RuntimeError, "target unavailable"):
                self.run_commands(["advance 1", "state"], route)
        self.assertEqual(route.calls, [("connect", 71)])


if __name__ == "__main__":
    unittest.main()
