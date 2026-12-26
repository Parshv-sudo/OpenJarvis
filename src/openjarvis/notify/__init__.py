"""Context-aware notification routing and cross-device sinks."""

from openjarvis.notify.router import (
    NotificationItem,
    NotificationRouter,
    NotificationSink,
    UserContext,
)
from openjarvis.notify.sinks import (
    NtfySink,
    TelegramAllowlistSink,
    WindowsToastSink,
)

__all__ = [
    "NotificationItem",
    "NotificationRouter",
    "NotificationSink",
    "NtfySink",
    "TelegramAllowlistSink",
    "UserContext",
    "WindowsToastSink",
]
