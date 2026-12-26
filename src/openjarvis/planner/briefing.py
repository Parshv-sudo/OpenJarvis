"""Deterministic daily briefing generator (no LLM required)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from openjarvis.audit_log import StructuredAuditLog
from openjarvis.planner.conflicts import (
    CalendarEvent,
    build_conflict_proposal,
    detect_conflicts,
)
from openjarvis.planner.google_workspace import EmailSummary
from openjarvis.tasks import TaskStore


def build_daily_briefing(
    *,
    task_store: TaskStore,
    events: list[CalendarEvent],
    emails: list[EmailSummary] | None = None,
    audit_log: StructuredAuditLog | None = None,
    now: datetime | None = None,
    deadline_hours: float = 72.0,
) -> dict[str, Any]:
    """Assemble today's agenda, conflicts, deadlines, reminders, and failures."""
    ref_utc = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    local_tz = datetime.now().astimezone().tzinfo
    local_now = ref_utc.astimezone(local_tz)
    today_date = local_now.date()

    todays_events = [
        e for e in events if e.start.astimezone(local_tz).date() == today_date
    ]
    todays_events.sort(key=lambda e: e.start)

    conflicts_raw = detect_conflicts(todays_events)
    conflicts = [build_conflict_proposal(a, b, todays_events) for a, b in conflicts_raw]

    deadlines = task_store.upcoming_deadlines(within_hours=deadline_hours, now=ref_utc)
    due_reminders = task_store.get_due_reminders(now=ref_utc)
    review_tasks = task_store.tasks_needing_review()

    important_emails = [e for e in (emails or []) if e.important]
    recent_failures = (
        audit_log.list_events(limit=5, status="failed") if audit_log is not None else []
    )

    lines = [
        f"# Daily Briefing — {local_now.strftime('%A, %d %b %Y')}",
        "",
    ]

    if todays_events:
        lines.append("## Today's Agenda")
        for ev in todays_events:
            s = ev.start.astimezone(local_tz).strftime("%H:%M")
            e = ev.end.astimezone(local_tz).strftime("%H:%M")
            tag = " [protected]" if ev.protected else ""
            time_label = "All day" if ev.all_day else f"{s}–{e}"
            lines.append(f"- **{time_label}** {ev.title}{tag}")
        lines.append("")

    if conflicts:
        lines.append("## Schedule Conflicts (action needed)")
        for c in conflicts:
            lines.append(f"- Overlap: **{c['event_a']['title']}** ↔ **{c['event_b']['title']}**")
            for opt in c["options"]:
                lines.append(f"  - {opt['label']}")
        lines.append("")

    if deadlines:
        lines.append(f"## Upcoming Deadlines (next {int(deadline_hours)}h)")
        for t in deadlines:
            due_local = datetime.fromisoformat(t.due_at_utc).astimezone(local_tz).strftime("%d %b %H:%M") if t.due_at_utc else "-"
            lines.append(f"- [{t.priority}] **{t.title}** — due {due_local} (`{t.id}`)")
        lines.append("")

    if due_reminders:
        lines.append("## Due Reminders")
        for r in due_reminders:
            lines.append(f"- [{r.priority}] {r.message} (dismissed {r.dismiss_count}x, `{r.id}`)")
        lines.append("")

    if review_tasks:
        lines.append("## Repeatedly Postponed — Still Relevant?")
        for t in review_tasks:
            lines.append(f"- {t.title} (postponed {t.postpone_count}x, `{t.id}`)")
        lines.append("")

    if important_emails:
        lines.append("## Important Emails")
        for em in important_emails:
            dl = f" — deadlines: {', '.join(em.extracted_deadlines)}" if em.extracted_deadlines else ""
            fu = " [follow-up]" if em.needs_follow_up else ""
            lines.append(f"- **{em.subject}** from {em.sender}{dl}{fu}")
        lines.append("")

    if recent_failures:
        lines.append("## Recent Failures")
        for f in recent_failures:
            lines.append(f"- `{f.action}`: {f.error_summary}")
        lines.append("")

    if len(lines) == 2:
        lines.append("Nothing urgent on your agenda today.")

    return {
        "date": today_date.isoformat(),
        "events": [
            {
                "id": e.id,
                "title": e.title,
                "start": e.start.isoformat(),
                "end": e.end.isoformat(),
                "all_day": e.all_day,
                "protected": e.protected,
            }
            for e in todays_events
        ],
        "conflicts": conflicts,
        "deadlines": [{"id": t.id, "title": t.title, "priority": t.priority, "due_at_utc": t.due_at_utc} for t in deadlines],
        "due_reminders": [{"id": r.id, "message": r.message, "priority": r.priority} for r in due_reminders],
        "review_tasks": [{"id": t.id, "title": t.title, "postpone_count": t.postpone_count} for t in review_tasks],
        "important_emails": [{"id": em.message_id, "subject": em.subject, "deadlines": em.extracted_deadlines} for em in important_emails],
        "recent_failures": [{"action": f.action, "error": f.error_summary} for f in recent_failures],
        "markdown": "\n".join(lines),
    }


__all__ = ["build_daily_briefing"]
