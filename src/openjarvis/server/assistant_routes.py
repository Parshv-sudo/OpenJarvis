"""REST routes for the local-first Whiteboard PWA & two-way Android sync.

All endpoints live under ``/v1/assistant/*`` (automatically covered by
``AuthMiddleware`` when ``OPENJARVIS_API_KEY`` is configured). Zero LLM calls
are made by these deterministic routes.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import subprocess
import sys
from typing import Any
from urllib.parse import urlparse

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from openjarvis.audit_log import StructuredAuditLog
from openjarvis.browser_hub import (
    BrowserLoginManager,
    ProfileManager,
    fetch_public_page,
    list_real_chrome_profiles,
    open_real_chrome_profile,
    validate_profile_name,
)
from openjarvis.core.paths import get_config_dir
from openjarvis.engine.ollama import _default_num_ctx
from openjarvis.notify import NotificationRouter
from openjarvis.planner import build_daily_briefing
from openjarvis.security.local_vault import LocalVault, WindowsHelloProvider
from openjarvis.tasks import TaskStore
from openjarvis.voice import match_voice_command

assistant_router = APIRouter(prefix="/v1/assistant", tags=["assistant"])


def _db(name: str) -> Path:
    return get_config_dir() / name


class CreateTaskBody(BaseModel):
    title: str = Field(..., min_length=1, max_length=240)
    area: str = "general"
    priority: str = "normal"
    due_at: str | None = None
    reminder_at: str | None = None
    project: str = ""
    follow_up_minutes: int = 30


class PostponeTaskBody(BaseModel):
    new_due_at: str | None = None
    hours: int = 24


class NotificationActionBody(BaseModel):
    action: str = Field(..., min_length=1, max_length=40)
    device: str = "web"


class VoiceRouteBody(BaseModel):
    text: str = Field(..., min_length=1, max_length=500)


class BrowserFetchBody(BaseModel):
    url: str = Field(..., min_length=4, max_length=2000)


class BrowserOpenBody(BaseModel):
    profile: str = Field(..., min_length=1, max_length=64)
    url: str = Field(default="about:blank", max_length=2000)


class ChromeOpenBody(BaseModel):
    profile_dir: str = Field(..., min_length=1, max_length=64)
    url: str = Field(default="about:blank", max_length=2000)


class BrowserLoginStartBody(BaseModel):
    profile: str = Field(..., min_length=1, max_length=64)
    url: str = Field(..., min_length=8, max_length=2000)
    site_id: str = Field(..., min_length=1, max_length=80)


class BrowserLoginTotpBody(BaseModel):
    code: str = Field(..., min_length=4, max_length=12)


_login_manager: BrowserLoginManager | None = None


def _get_login_manager() -> BrowserLoginManager:
    global _login_manager
    if _login_manager is None:
        def _record_audit(action: str, status: str, err: str) -> None:
            audit = StructuredAuditLog(_db("audit_events.db"))
            try:
                audit.record(
                    event_type="browser_login",
                    action=action,
                    initiator="user_pwa",
                    status=status,
                    error=err[:240] if err else "",
                    data_accessed=[],
                )
            finally:
                audit.close()

        _login_manager = BrowserLoginManager(
            profiles_dir=get_config_dir() / "profiles",
            vault_dir=get_config_dir() / "vault",
            audit_fn=_record_audit,
        )
    return _login_manager


@assistant_router.post("/voice/route")
async def voice_route(body: VoiceRouteBody) -> dict[str, Any]:
    """Deterministic local voice command routing (zero LLM wait)."""
    intent = match_voice_command(body.text)
    if intent is None:
        return {
            "route": "llm",
            "intent": None,
            "args": {},
            "requires_non_voice_confirm": False,
            "message": "No deterministic match — route to local Ollama qwen3.5:4b.",
        }
    if intent.requires_non_voice_confirm:
        return {
            "route": "needs_confirm",
            "intent": intent.intent,
            "args": intent.args,
            "requires_non_voice_confirm": True,
            "message": (
                f"Risky action '{intent.intent}' blocked from voice-only execution. "
                "Confirm on laptop prompt or phone notification."
            ),
        }
    msg = f"Matched instantly ({intent.intent}) · No LLM needed"
    if intent.intent in {"deadlines", "daily_briefing", "list_tasks", "due_reminders"}:
        tstore = TaskStore(_db("tasks.db"))
        try:
            if intent.intent == "deadlines":
                items = tstore.upcoming_deadlines(within_hours=72.0)
                msg = f"{len(items)} deadline(s) in the next 72h · No LLM needed"
            elif intent.intent == "list_tasks":
                items = tstore.list_tasks()
                msg = f"{len(items)} active task(s) · No LLM needed"
            elif intent.intent == "due_reminders":
                items = tstore.get_due_reminders()
                msg = f"{len(items)} due reminder(s) · No LLM needed"
            else:
                msg = "Daily briefing refreshed · No LLM needed"
        finally:
            tstore.close()
    elif intent.intent == "current_time":
        now_local = datetime.now().astimezone()
        hour_12 = now_local.strftime("%I").lstrip("0") or "12"
        msg = f"It's {hour_12}:{now_local.strftime('%M %p')}."
    elif intent.intent == "current_date":
        now_local = datetime.now().astimezone()
        day_num = str(now_local.day)
        msg = f"It's {now_local.strftime('%A')}, {now_local.strftime('%B')} {day_num}."
    elif intent.intent == "check_attendance":
        sem = intent.args.get("semester")
        msg = (
            f"Attendance playbook ready ({sem}) · Run via Playbooks tab"
            if sem
            else "Attendance playbook ready (latest semester) · Run via Playbooks tab"
        )
    return {
        "route": "deterministic",
        "intent": intent.intent,
        "args": intent.args,
        "requires_non_voice_confirm": False,
        "message": msg,
    }


@assistant_router.get("/briefing")
async def get_briefing(hours: float = Query(default=72.0, ge=1.0, le=720.0)) -> dict[str, Any]:
    tstore = TaskStore(_db("tasks.db"))
    audit = StructuredAuditLog(_db("audit_events.db"))
    try:
        return build_daily_briefing(
            task_store=tstore,
            events=[],
            audit_log=audit,
            deadline_hours=hours,
        )
    finally:
        tstore.close()
        audit.close()


@assistant_router.get("/tasks")
async def list_tasks(include_done: bool = False) -> dict[str, Any]:
    tstore = TaskStore(_db("tasks.db"))
    try:
        items = tstore.list_tasks(include_done=include_done)
        return {
            "tasks": [
                {
                    "id": t.id,
                    "title": t.title,
                    "area": t.area,
                    "priority": t.priority,
                    "status": t.status,
                    "due_at_utc": t.due_at_utc,
                    "postpone_count": t.postpone_count,
                    "needs_review": t.needs_relevance_check(tstore.postpone_review_threshold),
                    "project": t.project,
                }
                for t in items
            ]
        }
    finally:
        tstore.close()


@assistant_router.post("/tasks")
async def create_task(body: CreateTaskBody) -> dict[str, Any]:
    tstore = TaskStore(_db("tasks.db"))
    audit = StructuredAuditLog(_db("audit_events.db"))
    try:
        rec = tstore.add_task(
            body.title,
            area=body.area,
            priority=body.priority,
            due_at=body.due_at,
            reminder_at=body.reminder_at,
            project=body.project,
            follow_up_minutes=body.follow_up_minutes,
        )
        audit.record(
            event_type="task",
            action="tasks.create",
            initiator="user_pwa",
            status="ok",
            data_accessed=["tasks.db"],
        )
        return {"id": rec.id, "title": rec.title, "priority": rec.priority, "due_at_utc": rec.due_at_utc}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        tstore.close()
        audit.close()


@assistant_router.post("/tasks/{task_id}/done")
async def complete_task(task_id: str) -> dict[str, Any]:
    tstore = TaskStore(_db("tasks.db"))
    audit = StructuredAuditLog(_db("audit_events.db"))
    try:
        rec = tstore.complete_task(task_id)
        if rec is None:
            raise HTTPException(status_code=404, detail="Task not found")
        audit.record(
            event_type="task",
            action="tasks.complete",
            initiator="user_pwa",
            status="ok",
            data_accessed=[f"task:{task_id}"],
        )
        return {"id": rec.id, "status": rec.status}
    finally:
        tstore.close()
        audit.close()


@assistant_router.post("/tasks/{task_id}/postpone")
async def postpone_task(task_id: str, body: PostponeTaskBody) -> dict[str, Any]:
    tstore = TaskStore(_db("tasks.db"))
    try:
        existing = tstore.get_task(task_id)
        if existing is None:
            raise HTTPException(status_code=404, detail="Task not found")
        if body.new_due_at:
            target: str | datetime = body.new_due_at
        elif existing.due_at_utc:
            target = datetime.fromisoformat(existing.due_at_utc) + timedelta(hours=max(1, body.hours))
        else:
            target = datetime.now(timezone.utc) + timedelta(hours=max(1, body.hours))
        res = tstore.postpone_task(task_id, target)
        assert res is not None
        rec, review = res
        return {
            "id": rec.id,
            "due_at_utc": rec.due_at_utc,
            "postpone_count": rec.postpone_count,
            "needs_relevance_check": review,
        }
    finally:
        tstore.close()


@assistant_router.get("/reminders/due")
async def due_reminders() -> dict[str, Any]:
    tstore = TaskStore(_db("tasks.db"))
    try:
        items = tstore.get_due_reminders()
        return {
            "reminders": [
                {
                    "id": r.id,
                    "task_id": r.task_id,
                    "message": r.message,
                    "priority": r.priority,
                    "dismiss_count": r.dismiss_count,
                    "fire_at_utc": r.fire_at_utc,
                }
                for r in items
            ]
        }
    finally:
        tstore.close()


@assistant_router.post("/notifications/{notification_id}/action")
async def notification_action(
    notification_id: str,
    body: NotificationActionBody | None = None,
    action: str | None = Query(default=None),
    device: str | None = Query(default=None),
) -> dict[str, Any]:
    """Two-way sync endpoint for both Android ntfy buttons and the PWA dashboard."""
    chosen_action = (body.action if body else None) or action
    chosen_device = (body.device if body else None) or device or "android"
    if not chosen_action:
        raise HTTPException(status_code=400, detail="'action' is required")
    tstore = TaskStore(_db("tasks.db"))
    router = NotificationRouter(_db("notifications.db"), task_store=tstore)
    try:
        updated = router.record_action(notification_id, chosen_action, device=chosen_device)
        if updated is None:
            raise HTTPException(status_code=404, detail="Notification not found")
        return {
            "id": updated.id,
            "status": updated.status,
            "acted_device": updated.acted_device,
            "action_taken": updated.action_taken,
        }
    finally:
        router.close()
        tstore.close()


@assistant_router.get("/audit/report")
async def audit_report(period: str = Query(default="weekly", pattern="^(weekly|monthly)$")) -> dict[str, Any]:
    audit = StructuredAuditLog(_db("audit_events.db"))
    try:
        return audit.generate_report(period=period)
    finally:
        audit.close()


@assistant_router.get("/browser/playbooks")
async def list_playbooks() -> dict[str, Any]:
    pb_dir = get_config_dir() / "playbooks"
    if not pb_dir.exists():
        return {"playbooks": [], "playbooks_dir": str(pb_dir)}
    names = sorted(p.name for p in pb_dir.iterdir() if p.suffix in {".yaml", ".yml"})
    return {"playbooks": names, "playbooks_dir": str(pb_dir)}


@assistant_router.get("/browser/profiles")
async def list_browser_profiles() -> dict[str, Any]:
    pm = ProfileManager(get_config_dir() / "profiles")
    return {"profiles": pm.list_profiles(), "profiles_dir": str(pm.profiles_root)}


@assistant_router.post("/browser/fetch")
async def browser_fetch(body: BrowserFetchBody) -> dict[str, Any]:
    """Bucket-1 safe SSRF-checked fetch returning clean framed text."""
    url = body.url.strip()
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise HTTPException(status_code=400, detail="Only valid http:// or https:// URLs are allowed.")
    audit = StructuredAuditLog(_db("audit_events.db"))
    try:
        text = fetch_public_page(url)
        audit.record(
            event_type="browser",
            action="browser.fetch",
            initiator="user_pwa",
            status="ok",
            data_accessed=[parsed.netloc],
        )
        return {"url": url, "text": text[:6000]}
    except Exception as exc:
        audit.record(
            event_type="browser",
            action="browser.fetch",
            initiator="user_pwa",
            status="error",
            error=str(exc)[:240],
            data_accessed=[parsed.netloc],
        )
        raise HTTPException(status_code=400, detail=f"Fetch blocked or failed: {exc}") from exc
    finally:
        audit.close()


@assistant_router.post("/browser/open")
async def browser_open_profile(body: BrowserOpenBody) -> dict[str, Any]:
    """Launch an isolated persistent Chromium profile window for manual login / browsing."""
    try:
        profile = validate_profile_name(body.profile)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    url = (body.url or "about:blank").strip()
    if url != "about:blank":
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise HTTPException(status_code=400, detail="Only valid http:// or https:// URLs are allowed.")

    cmd = [sys.executable, "-m", "openjarvis", "browser", "open-profile", profile, "--url", url]
    audit = StructuredAuditLog(_db("audit_events.db"))
    try:
        creationflags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        subprocess.Popen(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=creationflags,
        )
        audit.record(
            event_type="browser",
            action="browser.open_profile",
            initiator="user_pwa",
            status="ok",
            data_accessed=[f"profile:{profile}"],
        )
        return {"status": "launched", "profile": profile, "url": url}
    except Exception as exc:
        audit.record(
            event_type="browser",
            action="browser.open_profile",
            initiator="user_pwa",
            status="error",
            error=str(exc)[:240],
            data_accessed=[f"profile:{profile}"],
        )
        raise HTTPException(status_code=500, detail=f"Failed to launch browser profile: {exc}") from exc
    finally:
        audit.close()


@assistant_router.get("/browser/chrome-profiles")
async def chrome_profiles() -> dict[str, Any]:
    """List display names of real installed Google Chrome profiles (no secrets)."""
    return {"profiles": list_real_chrome_profiles()}


@assistant_router.post("/browser/open-chrome")
async def chrome_open(body: ChromeOpenBody) -> dict[str, Any]:
    """Open a real Google Chrome profile window at a valid HTTP/HTTPS URL."""
    audit = StructuredAuditLog(_db("audit_events.db"))
    try:
        res = open_real_chrome_profile(body.profile_dir.strip(), body.url)
        audit.record(
            event_type="browser",
            action="browser.open_chrome",
            initiator="user_pwa",
            status="ok",
            data_accessed=[f"chrome:{body.profile_dir.strip()}"],
        )
        return res
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        audit.close()


@assistant_router.post("/browser/login-start")
async def browser_login_start(body: BrowserLoginStartBody) -> dict[str, Any]:
    """Start a background vault-backed login session with non-blocking TOTP handoff."""
    try:
        session = _get_login_manager().start_login(
            profile=body.profile,
            url=body.url,
            site_id=body.site_id,
        )
        return session.public_dict()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@assistant_router.get("/browser/login-status/{session_id}")
async def browser_login_status(session_id: str) -> dict[str, Any]:
    session = _get_login_manager().get_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Login session not found.")
    return session.public_dict()


@assistant_router.post("/browser/login-totp/{session_id}")
async def browser_login_totp(session_id: str, body: BrowserLoginTotpBody) -> dict[str, Any]:
    try:
        session = _get_login_manager().submit_totp(session_id, body.code)
        return session.public_dict()
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@assistant_router.post("/browser/login-cancel/{session_id}")
async def browser_login_cancel(session_id: str) -> dict[str, Any]:
    try:
        session = _get_login_manager().cancel_session(session_id)
        return session.public_dict()
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@assistant_router.get("/status")
async def assistant_status() -> dict[str, Any]:
    vault_info = LocalVault(_db("vault")).info()
    hello = WindowsHelloProvider().check_availability_detail()
    return {
        "engine": "ollama",
        "model": "qwen3.5:4b",
        "num_ctx": _default_num_ctx(),
        "voice": {"device": "cpu", "compute_type": "int8", "vram_mib": 0},
        "vault": {
            "initialized": vault_info["initialized"],
            "unlock_providers": vault_info["unlock_providers"],
            "totp_enabled": vault_info["totp_enabled"],
            "risky_totp_stepup": vault_info["risky_totp_stepup"],
            "windows_hello": hello.status,
        },
        "local_only": True,
        "telemetry_enabled": False,
    }


__all__ = ["assistant_router"]
