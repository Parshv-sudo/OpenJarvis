"""Tests for Sprint 7: /v1/assistant/* routes, two-way sync, auth protection, compact select label."""

from __future__ import annotations

import pathlib

from fastapi import FastAPI
from fastapi.testclient import TestClient

from openjarvis.browser_hub import format_compact_elements
from openjarvis.notify import NotificationRouter
from openjarvis.server.assistant_routes import assistant_router
from openjarvis.server.auth_middleware import AuthMiddleware
from openjarvis.tasks import TaskStore


def _make_client(tmp_path: pathlib.Path, monkeypatch, api_key: str = "") -> TestClient:
    monkeypatch.setattr("openjarvis.server.assistant_routes.get_config_dir", lambda: tmp_path)
    app = FastAPI()
    app.include_router(assistant_router)
    if api_key:
        app.add_middleware(AuthMiddleware, api_key=api_key)
    return TestClient(app)


def test_assistant_tasks_briefing_audit_and_two_way_notification_sync(tmp_path: pathlib.Path, monkeypatch) -> None:
    client = _make_client(tmp_path, monkeypatch)

    # Create task deterministically via PWA API.
    r = client.post("/v1/assistant/tasks", json={"title": "DBMS Lab Report", "priority": "urgent"})
    assert r.status_code == 200
    tid = r.json()["id"]

    listing = client.get("/v1/assistant/tasks").json()
    assert len(listing["tasks"]) == 1 and listing["tasks"][0]["id"] == tid

    # Postpone 3x triggers needs_relevance_check.
    client.post(f"/v1/assistant/tasks/{tid}/postpone", json={"hours": 24})
    client.post(f"/v1/assistant/tasks/{tid}/postpone", json={"hours": 24})
    p3 = client.post(f"/v1/assistant/tasks/{tid}/postpone", json={"hours": 24}).json()
    assert p3["needs_relevance_check"] is True

    # Briefing reflects the review task.
    brief = client.get("/v1/assistant/briefing").json()
    assert len(brief["review_tasks"]) == 1

    # Complete task.
    done = client.post(f"/v1/assistant/tasks/{tid}/done")
    assert done.status_code == 200 and done.json()["status"] == "done"

    # Two-way Android ntfy action sync cascades dismiss -> TaskStore follow-up.
    tstore = TaskStore(tmp_path / "tasks.db")
    t2 = tstore.add_task("Join TPO call", reminder_at="2026-12-26T00:00:00+00:00")
    rem = tstore.get_due_reminders()[0]
    tstore.close()

    nrouter = NotificationRouter(tmp_path / "notifications.db")
    nitem = nrouter.enqueue("TPO Call", "Join now", priority="urgent", reminder_id=rem.id)
    nrouter.close()

    act = client.post(f"/v1/assistant/notifications/{nitem.id}/action?action=dismiss&device=android")
    assert act.status_code == 200
    assert act.json()["status"] == "dismissed"
    assert act.json()["acted_device"] == "android"

    tstore2 = TaskStore(tmp_path / "tasks.db")
    assert tstore2.get_reminder(rem.id).dismiss_count == 1  # type: ignore[union-attr]
    tstore2.close()

    # Audit report & status & playbooks endpoints work.
    rep = client.get("/v1/assistant/audit/report?period=weekly").json()
    assert rep["chain_verified"] is True and rep["total_events"] >= 2
    st = client.get("/v1/assistant/status").json()
    assert st["local_only"] is True and st["telemetry_enabled"] is False
    assert st["voice"]["vram_mib"] == 0
    assert st["num_ctx"] == 4096
    pbs = client.get("/v1/assistant/browser/playbooks").json()
    assert pbs["playbooks"] == []


def test_assistant_routes_enforce_api_key_when_configured(tmp_path: pathlib.Path, monkeypatch) -> None:
    client = _make_client(tmp_path, monkeypatch, api_key="test-secret-key")
    assert client.get("/v1/assistant/status").status_code == 401
    ok = client.get("/v1/assistant/status", headers={"Authorization": "Bearer test-secret-key"})
    assert ok.status_code == 200


def test_compact_elements_select_label_format() -> None:
    txt = format_compact_elements(
        "https://portal.college.edu",
        [{"id": 1, "tag": "select", "type": "", "text": "semester", "options": ["Sem 3", "Sem 4*"]}],
    )
    assert '[1] select "semester" options: [Sem 3, Sem 4*]' in txt
