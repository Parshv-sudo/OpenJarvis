"""Context-aware notification router, cross-device sync, and offline retry queue.

Matches QA doc Parts 4 & 5:
- Priority levels: urgent (bypasses deferral), high, normal, low.
- Context-aware rules:
  - ``in_lecture`` + non-urgent -> defer until next gap between lectures.
  - ``in_practical`` + not ``phone_active`` -> wait until phone opens.
  - ``pc_active`` + not ``at_college`` -> enable desktop voice announcement.
- Unknown locations ask the user to label them (never guess).
- Two-way action sync (SQLite): acting on Android marks it acted on Windows
  and vice versa; silent dismiss triggers TaskStore follow-up.
- 5–10 min offline tolerance: failed deliveries queue and replay on reconnect.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

_SCHEMA = """
CREATE TABLE IF NOT EXISTS notifications (
    id                 TEXT PRIMARY KEY,
    title              TEXT NOT NULL,
    body               TEXT NOT NULL,
    priority           TEXT NOT NULL,
    status             TEXT NOT NULL,  -- queued | deferred | waiting_phone | delivered | acted | dismissed | expired
    deliver_after_utc  TEXT,
    created_at_utc     TEXT NOT NULL,
    expires_at_utc     TEXT NOT NULL,
    delivered_at_utc   TEXT,
    acted_device       TEXT NOT NULL DEFAULT '',
    action_taken       TEXT NOT NULL DEFAULT '',
    reminder_id        TEXT,
    allow_voice        INTEGER NOT NULL DEFAULT 0,
    actions_json       TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS known_locations (
    location_key TEXT PRIMARY KEY,
    label        TEXT NOT NULL,
    category     TEXT NOT NULL DEFAULT 'other'  -- college | home | work | other
);
"""


@dataclass(frozen=True)
class UserContext:
    at_college: bool = False
    in_lecture: bool = False
    in_practical: bool = False
    phone_active: bool = False
    pc_active: bool = True
    next_gap_utc: datetime | None = None
    location_key: str = ""


@dataclass(frozen=True)
class NotificationItem:
    id: str
    title: str
    body: str
    priority: str  # urgent | high | normal | low
    status: str
    deliver_after_utc: str | None
    created_at_utc: str
    expires_at_utc: str
    delivered_at_utc: str | None
    acted_device: str
    action_taken: str
    reminder_id: str | None
    allow_voice: bool
    actions: list[dict[str, str]] = field(default_factory=list)


NotificationSink = Callable[[NotificationItem], bool]


class NotificationRouter:
    """Context-aware notification hub with SQLite state sync & 10-min offline queue."""

    def __init__(
        self,
        db_path: str | Path,
        *,
        sinks: list[NotificationSink] | None = None,
        voice_announce: Callable[[str], None] | None = None,
        task_store: Any | None = None,
        failure_alerter: Any | None = None,
        offline_retry_seconds: int = 600,
    ) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._sinks: list[NotificationSink] = list(sinks or [])
        self._voice = voice_announce
        self._task_store = task_store
        self._alerter = failure_alerter
        self._offline_retry_seconds = max(60, int(offline_retry_seconds))
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(_SCHEMA)
        self._conn.commit()
        try:
            self.db_path.chmod(0o600)
        except OSError:
            pass

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def register_sink(self, sink: NotificationSink) -> None:
        with self._lock:
            self._sinks.append(sink)

    # -- Location labels -----------------------------------------------------

    def label_location(self, location_key: str, label: str, *, category: str = "other") -> None:
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO known_locations (location_key, label, category) VALUES (?, ?, ?)",
                (location_key.strip().lower(), label.strip(), category.strip().lower()),
            )
            self._conn.commit()

    def get_location_label(self, location_key: str) -> dict[str, str] | None:
        key = (location_key or "").strip().lower()
        if not key:
            return None
        with self._lock:
            row = self._conn.execute(
                "SELECT location_key, label, category FROM known_locations WHERE location_key = ?",
                (key,),
            ).fetchone()
        if row is None:
            return None
        return {"location_key": str(row["location_key"]), "label": str(row["label"]), "category": str(row["category"])}

    def check_location_prompt(self, location_key: str) -> str | None:
        """Return a prompt asking the user to label an unknown location."""
        if not location_key.strip():
            return None
        if self.get_location_label(location_key) is not None:
            return None
        return f"I don't recognize location '{location_key}'. How should I label it (e.g., college, home, lab)?"

    # -- Routing & delivery --------------------------------------------------

    def _row_to_item(self, row: sqlite3.Row) -> NotificationItem:
        return NotificationItem(
            id=str(row["id"]),
            title=str(row["title"]),
            body=str(row["body"]),
            priority=str(row["priority"]),
            status=str(row["status"]),
            deliver_after_utc=row["deliver_after_utc"],
            created_at_utc=str(row["created_at_utc"]),
            expires_at_utc=str(row["expires_at_utc"]),
            delivered_at_utc=row["delivered_at_utc"],
            acted_device=str(row["acted_device"]),
            action_taken=str(row["action_taken"]),
            reminder_id=row["reminder_id"],
            allow_voice=bool(row["allow_voice"]),
            actions=json.loads(row["actions_json"] or "[]"),
        )

    def _decide_status(self, priority: str, ctx: UserContext) -> tuple[str, str | None, bool]:
        prio = priority.strip().lower()
        allow_voice = ctx.pc_active and not ctx.at_college
        if prio == "urgent":
            return "queued", None, allow_voice
        if ctx.in_lecture:
            defer_until = ctx.next_gap_utc.astimezone(timezone.utc).isoformat() if ctx.next_gap_utc else None
            return "deferred", defer_until, False
        if ctx.in_practical and not ctx.phone_active:
            return "waiting_phone", None, False
        return "queued", None, allow_voice

    def enqueue(
        self,
        title: str,
        body: str,
        *,
        priority: str = "normal",
        ctx: UserContext | None = None,
        reminder_id: str | None = None,
        actions: list[dict[str, str]] | None = None,
        now: datetime | None = None,
    ) -> NotificationItem:
        ref = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        user_ctx = ctx or UserContext()
        if user_ctx.location_key and not user_ctx.at_college:
            loc = self.get_location_label(user_ctx.location_key)
            if loc and loc["category"] == "college":
                user_ctx = UserContext(**{**user_ctx.__dict__, "at_college": True})

        status, deliver_after, allow_voice = self._decide_status(priority, user_ctx)
        nid = f"ntf_{uuid.uuid4().hex[:10]}"
        default_actions = actions if actions is not None else [
            {"id": "complete", "label": "Done"},
            {"id": "snooze_30", "label": "Snooze 30m"},
            {"id": "dismiss", "label": "Dismiss"},
        ]
        expires = (ref + timedelta(seconds=self._offline_retry_seconds)).isoformat()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO notifications (
                    id, title, body, priority, status, deliver_after_utc,
                    created_at_utc, expires_at_utc, delivered_at_utc,
                    acted_device, action_taken, reminder_id, allow_voice, actions_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, '', '', ?, ?, ?)
                """,
                (
                    nid,
                    title.strip(),
                    body.strip(),
                    priority.strip().lower(),
                    status,
                    deliver_after,
                    ref.isoformat(),
                    expires,
                    reminder_id,
                    1 if allow_voice else 0,
                    json.dumps(default_actions, separators=(",", ":")),
                ),
            )
            self._conn.commit()
        item = self.get(nid)
        assert item is not None
        if status == "queued":
            self._try_deliver(item, now=ref)
            item = self.get(nid) or item
        return item

    def _try_deliver(self, item: NotificationItem, *, now: datetime) -> bool:
        with self._lock:
            sinks = list(self._sinks)
        ok = False
        for sink in sinks:
            try:
                if sink(item):
                    ok = True
            except Exception as exc:
                if self._alerter is not None:
                    self._alerter.notify(component="notify", action="sink_deliver", error=exc)
        if item.allow_voice and self._voice is not None and ok:
            try:
                self._voice(f"{item.title}. {item.body}")
            except Exception as exc:
                if self._alerter is not None:
                    self._alerter.notify(component="notify", action="voice_announce", error=exc)
        if ok:
            with self._lock:
                self._conn.execute(
                    "UPDATE notifications SET status = 'delivered', delivered_at_utc = ? WHERE id = ?",
                    (now.astimezone(timezone.utc).isoformat(), item.id),
                )
                self._conn.commit()
        return ok

    def flush(self, *, ctx: UserContext | None = None, now: datetime | None = None) -> dict[str, int]:
        """Deliver queued/eligible items and expire stale offline queue items."""
        ref = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        ref_iso = ref.isoformat()
        user_ctx = ctx or UserContext()
        delivered = 0
        expired = 0

        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM notifications WHERE status IN ('queued', 'deferred', 'waiting_phone')"
            ).fetchall()
        for row in rows:
            item = self._row_to_item(row)
            if item.status == "deferred" and item.deliver_after_utc and item.deliver_after_utc > ref_iso:
                continue
            if item.status == "waiting_phone" and not user_ctx.phone_active:
                continue
            if item.status == "queued" and item.expires_at_utc < ref_iso:
                with self._lock:
                    self._conn.execute("UPDATE notifications SET status = 'expired' WHERE id = ?", (item.id,))
                    self._conn.commit()
                expired += 1
                if self._alerter is not None:
                    self._alerter.notify(
                        component="notify",
                        action="offline_queue_expired",
                        error=f"Notification '{item.title}' expired after offline window.",
                    )
                continue
            if self._try_deliver(item, now=ref):
                delivered += 1
        return {"delivered": delivered, "expired": expired}

    def record_action(
        self,
        notification_id: str,
        action_id: str,
        *,
        device: str,
        now: datetime | None = None,
    ) -> NotificationItem | None:
        """Two-way sync: acting on Android or Windows updates shared state immediately."""
        item = self.get(notification_id)
        if item is None:
            return None
        new_status = "dismissed" if action_id == "dismiss" else "acted"
        with self._lock:
            self._conn.execute(
                "UPDATE notifications SET status = ?, acted_device = ?, action_taken = ? WHERE id = ?",
                (new_status, device.strip().lower(), action_id.strip().lower(), notification_id),
            )
            self._conn.commit()
        if self._task_store is not None and item.reminder_id:
            if action_id == "dismiss":
                self._task_store.dismiss_reminder(item.reminder_id, now=now)
            elif action_id.startswith("snooze_"):
                try:
                    mins = int(action_id.split("_", 1)[1])
                except ValueError:
                    mins = 30
                self._task_store.snooze_reminder(item.reminder_id, mins, now=now)
            elif action_id == "complete":
                self._task_store.act_on_reminder(item.reminder_id)
        return self.get(notification_id)

    def get(self, notification_id: str) -> NotificationItem | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM notifications WHERE id = ?", (notification_id,)
            ).fetchone()
        return self._row_to_item(row) if row else None

    def list_notifications(self, *, status: str | None = None, limit: int = 50) -> list[NotificationItem]:
        with self._lock:
            if status:
                rows = self._conn.execute(
                    "SELECT * FROM notifications WHERE status = ? ORDER BY created_at_utc DESC LIMIT ?",
                    (status, max(1, int(limit))),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM notifications ORDER BY created_at_utc DESC LIMIT ?",
                    (max(1, int(limit)),),
                ).fetchall()
        return [self._row_to_item(r) for r in rows]


__all__ = ["NotificationItem", "NotificationRouter", "NotificationSink", "UserContext"]
