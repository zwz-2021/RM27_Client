"""AT-066/062. Competing live checks must leave the UDP port free for its own Qt window."""
import asyncio
from contextlib import ExitStack, asynccontextmanager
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

    def test_decode_reserves_the_legacy_profile_port_and_releases_on_launch_failure(self):
        import check_simulated_video_decode as decode

        def fail_before_bind(config, title, configuration, *, trace_video):
            self.assertTrue(trace_video)
            profile = json.loads(config.read_bytes())
            self.assertNotIn("seat", profile)
            port = profile["video"]["port"]
            # The unselected seat has no UDP socket. Its future port still belongs to this check.
            with exclusive_udp(port):
                pass
            self.assertNotEqual(other_process(port), port, "competing check took the decode port")
            raise RuntimeError("decode launch interrupted")

        def recording(folder, name, levels, u, v):
            return folder / name, [(name, level) for level in levels]

        with TemporaryDirectory() as directory, patch.object(decode, "make_recording", side_effect=recording), \
                patch.object(decode, "open_window", side_effect=fail_before_bind):
            evidence = Path(directory)
            with self.assertRaisesRegex(RuntimeError, "decode launch interrupted"):
                asyncio.run(decode.verify("Release", evidence))
            port = json.loads((evidence / "simulation.json").read_bytes())["video"]["port"]
            self.assertEqual(other_process(port), port)

    def test_decode_checks_both_bound_ports_and_final_stops(self):
        from check_simulated_video_decode import check_receiver_port

        bound = {"event": "video.bound", "detail": "已绑定 127.0.0.1:54321 · 系统 UDP 接收缓冲 2097152 字节"}
        stopped = {"event": "video.stopped"}
        normal = [bound, stopped] * 2
        check_receiver_port([{"event": "client.start"}, *normal, {"event": "client.stop"}], 54321)
        for rows in (normal[:-1], normal[2:], normal + [bound, stopped],
                     [*normal[:2], {"event": "video.bind_failed"}, *normal[2:]],
                     [dict(bound, detail="已绑定 127.0.0.2:54321"), *normal[1:]],
                     [*normal[:2], dict(bound, detail="已绑定 127.0.0.1:54322"), stopped]):
            with self.subTest(rows=rows), self.assertRaises(AssertionError):
                check_receiver_port(rows, 54321)
        with self.assertRaises(AssertionError):
            check_receiver_port(normal, 5432)  # prefix match must not pass

    def test_loss_claims_both_ports_and_failure_releases_both(self):
        import check_simulated_video_loss as loss

        @asynccontextmanager
        async def console(_):
            yield 0, None  # Exit before Qt launch, no need for a web server.

        with live_udp.live_udp_port() as receive, live_udp.live_udp_port() as sender:
            pass

        def fail_before_bind(config, title, configuration):
            configured = json.loads(config.read_bytes())["video"]["port"]
            self.assertNotEqual(other_process(configured), configured, "competing check took the loss port")
            self.assertEqual(configured, receive)
            with exclusive_udp(receive), exclusive_udp(sender):
                pass
            self.assertNotEqual(other_process(sender), sender, "competing check took the sender port")
            raise RuntimeError("loss launch interrupted")

        with TemporaryDirectory() as directory, patch.object(loss, "make_clip", return_value=[]), \
                patch.object(loss, "simulator_console", console), \
                patch.object(live_udp, "_candidates", return_value=[receive, sender]), \
                patch.object(loss, "open_window", side_effect=fail_before_bind):
            with self.assertRaisesRegex(RuntimeError, "loss launch interrupted"):
                asyncio.run(loss.verify("Release", Path(directory), "missing-start"))
            with live_udp.live_udp_port() as first, live_udp.live_udp_port() as second:
                self.assertEqual((first, second), (receive, sender))

    def test_loss_without_a_sender_port_releases_the_receiver_before_starting_services(self):
        import check_simulated_video_loss as loss

        with live_udp.live_udp_port() as port:
            pass
        with TemporaryDirectory() as directory, patch.object(loss, "make_clip", return_value=[]), \
                only(port), patch.object(loss, "Broker") as broker:
            with self.assertRaisesRegex(OSError, "No available UDP video port"):
                asyncio.run(loss.verify("Debug", Path(directory), "reverse-first-frame"))
            broker.return_value.start.assert_not_called()
            with live_udp.live_udp_port() as reused:
                self.assertEqual(reused, port)

    def test_udp_receive_claims_through_broker_stop_and_releases_on_failure(self):
        import check_udp_receive as udp

        class InterruptedWindow:
            async def observe(window, step, **_):
                if step == "MQTT disconnected":
                    # The first blocker and Broker have both closed. Qt hasn't
                    # bound in this test and the last sender hasn't started yet.
                    with exclusive_udp(receive), exclusive_udp(assembly):
                        pass
                    for port in ports:
                        self.assertNotEqual(other_process(port), port)
                    raise RuntimeError("offline session interrupted")

            async def action(window, name):
                pass

        @asynccontextmanager
        async def interrupt(config, title, configuration):
            port = json.loads(config.read_bytes())["video"]["port"]
            with self.assertRaises(OSError), exclusive_udp(port):
                self.fail("lost the deliberate UDP conflict")
            with only(port), patch.object(live_udp, "exclusive_udp", wraps=exclusive_udp) as probe:
                with self.assertRaises(OSError), live_udp.live_udp_port():
                    self.fail("another check reused the UDP port")
                probe.assert_not_called()
            self.assertEqual(port, receive)
            if at_launch:
                raise RuntimeError("launch interrupted")
            yield InterruptedWindow()

        for at_launch in (True, False):
            with ExitStack() as stack:
                ports = [stack.enter_context(live_udp.live_udp_port()) for _ in range(3)]
                receive, _, assembly = ports
            with self.subTest(at_launch=at_launch), TemporaryDirectory() as directory, \
                    patch.object(udp.Broker, "internal_message_broadcast"), patch.object(udp, "subprocess"), \
                    patch.object(udp, "open_window", interrupt), \
                    patch.object(live_udp, "_candidates", return_value=ports):
                expected = "launch interrupted" if at_launch else "offline session interrupted"
                with self.assertRaisesRegex(RuntimeError, expected):
                    asyncio.run(udp.verify("Release", Path(directory)))
                with ExitStack() as stack:
                    self.assertEqual([stack.enter_context(live_udp.live_udp_port()) for _ in ports], ports)

    def test_snapshot_keeps_its_bind_conflict_and_claims_both_ports_until_cleanup(self):
        import check_link_snapshot as snapshot

        with live_udp.live_udp_port() as receive, live_udp.live_udp_port() as sender:
            pass

        def interrupt(config, title, configuration):
            port = json.loads(config.read_bytes())["video"]["port"]
            with self.assertRaises(OSError), exclusive_udp(port):
                self.fail("snapshot lost the deliberate startup conflict")
            with only(port), patch.object(live_udp, "exclusive_udp", wraps=exclusive_udp) as probe:
                with self.assertRaises(OSError), live_udp.live_udp_port():
                    self.fail("another check reused the snapshot port")
                probe.assert_not_called()
            self.assertEqual(port, receive)
            with exclusive_udp(sender):
                pass
            self.assertNotEqual(other_process(sender), sender)
            raise RuntimeError("snapshot launch interrupted")

        with TemporaryDirectory() as directory, patch.object(snapshot, "make_clip", return_value=[]), \
                patch.object(live_udp, "_candidates", return_value=[receive, sender]), \
                patch.object(snapshot, "open_window", side_effect=interrupt):
            with self.assertRaisesRegex(RuntimeError, "snapshot launch interrupted"):
                asyncio.run(snapshot.verify("Release", Path(directory)))
            with live_udp.live_udp_port() as first, live_udp.live_udp_port() as second:
                self.assertEqual((first, second), (receive, sender))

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
