"""Tests for Sprint 3: structured audit log, task/reminder store, selective memory, alerter, local-TZ scheduler."""

from __future__ import annotations

import pathlib
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from openjarvis.audit_log import StructuredAuditLog
from openjarvis.core.alerts import FailureAlert, FailureAlerter
from openjarvis.memory.selective_memory import SelectiveMemoryStore
from openjarvis.scheduler.scheduler import ScheduledTask, TaskScheduler
from openjarvis.scheduler.store import SchedulerStore
from openjarvis.security.approval_gate import ApprovalGate, ApprovalTier
from openjarvis.tasks import TaskStore


def test_audit_log_chain_reports_archive_and_tamper_detection(tmp_path: pathlib.Path) -> None:
    db = tmp_path / "audit_events.db"
    log = StructuredAuditLog(db)
    old_ts = (datetime.now(timezone.utc) - timedelta(days=45)).isoformat()
    recent_ts = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()

    log.record(
        event_type="task",
        action="gmail.fetch_headers",
        initiator="scheduler",
        status="ok",
        why="morning scan",
        data_accessed=["gmail:inbox"],
        timestamp_utc=old_ts,
    )
    log.record(
        event_type="action",
        action="calendar.delete",
        initiator="agent",
        status="failed",
        why="cleanup",
        approval_tier=3,
        approval_result="denied",
        error_summary="User denied",
        timestamp_utc=recent_ts,
    )
    ok, msg = log.verify_chain()
    assert ok, msg

    weekly = log.generate_report(period="weekly")
    assert weekly["total_events"] == 1
    assert weekly["failure_count"] == 1
    assert weekly["chain_verified"] is True
    assert "calendar.delete" in weekly["markdown"]

    monthly = log.generate_report(period="monthly")
    assert monthly["total_events"] == 1

    # Archive older than 30 days -> compresses to .jsonl.gz, keeps chain verifiable.
    arch = log.archive_older_than(days=30)
    assert arch["archived_count"] == 1
    assert len(arch["files"]) == 1
    assert pathlib.Path(arch["files"][0]).suffix == ".gz"
    assert log.verify_chain()[0] is True
    hits = log.search_archives("gmail.fetch_headers")
    assert len(hits) == 1
    assert hits[0]["why"] == "morning scan"

    # Tampering a live row must break chain verification.
    conn = sqlite3.connect(str(db))
    conn.execute("UPDATE audit_events SET action = 'tampered'")
    conn.commit()
    conn.close()
    bad_ok, _ = log.verify_chain()
    assert bad_ok is False
    log.close()


def test_task_store_dismiss_followup_postpone_review_and_deadlines(tmp_path: pathlib.Path) -> None:
    store = TaskStore(tmp_path / "tasks.db", postpone_review_threshold=3)
    now = datetime(2026, 12, 26, 10, 0, tzinfo=timezone.utc)
    t = store.add_task(
        "Submit DBMS assignment",
        area="academic",
        priority="urgent",
        due_at=now + timedelta(hours=12),
        reminder_at=now - timedelta(minutes=5),
        follow_up_minutes=20,
    )
    assert t.area == "academic"
    assert len(store.upcoming_deadlines(within_hours=24, now=now)) == 1

    due = store.get_due_reminders(now=now)
    assert len(due) == 1
    rem = due[0]

    # Silent dismiss schedules an automatic follow-up 20 min later.
    dismissed = store.dismiss_reminder(rem.id, now=now)
    assert dismissed is not None
    assert dismissed.dismiss_count == 1
    assert dismissed.status == "pending"
    assert store.get_due_reminders(now=now) == []
    assert len(store.get_due_reminders(now=now + timedelta(minutes=21))) == 1

    # Snooze moves fire time forward.
    snoozed = store.snooze_reminder(rem.id, 60, now=now)
    assert snoozed is not None and snoozed.status == "snoozed"

    # Postponing 3x flags task for relevance review.
    _, review1 = store.postpone_task(t.id, now + timedelta(days=1), now=now)  # type: ignore[misc]
    _, review2 = store.postpone_task(t.id, now + timedelta(days=2), now=now)  # type: ignore[misc]
    updated, review3 = store.postpone_task(t.id, now + timedelta(days=3), now=now)  # type: ignore[misc]
    assert review1 is False and review2 is False and review3 is True
    assert updated.postpone_count == 3
    assert [x.id for x in store.tasks_needing_review()] == [t.id]

    # Completing closes active reminders.
    done = store.complete_task(t.id, now=now)
    assert done is not None and done.status == "done"
    assert store.get_due_reminders(now=now + timedelta(days=5)) == []
    store.close()


def test_selective_memory_requires_explicit_tier3_approval(tmp_path: pathlib.Path) -> None:
    mem = SelectiveMemoryStore(tmp_path / "selective_memory.db")
    deny_gate = ApprovalGate(confirm_fn=lambda _r: False)
    allow_gate = ApprovalGate(confirm_fn=lambda r: r.tier == ApprovalTier.RISKY)

    pid = mem.propose_pattern("Prefers morning briefings at 08:00", category="preference")
    assert mem.list_memories() == []
    with pytest.raises(PermissionError):
        mem.approve_proposal(pid, gate=deny_gate)
    assert mem.list_memories() == []

    saved = mem.approve_proposal(pid, gate=allow_gate)
    assert saved.category == "preference"
    assert len(mem.search("morning briefings")) == 1
    assert mem.delete(saved.id) is True
    assert mem.list_memories() == []
    mem.close()


def test_failure_alerter_and_scheduler_local_tz(tmp_path: pathlib.Path) -> None:
    audit = StructuredAuditLog(tmp_path / "audit.db")
    alerts: list[FailureAlert] = []
    alerter = FailureAlerter(audit_log=audit, sinks=[alerts.append], stderr_fallback=False)

    class _FailingSystem:
        def ask(self, *args, **kwargs):
            raise RuntimeError("Portal offline")

    sched_store = SchedulerStore(tmp_path / "scheduler.db")
    sched = TaskScheduler(
        sched_store,
        system=_FailingSystem(),
        poll_interval=60,
        failure_alerter=alerter,
        audit_log=audit,
    )
    task = ScheduledTask(
        id="t_fail",
        prompt="check TPO",
        schedule_type="once",
        schedule_value=datetime.now(timezone.utc).isoformat(),
    )
    sched_store.save_task(task.to_dict())
    sched._execute_task(task)

    assert len(alerts) == 1
    assert "Portal offline" in alerts[0].error_summary
    events = audit.list_events(status="failed")
    assert len(events) == 1

    # Cron without explicit timezone must evaluate in host local timezone, not UTC.
    ref = datetime(2026, 12, 26, 0, 0, tzinfo=timezone.utc)
    expected_tz = ref.astimezone().tzinfo
    next_utc = TaskScheduler._compute_next_cron("0 9 * * *", ref, None)
    assert next_utc is not None
    next_local = datetime.fromisoformat(next_utc).astimezone(expected_tz)
    assert next_local.hour == 9 and next_local.minute == 0
    audit.close()
