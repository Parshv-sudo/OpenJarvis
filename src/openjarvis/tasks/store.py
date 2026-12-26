"""Deterministic SQLite task and reminder store (zero LLM calls).

Supports:
- Tasks across life areas (academic, personal, project, health, finance, dev, ...).
- Reminders with priority levels (urgent/high/normal/low).
- Silent dismissal -> automatic follow-up reschedule instead of dropping.
- Explicit actions (complete, snooze/defer, cancel, archive).
- Repeatedly postponed tracking -> flags items needing a relevance check.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

_VALID_PRIORITIES = frozenset({"urgent", "high", "normal", "low"})
_VALID_TASK_STATUSES = frozenset({"todo", "in_progress", "done", "canceled", "archived"})
_PRIORITY_ORDER = {"urgent": 0, "high": 1, "normal": 2, "low": 3}

_SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
    id                TEXT PRIMARY KEY,
    title             TEXT    NOT NULL,
    description       TEXT    NOT NULL DEFAULT '',
    area              TEXT    NOT NULL DEFAULT 'general',
    priority          TEXT    NOT NULL DEFAULT 'normal',
    status            TEXT    NOT NULL DEFAULT 'todo',
    due_at_utc        TEXT,
    reminder_at_utc   TEXT,
    estimated_minutes INTEGER,
    project           TEXT    NOT NULL DEFAULT '',
    source            TEXT    NOT NULL DEFAULT 'manual',
    postpone_count    INTEGER NOT NULL DEFAULT 0,
    created_at_utc    TEXT    NOT NULL,
    updated_at_utc    TEXT    NOT NULL,
    completed_at_utc  TEXT,
    metadata_json     TEXT    NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_tasks_due ON tasks(due_at_utc);
CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status);

CREATE TABLE IF NOT EXISTS reminders (
    id                 TEXT PRIMARY KEY,
    task_id            TEXT,
    fire_at_utc        TEXT    NOT NULL,
    priority           TEXT    NOT NULL DEFAULT 'normal',
    status             TEXT    NOT NULL DEFAULT 'pending',
    dismiss_count      INTEGER NOT NULL DEFAULT 0,
    follow_up_minutes  INTEGER NOT NULL DEFAULT 30,
    last_delivered_utc TEXT,
    message            TEXT    NOT NULL,
    created_at_utc     TEXT    NOT NULL,
    FOREIGN KEY(task_id) REFERENCES tasks(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_reminders_due ON reminders(status, fire_at_utc);
"""


def _now_utc(now: datetime | None = None) -> datetime:
    dt = now or datetime.now(timezone.utc)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _to_utc_iso(value: str | datetime | None) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return _now_utc(value).isoformat()
    raw = str(value).strip()
    if not raw:
        return None
    dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        # Interpret naive timestamps in host local timezone.
        local_tz = datetime.now().astimezone().tzinfo
        dt = dt.replace(tzinfo=local_tz)
    return dt.astimezone(timezone.utc).isoformat()


@dataclass(frozen=True)
class TaskRecord:
    id: str
    title: str
    description: str
    area: str
    priority: str
    status: str
    due_at_utc: str | None
    reminder_at_utc: str | None
    estimated_minutes: int | None
    project: str
    source: str
    postpone_count: int
    created_at_utc: str
    updated_at_utc: str
    completed_at_utc: str | None
    metadata: dict[str, Any]

    def needs_relevance_check(self, threshold: int = 3) -> bool:
        return self.status in {"todo", "in_progress"} and self.postpone_count >= threshold


@dataclass(frozen=True)
class ReminderRecord:
    id: str
    task_id: str | None
    fire_at_utc: str
    priority: str
    status: str
    dismiss_count: int
    follow_up_minutes: int
    last_delivered_utc: str | None
    message: str
    created_at_utc: str


