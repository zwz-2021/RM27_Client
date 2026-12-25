"""AT-066/062. Competing live checks must leave the UDP port free for its own Qt window."""
import asyncio
from contextlib import ExitStack
from itertools import chain
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from check_udp_receive import exclusive_udp
import live_udp


def prefer(port):
    return patch.object(live_udp, "_candidates", return_value=chain([port], live_udp._candidates()))


def only(port):
    return patch.object(live_udp, "_candidates", return_value=[port])


def other_process(candidate):
    run = subprocess.run([sys.executable, "-B", str(Path(__file__).resolve()), "--seat", str(candidate)],
                         cwd=Path(__file__).resolve().parent, creationflags=subprocess.CREATE_NO_WINDOW,
                         capture_output=True, text=True, timeout=20)
    if run.returncode:
        raise AssertionError(run.stderr)
    return int(run.stdout)


class LiveUdpTest(unittest.TestCase):
    def test_two_seats_and_real_socket_occupancy(self):
        with live_udp.live_udp_port() as first, prefer(first), live_udp.live_udp_port() as second:
            self.assertNotEqual(first, second)
            with exclusive_udp(first), exclusive_udp(second):
                pass
            with patch.object(live_udp, "exclusive_udp", wraps=exclusive_udp) as bind:
                with only(first), self.assertRaises(OSError), live_udp.live_udp_port():
                    self.fail("reused a port before its shutdown check")
                bind.assert_not_called()  # Even a short probe could block the first seat.
        with exclusive_udp(0) as blocker:
            busy = blocker.getsockname()[1]
            with prefer(busy), live_udp.live_udp_port() as free:
                self.assertNotEqual(free, busy)
            with only(busy), self.assertRaises(OSError), live_udp.live_udp_port():
                self.fail("selected an occupied port")

    def test_display_claims_before_qt_bind_and_releases_on_launch_failure(self):
        import check_simulated_video_display as display

        def fail_before_bind(config, title, configuration):
            port = json.loads(config.read_bytes())["video"]["port"]
            # Qt must be able to bind while another live check must skip it.
            with exclusive_udp(port):
                pass
            with only(port), self.assertRaises(OSError), live_udp.live_udp_port():
                self.fail("display left its configured port available to another check")
            raise RuntimeError("window launch failed")

        with TemporaryDirectory() as directory, patch.object(display, "recording"), \
                patch.object(display, "open_window", side_effect=fail_before_bind):
            evidence = Path(directory)
            with self.assertRaisesRegex(RuntimeError, "window launch failed"):
                asyncio.run(display.verify("Release", evidence))
            port = json.loads((evidence / "infantry.json").read_bytes())["video"]["port"]
            with only(port), live_udp.live_udp_port() as reused:
                self.assertEqual(reused, port)

    def test_selfcheck_claims_its_blocker_and_releases_on_launch_failure(self):
        import check_receive_selfcheck as selfcheck

        def fail_with_conflict(config, title, configuration):
            port = json.loads(config.read_bytes())["video"]["port"]
            # The conflict is intentional, but a competing check must not even probe it.
            with self.assertRaises(OSError), exclusive_udp(port):
                self.fail("self-check lost its initial bind conflict")
            with only(port), patch.object(live_udp, "exclusive_udp", wraps=exclusive_udp) as probe:
                with self.assertRaises(OSError), live_udp.live_udp_port():
                    self.fail("competing check selected the blocked port")
                probe.assert_not_called()
            raise RuntimeError("window launch failed")

        with TemporaryDirectory() as directory, patch.object(selfcheck, "make_clip"), \
                patch.object(selfcheck, "dependent_frames"), \
                patch.object(selfcheck, "open_window", side_effect=fail_with_conflict):
            evidence = Path(directory)
            with self.assertRaisesRegex(RuntimeError, "window launch failed"):
                asyncio.run(selfcheck.verify("Release", evidence, 820))
            port = json.loads((evidence / "infantry.json").read_bytes())["video"]["port"]
            with only(port), live_udp.live_udp_port() as reused:
                self.assertEqual(reused, port)

    def test_competing_process_before_qt_bind_and_during_shutdown(self):
        with ExitStack() as services:
            port = services.enter_context(live_udp.live_udp_port())
            self.assertNotEqual(other_process(port), port)
            with exclusive_udp(port):
                pass

            # Reproduce the old race after Qt releases its socket, immediately
            # before the closing probe physically acquires that same port.
            def probe(number):
                self.assertNotEqual(other_process(number), number)
                return exclusive_udp(number)

            with patch.object(live_udp, "exclusive_udp", side_effect=probe) as rebind:
                services.close()
                rebind.assert_called_once_with(port)
        self.assertEqual(other_process(port), port)

    def test_busy_at_shutdown_must_fail_then_allow_reuse(self):
        with ExitStack() as services:
            port = services.enter_context(live_udp.live_udp_port())
            with exclusive_udp(port), self.assertRaises(OSError):
                services.close()
        with only(port), live_udp.live_udp_port() as reused:
            self.assertEqual(reused, port)

    def test_unrelated_socket_error_is_not_retried(self):
        with patch.object(live_udp, "exclusive_udp", side_effect=OSError("probe failed")) as bind:
            with self.assertRaisesRegex(OSError, "probe failed"), live_udp.live_udp_port():
                self.fail("ignored a socket error")
            bind.assert_called_once()

    def test_exception_and_abrupt_process_exit_release_the_lease(self):
        with self.assertRaisesRegex(RuntimeError, "interrupted"), live_udp.live_udp_port() as port:
            raise RuntimeError("interrupted")
        self.assertEqual(other_process(port), port)
        with only(port), live_udp.live_udp_port() as reused:
            self.assertEqual(reused, port)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--seat"]:
        with prefer(int(sys.argv[2])), live_udp.live_udp_port() as chosen:
            print(chosen, flush=True)
            os._exit(0)  # Skip Python cleanup to simulate a lost test runner.
    unittest.main()
