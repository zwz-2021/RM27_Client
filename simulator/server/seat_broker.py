"""单个本机 MQTT 入口。每个 clientID 由独立 Broker 分发原始 Topic 和 Protobuf。"""

from __future__ import annotations

import asyncio
from contextlib import suppress
from uuid import uuid4

from amqtt.adapters import StreamReaderAdapter, StreamWriterAdapter
from amqtt.broker import Broker
from amqtt.contexts import Action
from amqtt.errors import AMQTTError
from amqtt.mqtt.connect import ConnectPacket

from .client_topics import client_reports, client_requests
from .roster import CLIENT_IDS


CONNECT_LIMIT_BYTES = 4096
CONNECT_TIMEOUT_SECONDS = 4
CLIENT_BY_NAME = {str(number): number for number in CLIENT_IDS}
REFUSE_ID = b"\x20\x02\x00\x02"
REFUSE_UNAVAILABLE = b"\x20\x02\x00\x03"


class ConnectReader(StreamReaderAdapter):
    """只预读 CONNECT。把原字节交给 AMQTT，后续报文直接走同一条连接。"""

    def __init__(self, reader):
        super().__init__(reader)
        self._first = bytearray()
        self._replaying = False

    async def read(self, n=-1):
        if not self._replaying:
            if n < 0 or n + len(self._first) > CONNECT_LIMIT_BYTES:
                raise ValueError("CONNECT 过长")
            data = await super().read(n)
            self._first.extend(data)
            return data
        if not self._first:
            return await super().read(n)
        if n < 0 or n > len(self._first):
            raise ValueError("CONNECT 边界不一致")
        data = bytes(self._first[:n])
        del self._first[:n]
        return data

    async def identify(self):
        packet = await ConnectPacket.from_stream(self)
        self._replaying = True
        if not self._first or self._first[0] != 0x10 or len(self._first) != packet.bytes_length:
            raise ValueError("需要 MQTT CONNECT")
        if packet.will_flag or not packet.clean_session_flag:
            raise ValueError("RM27 测试连接须使用清洁会话且不带遗嘱消息")
        return packet.client_id or ""


class SeatBroker(Broker):
    """本机回环发布器使用系统分配的端口，外部客户端只通过测试入口接入。"""

    def __init__(self, robot_id):
        super().__init__({
            "listeners": {"default": {"type": "tcp", "bind": "127.0.0.1:0"}},
            "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True}},
        })
        self.robot_id = robot_id
        self.writer = None
        # 断开重连会刷新收发记录，但拒订和持续断线必须保留到显式恢复。
        self.fault_revision = uuid4().hex
        self.rejected = ""
        self.offline = False
        self.blocked = 0
        self.publications = 0

    @property
    def port(self):
        return self._servers["default"].instance.sockets[0].getsockname()[1]

    async def _topic_filtering(self, session, topic, action):
        if session.client_id == str(self.robot_id):
            if action == Action.SUBSCRIBE:
                return topic in client_reports(self.robot_id) and topic != self.rejected
            if action == Action.PUBLISH:
                self.publications += 1
                if topic not in client_requests(self.robot_id):
                    self.blocked += 1
                    return False
        return await super()._topic_filtering(session, topic, action)

    async def _handle_message_delivery(self, client_session, handler, wait_deliver):
        # Broker 先转发再留存，必须在转发前拒绝留存请求，避免收到无 retain 标志的副本。
        if client_session.client_id == str(self.robot_id):
            message = wait_deliver.result()
            if message and message.publish_packet and (message.publish_packet.retain_flag or message.qos > 1):
                self.publications += 1
                self.blocked += 1
                return True
        return await super()._handle_message_delivery(client_session, handler, wait_deliver)

    def status(self):
        client_id = str(self.robot_id)
        subscriptions = [
            topic for topic, entries in self.subscriptions.items()
            if any(session.client_id == client_id for session, _ in entries)
        ] if self.writer else []
        return {
            "online": self.writer is not None, "subscriptions": subscriptions,
            "blocked": self.blocked, "publications": self.publications,
            "offline": self.offline, "rejected": self.rejected, "faultRevision": self.fault_revision,
        }

    def set_fault(self, action, topic, enabled, revision):
        if revision != self.fault_revision:
            raise ValueError("连接测试已改变，请核对当前拒订和断线条件")
        if type(enabled) is not bool:
            raise ValueError("请选择是否启用")
        if action == "reject" and topic in client_reports(self.robot_id):
            self.rejected = topic if enabled else ""
        elif action == "offline":
            self.offline = enabled
        elif action == "restore":
            reconnect = bool(self.rejected)
            self.rejected = ""
            self.offline = False
            if not reconnect:
                self.fault_revision = uuid4().hex
                return
        elif action != "disconnect":
            raise ValueError("不支持该连接测试")
        self.fault_revision = uuid4().hex
        # 重订阅时再返回 SUBACK，客户端不会在既有连接上重新申请已被拒绝的项。
        if self.writer is not None:
            self.writer.close()


class ClientListener:
    """只管理本轮创建的套接字，普通探测不会改变控制台选席或测试计数。"""

    def __init__(self, lab):
        self.lab = lab
        self.server = None
        self.connections = set()

    async def start(self, host, port):
        if host not in ("localhost", "127.0.0.1"):
            raise ValueError("内置 MQTT 仅在本机回环地址监听")
        self.server = await asyncio.start_server(self._accept, "127.0.0.1", port)

    async def _accept(self, stream, writer):
        task = asyncio.current_task()
        self.connections.add(task)
        try:
            reader = ConnectReader(stream)
            client_id = await asyncio.wait_for(reader.identify(), CONNECT_TIMEOUT_SECONDS)
            if client_id == "rm27ps" or client_id.startswith("rm27_probe_"):
                writer.write(b"\x20\x02\x00\x00")
                await writer.drain()
                return
            robot_id = CLIENT_BY_NAME.get(client_id)
            if not robot_id:
                writer.write(REFUSE_ID)
                await writer.drain()
                return
            await self._connect(robot_id, reader, writer)
        except (OSError, asyncio.IncompleteReadError, AMQTTError, ValueError, EOFError):
            pass
        finally:
            self.connections.discard(task)
            writer.close()
            with suppress(OSError):
                await writer.wait_closed()

    async def _connect(self, robot_id, reader, writer):
        services = await self.lab.get(robot_id)
        broker = services.broker
        if broker.offline or broker.writer is not None:
            writer.write(REFUSE_UNAVAILABLE)
            await writer.drain()
            return
        broker.writer = writer
        broker.blocked = broker.publications = 0
        services.mqtt_publisher.change_client()
        try:
            if len(self.lab.online()) == 1:
                await self.lab.focus(robot_id)
            await broker.external_connected(reader, StreamWriterAdapter(writer), "default")
        finally:
            broker.writer = None
            services.mqtt_publisher.change_client()
            if services.video_streamer.is_streaming:
                await asyncio.to_thread(services.video_streamer.stop_streaming)
            online = self.lab.online()
            if self.lab.active is services and len(online) == 1:
                await self.lab.focus(online[0])

    async def stop(self):
        if self.server:
            self.server.close()
            await self.server.wait_closed()
        pending = list(self.connections)
        for task in pending:
            task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)
