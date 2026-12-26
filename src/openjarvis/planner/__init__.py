"""Planner package — conflict detection, daily briefing, vault-backed Google sync."""

from openjarvis.planner.briefing import build_daily_briefing
from openjarvis.planner.conflicts import (
    CalendarEvent,
    build_conflict_proposal,
    detect_conflicts,
    is_protected_event,
    suggest_free_slots,
)
from openjarvis.planner.google_workspace import (
    EmailSummary,
    GOOGLE_SCOPES,
    GoogleWorkspaceService,
    ProtectedEventError,
    UnapprovedAccountError,
    extract_email_deadlines,
    frame_untrusted_email,
)

__all__ = [
    "CalendarEvent",
    "EmailSummary",
    "GOOGLE_SCOPES",
    "GoogleWorkspaceService",
    "ProtectedEventError",
    "UnapprovedAccountError",
    "build_conflict_proposal",
    "build_daily_briefing",
    "detect_conflicts",
    "extract_email_deadlines",
    "frame_untrusted_email",
    "is_protected_event",
    "suggest_free_slots",
]
