"""AT-048/062. Queued legacy requests cannot act on a later simulator context."""

import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, redirect_stdout
from io import StringIO
from threading import Event
from types import SimpleNamespace
from unittest.mock import patch

from simulator.server.mqtt_publisher import MQTTPublisher
from simulator.server.state_manager import StateManager


class RuneRequestTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(redirect_stdout(StringIO()))
        self.enterContext(patch("simulator.server.mqtt_publisher.mqtt.Client"))
        self.state = StateManager()
        self.pub = MQTTPublisher(self.state)
        self.pub.select_robot(3)
        self.pub.client.is_connected.return_value = True
        self.pub._on_connect(self.pub.client, None, {}, 0)

    def receive(self):
        msg = SimpleNamespace(topic="RuneActivateCommand", payload=b"\x08\x01", retain=False)
        self.pub.client.on_message(self.pub.client, None, msg)

    def readings(self):
        view = self.state.get_state()
        return {key: view[key] for key in ("refereeInfoByTeam", "selectedRuneTeam", "runeScenario")}

    def context(self):
        return dict(expected_round=1, expected_generation=self.readings()["runeScenario"]["generation"])

    @contextmanager
    def queued_request(self):
        # Pause just one callback on its way into the real lock. Other operations
        # can take that lock normally, including select_robot and reconnect.
        lock = self.pub._status_publish_lock
        ready, release, timed_out = Event(), Event(), Event()
        active = self.readings()["runeScenario"]["active"]

        @contextmanager
        def pause_once():
            ready.set()
            if not release.wait(5):
                timed_out.set()
                raise TimeoutError("request held past deadline")
            with lock:
                yield

        with ThreadPoolExecutor(max_workers=1) as worker:
            try:
                with patch.object(self.pub, "_status_publish_lock", pause_once()):
                    callback = worker.submit(self.receive)
                    # An active scenario may reject a request before taking the lock.
                    callback.add_done_callback(lambda _: ready.set())
                    self.assertTrue(ready.wait(5))
                    if not active:
                        self.assertFalse(callback.done(), "request never reached the lock")
                yield
            finally:
                release.set()
            callback.result(timeout=5)
            self.assertFalse(timed_out.is_set(), "callback timed out inside the lock probe")
        self.pub.client.publish.assert_not_called()

    def check_waiting_request(self, change):
        with self.queued_request():
            change()
            expected = self.readings()
        self.assertEqual(self.readings(), expected)

    def test_current_request_starts_only_the_selected_team(self):
        with self.queued_request():
            self.pub.select_robot(3)
        self.assertEqual(self.state.get_rune_status("red")["rune_status"], 2)
        self.assertEqual(self.state.get_rune_status("blue")["rune_status"], 1)
        self.state.reset_activate_rune(team="red")
        self.pub.select_robot(103)
        self.receive()
        self.assertEqual(self.state.get_rune_status("blue")["rune_status"], 2)
        self.assertEqual(self.state.get_rune_status("red")["rune_status"], 1)
        self.pub.client.publish.assert_not_called()

    def test_new_round(self):
        self.check_waiting_request(lambda: self.state.set_round_config(current_round=2))

    def test_round_number_reused(self):
        def change():
            self.state.set_round_config(current_round=2)
            self.state.set_round_config(current_round=1)

        self.check_waiting_request(change)

    def test_exit_scenario_preserves_manual_progress(self):
        self.state.activate_rune(2, "red")
        self.state.set_rune_metrics(4, "7.25", "red")
        before = self.readings()["refereeInfoByTeam"]
        self.state.begin_rune_scenario(**self.context())
        self.check_waiting_request(lambda: self.state.end_rune_scenario(**self.context()))
        self.assertEqual(self.readings()["refereeInfoByTeam"], before)

    def test_scenario_intervened_in_same_round(self):
        def change():
            self.state.begin_rune_scenario(**self.context())
            self.state.end_rune_scenario(**self.context())

        self.check_waiting_request(change)

    def make_pending(self, team):
        def refuse_activation(event, param):
            if event == 4:
                raise ValueError("refused")

        self.state.activate_rune(2, team)
        with self.assertRaisesRegex(ValueError, "refused"):
            self.state.finish_activate_rune(2, team, arms=10, rings="9.6", publish=refuse_activation)
        self.assertTrue(self.readings()["refereeInfoByTeam"][team]["result_pending"])

    def test_retry_completed_before_waiting_request(self):
        self.make_pending("red")
        events = []
        self.check_waiting_request(lambda: self.state.finish_activate_rune(
            2, "red", arms=10, rings="9.6", publish=lambda *event: events.append(event)))
        self.assertEqual(events, [(4, "2")])
        self.assertEqual(self.state.get_rune_status("red")["rune_status"], 3)

    def test_manual_progress_updated_before_waiting_request(self):
        self.state.activate_rune(2, "red")
        self.check_waiting_request(lambda: self.state.set_rune_metrics(4, "7.25", "red"))

    def test_manual_reset_before_waiting_request(self):
        self.make_pending("red")
        self.check_waiting_request(lambda: self.state.reset_activate_rune(team="red"))

    def test_other_team_edit_does_not_invalidate_request(self):
        self.make_pending("blue")
        with self.queued_request():
            self.state.finish_activate_rune(2, "blue", arms=10, rings="9.6", publish=lambda *args: None)
        self.assertEqual(self.state.get_rune_status("red")["rune_status"], 2)
        self.assertEqual(self.state.get_rune_status("blue")["rune_status"], 3)

    def test_changed_seat(self):
        self.check_waiting_request(lambda: self.pub.select_robot(103))

    def test_same_team_different_seat(self):
        self.check_waiting_request(lambda: self.pub.select_robot(4))

    def test_returned_to_original_seat(self):
        def change():
            self.pub.select_robot(103)
            self.pub.select_robot(3)

        self.check_waiting_request(change)

    def test_reconnect_reuses_client(self):
        def reconnect():
            self.pub._on_disconnect(self.pub.client, None, 1)
            self.pub._on_connect(self.pub.client, None, {}, 0)

        self.check_waiting_request(reconnect)

    def test_stop(self):
        self.check_waiting_request(self.pub.stop)


if __name__ == "__main__":
    unittest.main()
