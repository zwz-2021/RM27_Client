"""AT-080: receive self-check through normal Qt, isolated MQTT and real simulator inputs.

The oracle reads the labels the operator sees. Module bytes are checked against
literal field tags; video is sent through the existing real UDP sender.
"""
from __future__ import annotations

import argparse
import asyncio
from contextlib import AsyncExitStack
from datetime import datetime
import logging
import shutil
import sys
import time
import traceback
import uuid

from amqtt.broker import Broker

from check_hevc_decode import json_file
from check_mqtt_receive import ROOT, INFANTRY_TOPICS, require
from check_robot_module_status import FIELDS, INFANTRY, console_service, literal, wire_match
from check_simulated_video_display import BLUE, EMPTY, RED, expect_pixels
from check_simulated_video_loss import sending
from check_udp_receive import exclusive_udp, open_window
from live_udp import live_udp_port
from simulator.tools.video_loss_demo import dependent_frames, make_clip, send_clip


UNVERIFIED = ('controller', 'authorization', 'physical_installation', 'official_video', 'field_conditions')


def module_patterns(state):
    return {'selfcheck_module_' + field: ('不适用' if field not in INFANTRY else state)
            for field in FIELDS}


def incomplete_packets(sender, port):
    # Independent big-endian sample: frame 16384, fragment 0, two-byte frame,
    # but only one byte is ever supplied. Valid UDP must not imply a whole frame.
    for _ in range(150):
        sender.sendto(bytes.fromhex('40 00 00 00 00 00 00 02 41'), ('127.0.0.1', port))
        time.sleep(.02)


