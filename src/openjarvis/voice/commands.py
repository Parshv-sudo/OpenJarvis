"""Deterministic voice command router (runs BEFORE calling the LLM).

Keeps common voice commands instant (<1 ms) with zero GPU/LLM overhead.
Any risky request is flagged ``requires_confirmation_outside_voice=True`` so
background speech saying "yes" can never execute a Tier-3 action silently.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class VoiceIntent:
    intent: str
    args: dict[str, Any] = field(default_factory=dict)
    raw_text: str = ""
    requires_non_voice_confirm: bool = False


_PATTERNS: list[tuple[str, re.Pattern[str], bool]] = [
    ("mute_mic", re.compile(r"\b(mute|stop listening|pause listening|quiet mode)\b", re.I), False),
    ("unmute_mic", re.compile(r"\b(unmute|resume listening|start listening)\b", re.I), False),
    ("lock_vault", re.compile(r"\b(lock|lock vault|sign out|sleep lock)\b", re.I), False),
    ("daily_briefing", re.compile(r"\b(daily briefing|morning briefing|today'?s agenda|what'?s on today)\b", re.I), False),
    ("deadlines", re.compile(r"\b(what'?s due|upcoming deadlines?|deadlines?)\b", re.I), False),
    ("list_tasks", re.compile(r"\b(list tasks|show tasks|my tasks)\b", re.I), False),
    ("due_reminders", re.compile(r"\b(due reminders?|any reminders?|missed reminders?)\b", re.I), False),
    ("check_attendance", re.compile(r"\b(check|show|what'?s)\s+(?:my\s+)?attendance\b(?:\s+for\s+(?P<semester>sem(?:ester)?\s*\d+))?", re.I), False),
    ("check_tpo", re.compile(r"\b(check|show|any new)\s+(?:my\s+)?tpo\b|\bplacement drives?\b", re.I), False),
    ("check_volp", re.compile(r"\b(check|show)\s+(?:my\s+)?volp\b", re.I), False),
    ("status", re.compile(r"\b(assistant status|system status|status)\b", re.I), False),
    ("current_time", re.compile(r"\b(what(?:'s| is) the time|what time is it|current time|tell me the time)\b", re.I), False),
    ("current_date", re.compile(r"\b(what(?:'s| is) (?:the )?(?:date|day)|what day is it|today'?s date)\b", re.I), False),
    ("complete_task", re.compile(r"^\s*(?:mark|complete|finish)\s+(?P<target>.+?)(?:\s+(?:as\s+)?done)?\s*$", re.I), False),
    ("snooze_reminder", re.compile(r"^\s*snooze\s+(?P<target>.+?)\s+(?:for\s+)?(?P<minutes>\d+)\s*(?:m|min|mins|minutes?)\s*$", re.I), False),
    # Risky voice intents are ALWAYS routed to explicit desktop/phone confirmation.
    ("send_email", re.compile(r"\b(send|reply to)\s+(?:an?\s+)?email\b", re.I), True),
    ("delete_event", re.compile(r"\bdelete\s+(?:the\s+)?(?:event|meeting|calendar)\b", re.I), True),
    ("reschedule_meeting", re.compile(r"\breschedule\s+(?:the\s+)?(?:meeting|event|class)\b", re.I), True),
    ("run_shell", re.compile(r"\b(run command|execute command|shell exec)\b", re.I), True),
]


def match_voice_command(text: str) -> VoiceIntent | None:
    """Match *text* against deterministic local commands; return None for LLM."""
    cleaned = " ".join((text or "").strip().split())
    if not cleaned:
        return None
    for intent, pat, risky in _PATTERNS:
        m = pat.search(cleaned)
        if m:
            args = {k: v.strip() for k, v in m.groupdict().items() if v}
            return VoiceIntent(
                intent=intent,
                args=args,
                raw_text=cleaned,
                requires_non_voice_confirm=risky,
            )
    return None


__all__ = ["VoiceIntent", "match_voice_command"]
