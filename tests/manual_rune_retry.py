"""Run a loopback simulator for the AT-025 large-rune retry hand tests."""
import argparse
import asyncio
from tempfile import TemporaryDirectory
from pathlib import Path

from amqtt.broker import Broker

from check_hevc_decode import ROOT, json_file
from check_robot_module_status import console_service
from check_rune_retry import rune_failure_injection
from check_udp_receive import exclusive_udp


async def main(fail_at):
    event_id, event_name = (3, "大机关成绩") if fail_at == "score" else (4, "大机关激活通知")
    broker = Broker({"listeners": {"default": {"type": "tcp", "bind": "127.0.0.1:0"}},
                     "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True}}})
    await broker.start()
    try:
        mqtt_port = broker._servers["default"].instance.sockets[0].getsockname()[1]
        async with console_service(mqtt_port) as (url, command, _):
            await command("set_current_robot", robot_id=3)
            with exclusive_udp(0) as reservation:
                video_port = reservation.getsockname()[1]
            (ROOT / "logs").mkdir(exist_ok=True)
            with TemporaryDirectory(prefix="manual-rune-", dir=ROOT / "logs") as directory, rune_failure_injection() as failure:
                config = Path(directory) / "infantry.json"
                json_file(config, {"mode": "simulation", "seat": "infantry",
                                   "mqtt": {"host": "127.0.0.1", "port": mqtt_port, "robotId": 3},
                                   "video": {"bindAddress": "127.0.0.1", "port": video_port}})
                failure.arm(event_id)
                print(f"模拟器网页 {url}\n请在项目根目录的另一个 PowerShell 运行下行命令。", flush=True)
                print(r".\scripts\run.ps1 -Configuration Release -ConfigFile " + str(config.relative_to(ROOT)), flush=True)
                print(f"已设置一次故障。下一次提交{event_name}（事件 {event_id}）时会失败。", flush=True)
                while True:
                    try:
                        action = await asyncio.to_thread(input, "输入 r 并回车可再设置一次故障，直接回车结束手测。\n")
                    except EOFError:
                        break
                    if not action.strip():
                        break
                    if action.strip().lower() == "r":
                        failure.arm(event_id)
                        print(f"已设置下一次{event_name}提交失败（事件 {event_id}）。", flush=True)
    finally:
        await broker.shutdown()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fail-at", choices=("score", "activation"), default="activation",
                        help="score 拒绝成绩（事件 3），activation 拒绝激活通知（事件 4，默认）")
    asyncio.run(main(parser.parse_args().fail_at))