class TaskStore:
    """Thread-safe deterministic SQLite store for personal tasks and reminders."""

    def __init__(self, db_path: str | Path, *, postpone_review_threshold: int = 3) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.postpone_review_threshold = max(1, int(postpone_review_threshold))
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._conn.executescript(_SCHEMA)
        self._conn.commit()
        try:
            self.db_path.chmod(0o600)
        except OSError:
            pass

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def _row_to_task(self, row: sqlite3.Row) -> TaskRecord:
        return TaskRecord(
            id=str(row["id"]),
            title=str(row["title"]),
            description=str(row["description"]),
            area=str(row["area"]),
            priority=str(row["priority"]),
            status=str(row["status"]),
            due_at_utc=row["due_at_utc"],
            reminder_at_utc=row["reminder_at_utc"],
            estimated_minutes=row["estimated_minutes"],
            project=str(row["project"]),
            source=str(row["source"]),
            postpone_count=int(row["postpone_count"]),
            created_at_utc=str(row["created_at_utc"]),
            updated_at_utc=str(row["updated_at_utc"]),
            completed_at_utc=row["completed_at_utc"],
            metadata=json.loads(row["metadata_json"] or "{}"),
        )

    def _row_to_reminder(self, row: sqlite3.Row) -> ReminderRecord:
        return ReminderRecord(
            id=str(row["id"]),
            task_id=row["task_id"],
            fire_at_utc=str(row["fire_at_utc"]),
            priority=str(row["priority"]),
            status=str(row["status"]),
            dismiss_count=int(row["dismiss_count"]),
            follow_up_minutes=int(row["follow_up_minutes"]),
            last_delivered_utc=row["last_delivered_utc"],
            message=str(row["message"]),
            created_at_utc=str(row["created_at_utc"]),
        )

    def add_task(
        self,
        title: str,
        *,
        description: str = "",
        area: str = "general",
        priority: str = "normal",
        due_at: str | datetime | None = None,
        reminder_at: str | datetime | None = None,
        estimated_minutes: int | None = None,
        project: str = "",
        source: str = "manual",
        follow_up_minutes: int = 30,
        metadata: dict[str, Any] | None = None,
        task_id: str | None = None,
    ) -> TaskRecord:
        clean_title = (title or "").strip()
        if not clean_title:
            raise ValueError("Task title cannot be empty.")
        prio = priority.strip().lower()
        if prio not in _VALID_PRIORITIES:
            raise ValueError(f"Invalid priority {priority!r}; expected {sorted(_VALID_PRIORITIES)}")
        tid = task_id or f"tsk_{uuid.uuid4().hex[:10]}"
        now_iso = _now_utc().isoformat()
        due_iso = _to_utc_iso(due_at)
        rem_iso = _to_utc_iso(reminder_at)

        with self._lock:
            self._conn.execute(
                """
                INSERT INTO tasks (
                    id, title, description, area, priority, status,
                    due_at_utc, reminder_at_utc, estimated_minutes, project,
                    source, postpone_count, created_at_utc, updated_at_utc,
                    completed_at_utc, metadata_json
                ) VALUES (?, ?, ?, ?, ?, 'todo', ?, ?, ?, ?, ?, 0, ?, ?, NULL, ?)
                """,
                (
                    tid,
                    clean_title,
                    description.strip(),
                    area.strip().lower() or "general",
                    prio,
                    due_iso,
                    rem_iso,
                    estimated_minutes,
                    project.strip(),
                    source.strip() or "manual",
                    now_iso,
                    now_iso,
                    json.dumps(metadata or {}, separators=(",", ":")),
                ),
            )
            if rem_iso:
                self._conn.execute(
                    """
                    INSERT INTO reminders (
                        id, task_id, fire_at_utc, priority, status,
                        dismiss_count, follow_up_minutes, last_delivered_utc,
                        message, created_at_utc
                    ) VALUES (?, ?, ?, ?, 'pending', 0, ?, NULL, ?, ?)
                    """,
                    (
                        f"rem_{uuid.uuid4().hex[:10]}",
                        tid,
                        rem_iso,
                        prio,
                        max(1, int(follow_up_minutes)),
                        clean_title,
                        now_iso,
                    ),
                )
            self._conn.commit()
            return self.get_task(tid)  # type: ignore[return-value]

    def get_task(self, task_id: str) -> TaskRecord | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        return self._row_to_task(row) if row else None

    def list_tasks(
        self,
        *,
        status: str | None = None,
        area: str | None = None,
        project: str | None = None,
        include_done: bool = False,
    ) -> list[TaskRecord]:
        clauses: list[str] = []
        params: list[Any] = []
        if status:
            clauses.append("status = ?")
            params.append(status)
        elif not include_done:
            clauses.append("status IN ('todo', 'in_progress')")
        if area:
            clauses.append("area = ?")
            params.append(area.strip().lower())
        if project:
            clauses.append("project = ?")
            params.append(project.strip())
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._lock:
            rows = self._conn.execute(f"SELECT * FROM tasks {where}", params).fetchall()
        tasks = [self._row_to_task(r) for r in rows]
        tasks.sort(key=lambda t: (t.due_at_utc or "9999", _PRIORITY_ORDER.get(t.priority, 9)))
        return tasks

    def complete_task(self, task_id: str, *, now: datetime | None = None) -> TaskRecord | None:
        now_iso = _now_utc(now).isoformat()
        with self._lock:
            cur = self._conn.execute(
                """
                UPDATE tasks SET status = 'done', updated_at_utc = ?, completed_at_utc = ?
                WHERE id = ?
                """,
                (now_iso, now_iso, task_id),
            )
            if cur.rowcount == 0:
                return None
            self._conn.execute(
                "UPDATE reminders SET status = 'acted' WHERE task_id = ? AND status IN ('pending', 'delivered', 'snoozed')",
                (task_id,),
            )
            self._conn.commit()
            return self.get_task(task_id)

    def set_task_status(self, task_id: str, status: str) -> TaskRecord | None:
        if status not in _VALID_TASK_STATUSES:
            raise ValueError(f"Invalid status {status!r}")
        now_iso = _now_utc().isoformat()
        with self._lock:
            cur = self._conn.execute(
                "UPDATE tasks SET status = ?, updated_at_utc = ? WHERE id = ?",
                (status, now_iso, task_id),
            )
            if cur.rowcount == 0:
                return None
            if status in {"canceled", "archived"}:
                self._conn.execute(
                    "UPDATE reminders SET status = 'canceled' WHERE task_id = ? AND status IN ('pending', 'delivered', 'snoozed')",
                    (task_id,),
                )
            self._conn.commit()
            return self.get_task(task_id)

    def postpone_task(
        self,
        task_id: str,
        new_due_at: str | datetime,
        *,
        now: datetime | None = None,
    ) -> tuple[TaskRecord, bool] | None:
        """Reschedule a task and return ``(updated_task, needs_relevance_check)``."""
        new_due_iso = _to_utc_iso(new_due_at)
        now_iso = _now_utc(now).isoformat()
        with self._lock:
            cur = self._conn.execute(
                """
                UPDATE tasks
                SET due_at_utc = ?, postpone_count = postpone_count + 1, updated_at_utc = ?
                WHERE id = ?
                """,
                (new_due_iso, now_iso, task_id),
            )
            if cur.rowcount == 0:
                return None
            self._conn.commit()
            updated = self.get_task(task_id)
            assert updated is not None
            return updated, updated.needs_relevance_check(self.postpone_review_threshold)

    def tasks_needing_review(self) -> list[TaskRecord]:
        """Return open tasks postponed >= threshold times."""
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT * FROM tasks
                WHERE status IN ('todo', 'in_progress') AND postpone_count >= ?
                ORDER BY postpone_count DESC
                """,
                (self.postpone_review_threshold,),
            ).fetchall()
        return [self._row_to_task(r) for r in rows]

    def upcoming_deadlines(
        self,
        *,
        within_hours: float = 72.0,
        now: datetime | None = None,
    ) -> list[TaskRecord]:
        ref = _now_utc(now)
        horizon = (ref + timedelta(hours=within_hours)).isoformat()
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT * FROM tasks
                WHERE status IN ('todo', 'in_progress')
                  AND due_at_utc IS NOT NULL
                  AND due_at_utc <= ?
                ORDER BY due_at_utc ASC
                """,
                (horizon,),
            ).fetchall()
        return [self._row_to_task(r) for r in rows]

    # -- Reminders -----------------------------------------------------------

    def add_reminder(
        self,
        message: str,
        fire_at: str | datetime,
        *,
        task_id: str | None = None,
        priority: str = "normal",
        follow_up_minutes: int = 30,
    ) -> ReminderRecord:
        prio = priority.strip().lower()
        if prio not in _VALID_PRIORITIES:
            raise ValueError(f"Invalid priority {priority!r}")
        fire_iso = _to_utc_iso(fire_at)
        if not fire_iso:
            raise ValueError("fire_at is required.")
        rid = f"rem_{uuid.uuid4().hex[:10]}"
        now_iso = _now_utc().isoformat()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO reminders (
                    id, task_id, fire_at_utc, priority, status,
                    dismiss_count, follow_up_minutes, last_delivered_utc,
                    message, created_at_utc
                ) VALUES (?, ?, ?, ?, 'pending', 0, ?, NULL, ?, ?)
                """,
                (rid, task_id, fire_iso, prio, max(1, int(follow_up_minutes)), message.strip(), now_iso),
            )
            self._conn.commit()
            return self.get_reminder(rid)  # type: ignore[return-value]

    def get_reminder(self, reminder_id: str) -> ReminderRecord | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM reminders WHERE id = ?", (reminder_id,)
            ).fetchone()
        return self._row_to_reminder(row) if row else None

    def get_due_reminders(self, *, now: datetime | None = None) -> list[ReminderRecord]:
        now_iso = _now_utc(now).isoformat()
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT * FROM reminders
                WHERE status IN ('pending', 'snoozed') AND fire_at_utc <= ?
                ORDER BY fire_at_utc ASC
                """,
                (now_iso,),
            ).fetchall()
        reminders = [self._row_to_reminder(r) for r in rows]
        reminders.sort(key=lambda r: (_PRIORITY_ORDER.get(r.priority, 9), r.fire_at_utc))
        return reminders

    def mark_delivered(self, reminder_id: str, *, now: datetime | None = None) -> ReminderRecord | None:
        now_iso = _now_utc(now).isoformat()
        with self._lock:
            cur = self._conn.execute(
                "UPDATE reminders SET status = 'delivered', last_delivered_utc = ? WHERE id = ?",
                (now_iso, reminder_id),
            )
            if cur.rowcount == 0:
                return None
            self._conn.commit()
            return self.get_reminder(reminder_id)

    def dismiss_reminder(self, reminder_id: str, *, now: datetime | None = None) -> ReminderRecord | None:
        """Silent dismiss -> ALWAYS schedules a follow-up instead of dropping."""
        ref = _now_utc(now)
        with self._lock:
            row = self._conn.execute(
                "SELECT follow_up_minutes FROM reminders WHERE id = ?", (reminder_id,)
            ).fetchone()
            if row is None:
                return None
            follow_up = ref + timedelta(minutes=max(1, int(row["follow_up_minutes"])))
            self._conn.execute(
                """
                UPDATE reminders
                SET status = 'pending',
                    dismiss_count = dismiss_count + 1,
                    fire_at_utc = ?
                WHERE id = ?
                """,
                (follow_up.isoformat(), reminder_id),
            )
            self._conn.commit()
            return self.get_reminder(reminder_id)

    def snooze_reminder(
        self,
        reminder_id: str,
        minutes: int,
        *,
        now: datetime | None = None,
    ) -> ReminderRecord | None:
        target = _now_utc(now) + timedelta(minutes=max(1, int(minutes)))
        with self._lock:
            cur = self._conn.execute(
                "UPDATE reminders SET status = 'snoozed', fire_at_utc = ? WHERE id = ?",
                (target.isoformat(), reminder_id),
            )
            if cur.rowcount == 0:
                return None
            self._conn.commit()
            return self.get_reminder(reminder_id)

    def act_on_reminder(self, reminder_id: str) -> ReminderRecord | None:
        with self._lock:
            cur = self._conn.execute(
                "UPDATE reminders SET status = 'acted' WHERE id = ?", (reminder_id,)
            )
            if cur.rowcount == 0:
                return None
            self._conn.commit()
            return self.get_reminder(reminder_id)


__all__ = ["ReminderRecord", "TaskRecord", "TaskStore"]
