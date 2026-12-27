"""通信 §2.2.28。哨兵状态与旧版演示数据分开。"""

from .optional_scalars import decode_optional_scalars
from .rm27_base_pb2 import SentryStatusSync


def decode_sentry_status(payload: bytes) -> SentryStatusSync:
    """仅还原收到的字段，显式 false 与未上报的开关有区别。"""
    return SentryStatusSync(**decode_optional_scalars(payload, SentryStatusSync.DESCRIPTOR))