async def verify(configuration, evidence, window_width):
    red, blue = await asyncio.to_thread(make_clip, 'red'), await asyncio.to_thread(make_clip, 'blue')
    ordinary = dependent_frames(blue)
    broker = Broker({'listeners': {'default': {'type': 'tcp', 'bind': '127.0.0.1:0'}},
        'plugins': {'amqtt.plugins.authentication.AnonymousAuthPlugin': {'allow_anonymous': True},
                    'check_mqtt_receive.RecoveryPacketLog': {}}})
    observations, captures = [], []
    connections = 0
    async with AsyncExitStack() as services:
        await broker.start()
        services.push_async_callback(broker.shutdown)
        mqtt_port = broker._servers['default'].instance.sockets[0].getsockname()[1]
        packets = broker.plugins_manager.get_plugin('RecoveryPacketLog').packets
        # Releasing the intentional conflict must not give the port to another check.
        udp_port = services.enter_context(live_udp_port())
        blocker = services.enter_context(exclusive_udp(udp_port))
        title = 'RM27 receive self-check ' + uuid.uuid4().hex
        config = evidence / 'infantry.json'
        json_file(config, {'mode': 'simulation', 'seat': 'infantry',
            'window': {'title': title, 'width': window_width, 'height': 900},
            'mqtt': {'host': '127.0.0.1', 'port': mqtt_port, 'robotId': 3},
            'video': {'bindAddress': '127.0.0.1', 'port': udp_port}})
        async with open_window(config, title, configuration) as window:
            async def check(description, **patterns):
                # External conditions must never become automatically verified.
                view = await window.observe(description,
                    **{'selfcheck_' + name: '未验证' for name in UNVERIFIED}, **patterns)
                observations.append(description)
                return view

            async def capture(name):
                await window.action('captureDiagnostics')
                shutil.copyfile(evidence / 'udp-silence.png', evidence / (name + '.png'))

            connections += 1
            await window.observe('connected before simulator starts', connectionValue='^订阅就绪$')
            await window.action('diagnosticsTab')
            await check('subscription acknowledgement does not imply received identity or modules',
                selfcheck_mqtt='就绪', selfcheck_identity='未收到', selfcheck_modules='未收到',
                selfcheck_udp='异常.*绑定', selfcheck_assembly='异常', selfcheck_decode='异常')
            await capture('selfcheck-no-data-port-conflict')

            # Reopen after releasing only this test's socket; no user listener is touched.
            await window.action('overviewTab')
            await window.action('stopButton')
            blocker.close()
            await window.action('startButton')
            connections += 1
            await window.observe('new receive session binds video', connectionValue='^订阅就绪$')
            await window.action('diagnosticsTab')
            await check('bound UDP socket still awaits its first valid packet',
                selfcheck_identity='未收到', selfcheck_modules='未收到',
                selfcheck_udp='未收到', selfcheck_assembly='未收到', selfcheck_decode='未收到')

            _, command, state = await services.enter_async_context(console_service(mqtt_port))
            await command('set_robot_module_publishing', enabled=False)
            await command('set_current_robot', robot_id=3)
            await check('matching simulator identity without a module sample',
                selfcheck_identity='就绪', selfcheck_modules='未收到', **module_patterns('未收到'))
            await command('send_robot_module_status', **dict.fromkeys(FIELDS))
            await command('set_robot_module_publishing', enabled=True)
            await check('present optional message with all module fields absent',
                selfcheck_modules='未收到', **module_patterns('未收到'))

            for value, expected in ((0, '异常.*离线'), (2, '异常.*安装不规范'), (1, '就绪.*在线')):
                values = dict.fromkeys(FIELDS, value)
                values['modular_42mm'] = 1
                since = len(packets)
                await command('send_robot_module_status', **values)
                await check(f'module value {value} and infantry applicability',
                    selfcheck_modules='就绪' if value == 1 else '异常', **module_patterns(expected))
                await wire_match(packets, 3, literal(values), since)
            await capture('selfcheck-modules-ready-video-missing')

            mixed = dict(values, power_manager=0, rfid=2, armor=None)
            await command('send_robot_module_status', **mixed)
            await check('independent missing and fault reasons are retained',
                selfcheck_modules='异常', selfcheck_module_power_manager='异常.*离线',
                selfcheck_module_rfid='异常.*安装不规范', selfcheck_module_armor='未收到',
                selfcheck_module_video_transmission='就绪', selfcheck_module_big_shooter='不适用',
                selfcheck_module_modular_42mm='不适用')
            await capture('selfcheck-mixed-module-reasons')
            await command('send_robot_module_status', **values)
            await check('all applicable module values recover', selfcheck_modules='就绪')
            await command('set_robot_module_publishing', enabled=False)
            await check('stopping only the module topic expires previous ready values',
                selfcheck_mqtt='就绪', selfcheck_identity='就绪', selfcheck_modules='过期',
                **module_patterns('过期'))
            current = await state()
            await command('set_basic_robot_values', robot_index=current['robotIds'].index(3), health=321)
            await window.action('overviewTab')
            await window.observe('MQTT health continues while modules expire', healthValue='^321$')
            await window.action('diagnosticsTab')
            await command('set_robot_module_publishing', enabled=True)
            await check('module topic resumes', selfcheck_modules='就绪', **module_patterns('就绪'))

            await command('set_current_robot', robot_id=103)
            await check('wrong robot cannot keep local module readiness',
                selfcheck_identity='异常', selfcheck_modules='未收到|异常')
            await command('set_current_robot', robot_id=3)
            await check('matching identity allows fresh module readiness',
                selfcheck_identity='就绪', selfcheck_modules='就绪')

            with live_udp_port() as sender_port, exclusive_udp(sender_port) as sender:
                source = rf'来源 127\.0\.0\.1:{sender_port}\b'
                async with sending(incomplete_packets, sender, udp_port):
                    await check('valid incomplete packets do not imply complete frames',
                        udpHeaderLabel=source,
                        selfcheck_udp='就绪', selfcheck_assembly='未收到.*尚无完整帧',
                        selfcheck_decode='未收到')
                # Complete encoded frames without parameter sets/IDR isolate the decoder layer.
                async with sending(send_clip, sender, udp_port, 0, ordinary, 5):
                    await check('valid packets and complete frames do not imply decodable video',
                        udpLastFrameLabel=source,
                        selfcheck_udp='就绪', selfcheck_assembly='就绪', selfcheck_decode='未收到.*可解码起点')
                    await capture('selfcheck-waiting-decodable-frame')
                first_id = len(ordinary) * 5
                async with sending(send_clip, sender, udp_port, first_id, red, 7):
                    await check('new parameter sets and keyframe recover the complete local chain',
                        udpLastFrameLabel=source,
                        selfcheck_udp='就绪', selfcheck_assembly='就绪', selfcheck_decode='就绪',
                        selfcheck_modules='就绪',
                        selfcheck_delivery='就绪.*交付新帧',
                        selfCheckSummary='就绪 16 项 · 待处理 0 项 · 不适用 2 项 · 未验证 5 项.*不代表比赛合格')
                    await capture('selfcheck-local-ready')
                    await window.action('overviewTab')
                    await window.observe('actual red frame is playing', videoPreviewStatus='^正在播放$')
                    captures.append(await expect_pixels(window, 'selfcheck-red', [[RED] * 4]))
                await window.observe('video becomes stale after sender stops', videoPreviewStatus='^画面已过期$')
                await window.action('diagnosticsTab')
                await check('last successful cumulative video counters do not preserve readiness',
                    selfcheck_udp='过期', selfcheck_assembly='过期', selfcheck_decode='过期',
                    selfcheck_mqtt='就绪', selfcheck_modules='就绪')
                await command('set_basic_robot_values', robot_index=current['robotIds'].index(3), health=322)
                await window.action('overviewTab')
                await window.observe('MQTT updates independently during stale video', healthValue='^322$')
                first_id += len(red) * 7
                async with sending(send_clip, sender, udp_port, first_id, blue, 7):
                    await window.observe('blue video recovers in the same session', videoPreviewStatus='^正在播放$')
                    captures.append(await expect_pixels(window, 'selfcheck-blue', [[BLUE] * 4]))
                    await window.action('diagnosticsTab')
                    await check('all local receive layers recover with fresh blue frames',
                        udpLastFrameLabel=source,
                        selfcheck_udp='就绪', selfcheck_assembly='就绪', selfcheck_decode='就绪')
                    await window.action('overviewTab')
                    await window.action('stopButton')
                    await window.observe('stop while video arrives clears the picture',
                        connectionValue='^已停止$', videoPreviewStatus='^已停止$')
                    captures.append(await expect_pixels(window, 'selfcheck-stopped', [EMPTY], tolerance=5))
                    await window.action('diagnosticsTab')
                    await check('stopped session never retains ready rows',
                        **{'selfcheck_' + name: '已停止' for name in
                           ('mqtt', 'identity', 'modules', 'udp', 'assembly', 'decode')})
                with exclusive_udp(udp_port):
                    pass
                await command('set_robot_module_publishing', enabled=False)
                await window.action('overviewTab')
                await window.action('startButton')
                connections += 1
                await window.observe('reopened subscriptions', connectionValue='^订阅就绪$')
                await window.action('diagnosticsTab')
                await check('reopen waits for new module and video samples',
                    selfcheck_identity='就绪', selfcheck_modules='未收到', selfcheck_udp='未收到',
                    selfcheck_assembly='未收到', selfcheck_decode='未收到')
                await command('set_robot_module_publishing', enabled=True)
                await check('new module sample accepted after reopen', selfcheck_modules='就绪')

    json_file(evidence / 'broker-packets.json', packets)
    clients = [row for row in packets if row.get('clientId') == '3']
    subscriptions = [tuple(pair) for row in clients if row['kind'] == 'subscribe' for pair in row['topics']]
    require(sorted(subscriptions) == sorted([(topic, 1) for topic in INFANTRY_TOPICS] * connections),
            'Expected the complete QoS 1 subscription set in each receive session')
    require(not any(row['kind'] == 'client-publish' for row in clients), 'Read-only client published business data')
    return {'checks': observations, 'captures': captures, 'connections': connections,
            'clientBusinessPublishes': 0, 'moduleWireOracle': 'literal field tags from communication PDF63-64',
            'releasedUdpPort': udp_port, 'releasedSenderPort': sender_port,
            'resourcesClosed': True, 'scope': 'local simulator/AMQTT and normal Qt; official hardware not verified'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--configuration', choices=('Debug', 'Release'), default='Debug')
    parser.add_argument('--window-width', type=int, default=1160, help='Use 820 to exercise the one-column layout')
    args = parser.parse_args()
    if not 640 <= args.window_width <= 7680:
        parser.error('--window-width must be between 640 and 7680')
    directory = ROOT / 'logs' / datetime.now().strftime('check-receive-selfcheck-%Y%m%d-%H%M%S-%f')
    directory.mkdir(parents=True)
    print(f'Self-check evidence: {directory}', flush=True)
    logging.basicConfig(level=logging.ERROR)
    result = {'passed': False, 'configuration': args.configuration, 'entry': 'scripts/run.ps1',
              'windowWidth': args.window_width}
    try:
        result.update(asyncio.run(verify(args.configuration, directory, args.window_width)))
        result['passed'] = True
        print('PASS: receive self-check, module wire, video layers, lifecycle and zero business publish.')
    except Exception:
        result['error'] = traceback.format_exc()
        print(result['error'], file=sys.stderr)
    json_file(directory / 'summary.json', result)
    raise SystemExit(0 if result['passed'] else 1)
