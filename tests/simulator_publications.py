"""Observe one simulator topic on an isolated broker during a real application session."""
import asyncio
from contextlib import AsyncExitStack, asynccontextmanager, redirect_stdout
from datetime import datetime
import json
import logging
import traceback

from amqtt.broker import Broker
from amqtt.mqtt.packet import PUBLISH

from check_hevc_decode import json_file
from check_mqtt_receive import ROOT, RecoveryPacketLog, require
from check_robot_module_status import console_service


async def wait_for(predicate):
    async with asyncio.timeout(8):
        while not predicate():
            await asyncio.sleep(.02)


class PublicationLog(RecoveryPacketLog):
    async def on_mqtt_packet_received(self, *, packet, session=None):
        if packet.fixed_header.packet_type != PUBLISH:
            return
        if packet.variable_header.topic_name in self.recordings:
            await super().on_mqtt_packet_received(packet=packet, session=session)

    def _record(self, row, session, packet):
        row["hex"] = packet.payload.data.hex()
        self.recordings[row["topic"]].append(row)

    async def on_mqtt_packet_sent(self, *, packet, session=None):
        pass  # Record the simulator's submissions, independently of broker forwarding.


@asynccontextmanager
async def publication_console(directory, checks, topic, *, additional=None):
    broker = Broker({"listeners": {"default": {"type": "tcp", "bind": "127.0.0.1:0"}},
                     "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True},
                                 f"{__name__}.PublicationLog": {}}})
    log = broker.plugins_manager.get_plugin("PublicationLog")
    log.recordings = {topic: log.packets, **(additional or {})}
    async with AsyncExitStack() as services:
        if additional:
            services.callback(json_file, directory / "concurrent.json", additional)
        services.callback(json_file, directory / "broker.json", log.packets)
        services.callback(json_file, directory / "checks.json", checks)
        await broker.start()
        services.push_async_callback(broker.shutdown)
        port = broker._servers["default"].instance.sockets[0].getsockname()[1]
        url, command, state, app = await services.enter_async_context(console_service(port, include_app=True))
        yield services, url, command, state, app, log.packets


def run_publication_check(acceptance, name, exercise):
    logging.basicConfig(level=logging.ERROR)
    evidence = ROOT / "logs" / (f"check-{name}-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
    evidence.mkdir(parents=True)
    print(f"{acceptance} evidence: {evidence}", flush=True)
    try:
        with (evidence / "service.log").open("w", encoding="utf-8") as service, redirect_stdout(service):
            result = asyncio.run(exercise(evidence))
    except Exception:
        (evidence / "failure.txt").write_text(traceback.format_exc(), encoding="utf-8")
        raise
    json_file(evidence / "summary.json", result)
    print(json.dumps(result))
