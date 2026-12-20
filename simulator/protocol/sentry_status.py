"""Offline RM27 §2.2.28 downlink, independent of the legacy sentry demo."""

from .rm27_base_pb2 import SentryStatusSync
from .wire_fields import known_fields


def decode_sentry_status(payload: bytes) -> SentryStatusSync:
    """Keep present fields only. Validate even occurrences replaced later."""
    status = SentryStatusSync()
    for field, value in known_fields(payload, status.DESCRIPTOR):
        # The wire reader has already checked each bool before conversion.
        if field.type == field.TYPE_UINT32 and (type(value) is not int or value >= 1 << 32):
            raise ValueError(f"SentryStatusSync.{field.name} 应为 uint32")
        setattr(status, field.name, value)
    return status
