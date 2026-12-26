"""Deterministic schedule conflict detection and alternative slot suggestions.

Never modifies any calendar or schedule automatically: always returns
structured proposals plus an explicit ``Other`` option for user input.
Also protects existing birthdays and anniversaries from accidental deletion
or rescheduling.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

_PROTECTED_PATTERN = re.compile(
    r"\b(birthday|b['’]?day|anniversary|anniv)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class CalendarEvent:
    id: str
    title: str
    start: datetime
    end: datetime
    source: str = "google_calendar"
    event_type: str = "default"
    all_day: bool = False
    location: str = ""
    description: str = ""
    source_ref: str = ""
    protected: bool = False
    raw: dict[str, Any] = field(default_factory=dict)


def is_protected_event(event: CalendarEvent) -> bool:
    """Return True if event is a birthday or anniversary that must be preserved."""
    if event.protected:
        return True
    if (event.event_type or "").lower() == "birthday":
        return True
    haystack = f"{event.title} {event.description}"
    return bool(_PROTECTED_PATTERN.search(haystack))


def _to_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=datetime.now().astimezone().tzinfo).astimezone(timezone.utc)
    return dt.astimezone(timezone.utc)


def detect_conflicts(events: list[CalendarEvent]) -> list[tuple[CalendarEvent, CalendarEvent]]:
    """Return all overlapping pairs among timed (non-all-day) events."""
    timed = [e for e in events if not e.all_day and _to_utc(e.end) > _to_utc(e.start)]
    timed.sort(key=lambda e: (_to_utc(e.start), _to_utc(e.end)))
    overlaps: list[tuple[CalendarEvent, CalendarEvent]] = []
    for i in range(len(timed)):
        a = timed[i]
        a_end = _to_utc(a.end)
        for j in range(i + 1, len(timed)):
            b = timed[j]
            if _to_utc(b.start) < a_end:
                overlaps.append((a, b))
            else:
                break
    return overlaps


def suggest_free_slots(
    events: list[CalendarEvent],
    *,
    day_start: datetime,
    day_end: datetime,
    duration_minutes: int,
    max_suggestions: int = 3,
) -> list[tuple[datetime, datetime]]:
    """Return open free intervals fitting *duration_minutes* within [day_start, day_end]."""
    win_start = _to_utc(day_start)
    win_end = _to_utc(day_end)
    needed = timedelta(minutes=max(1, int(duration_minutes)))

    busy: list[tuple[datetime, datetime]] = []
    for ev in events:
        if ev.all_day:
            continue
        s = max(_to_utc(ev.start), win_start)
        e = min(_to_utc(ev.end), win_end)
        if e > s:
            busy.append((s, e))
    busy.sort()

    merged: list[tuple[datetime, datetime]] = []
    for s, e in busy:
        if not merged or s > merged[-1][1]:
            merged.append((s, e))
        else:
            merged[-1] = (merged[-1][0], max(merged[-1][1], e))

    local_tz = day_start.tzinfo or datetime.now().astimezone().tzinfo
    slots: list[tuple[datetime, datetime]] = []
    cursor = win_start
    for s, e in merged:
        if s - cursor >= needed:
            slots.append((cursor.astimezone(local_tz), (cursor + needed).astimezone(local_tz)))
            if len(slots) >= max_suggestions:
                return slots
        cursor = max(cursor, e)
    if win_end - cursor >= needed and len(slots) < max_suggestions:
        slots.append((cursor.astimezone(local_tz), (cursor + needed).astimezone(local_tz)))
    return slots


def build_conflict_proposal(
    event_a: CalendarEvent,
    event_b: CalendarEvent,
    all_events: list[CalendarEvent],
    *,
    day_start_hour: int = 8,
    day_end_hour: int = 22,
) -> dict[str, Any]:
    """Build a human-decision proposal for a schedule conflict (never auto-applied)."""
    local_tz = datetime.now().astimezone().tzinfo
    ref_local = _to_utc(event_a.start).astimezone(local_tz)
    win_start = ref_local.replace(hour=day_start_hour, minute=0, second=0, microsecond=0)
    win_end = ref_local.replace(hour=day_end_hour, minute=0, second=0, microsecond=0)
    dur_b = max(15, int((_to_utc(event_b.end) - _to_utc(event_b.start)).total_seconds() // 60))
    free = suggest_free_slots(all_events, day_start=win_start, day_end=win_end, duration_minutes=dur_b)

    options: list[dict[str, str]] = []
    if not is_protected_event(event_b) and free:
        s0, e0 = free[0]
        options.append(
            {
                "id": "move_b",
                "label": f"Move '{event_b.title}' to {s0.strftime('%H:%M')}–{e0.strftime('%H:%M')}",
            }
        )
    if not is_protected_event(event_a):
        dur_a = max(15, int((_to_utc(event_a.end) - _to_utc(event_a.start)).total_seconds() // 60))
        free_a = suggest_free_slots(all_events, day_start=win_start, day_end=win_end, duration_minutes=dur_a)
        if free_a:
            s1, e1 = free_a[0]
            options.append(
                {
                    "id": "move_a",
                    "label": f"Move '{event_a.title}' to {s1.strftime('%H:%M')}–{e1.strftime('%H:%M')}",
                }
            )
    options.append({"id": "keep_both", "label": "Keep both as-is"})
    options.append({"id": "other", "label": "Other (provide your own instruction)"})

    return {
        "event_a": {"id": event_a.id, "title": event_a.title, "start": event_a.start.isoformat(), "end": event_a.end.isoformat(), "protected": is_protected_event(event_a)},
        "event_b": {"id": event_b.id, "title": event_b.title, "start": event_b.start.isoformat(), "end": event_b.end.isoformat(), "protected": is_protected_event(event_b)},
        "alternative_slots": [{"start": s.isoformat(), "end": e.isoformat()} for s, e in free],
        "options": options,
        "other_option": True,
        "never_auto_applied": True,
    }


__all__ = [
    "CalendarEvent",
    "build_conflict_proposal",
    "detect_conflicts",
    "is_protected_event",
    "suggest_free_slots",
]
