"""Central failure alerter — guarantees operations never fail silently."""

from __future__ import annotations

import logging
import sys
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class FailureAlert:
    timestamp_utc: str
    component: str
    action: str
    error_summary: str
    initiator: str = "system"


AlertSink = Callable[[FailureAlert], None]


class FailureAlerter:
    """Records failures into the structured audit log and notifies all sinks."""

    def __init__(
        self,
        *,
        audit_log: Any | None = None,
        sinks: list[AlertSink] | None = None,
        stderr_fallback: bool = True,
    ) -> None:
        self._audit_log = audit_log
        self._sinks: list[AlertSink] = list(sinks or [])
        self._stderr_fallback = stderr_fallback
        self._lock = threading.RLock()

    def register_sink(self, sink: AlertSink) -> None:
        with self._lock:
            self._sinks.append(sink)

    def notify(
        self,
        *,
        component: str,
        action: str,
        error: BaseException | str,
        initiator: str = "system",
        why: str = "",
    ) -> FailureAlert:
        summary = f"{type(error).__name__}: {error}" if isinstance(error, BaseException) else str(error)
        alert = FailureAlert(
            timestamp_utc=datetime.now(timezone.utc).isoformat(),
            component=component,
            action=action,
            error_summary=summary,
            initiator=initiator,
        )
        if self._audit_log is not None:
            try:
                self._audit_log.record(
                    event_type="failure_alert",
                    action=f"{component}.{action}",
                    initiator=initiator,
                    status="failed",
                    why=why,
                    error_summary=summary,
                )
            except Exception as exc:
                logger.error("Failed to record failure alert in audit log: %s", exc)

        with self._lock:
            sinks = list(self._sinks)
        delivered = False
        for sink in sinks:
            try:
                sink(alert)
                delivered = True
            except Exception as exc:
                logger.error("Failure alert sink raised: %s", exc)

        if not delivered and self._stderr_fallback:
            print(
                f"[ALERT] {alert.timestamp_utc} {alert.component}.{alert.action} FAILED: {alert.error_summary}",
                file=sys.stderr,
                flush=True,
            )
        return alert


__all__ = ["AlertSink", "FailureAlert", "FailureAlerter"]
