"""Tests for Sprint 7: /v1/assistant/* routes, two-way sync, auth protection, compact select label."""

from __future__ import annotations

import pathlib

from fastapi import FastAPI
from fastapi.testclient import TestClient

from openjarvis.browser_hub import format_compact_elements
from openjarvis.notify import NotificationRouter
from openjarvis.server.assistant_routes import assistant_router
from openjarvis.server.auth_middleware import AuthMiddleware
from openjarvis.server.middleware import SECURITY_HEADERS, create_security_middleware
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


def test_voice_route_deterministic_risky_and_llm(tmp_path: pathlib.Path, monkeypatch) -> None:
    client = _make_client(tmp_path, monkeypatch)

    att = client.post("/v1/assistant/voice/route", json={"text": "check attendance for sem 4"})
    assert att.status_code == 200
    att_body = att.json()
    assert att_body["route"] == "deterministic"
    assert att_body["intent"] == "check_attendance"
    assert att_body["args"] == {"semester": "sem 4"}
    assert att_body["requires_non_voice_confirm"] is False

    due = client.post("/v1/assistant/voice/route", json={"text": "what's due"})
    assert due.status_code == 200
    due_body = due.json()
    assert due_body["route"] == "deterministic"
    assert due_body["intent"] == "deadlines"
    assert "0 deadline(s)" in due_body["message"]

    risky = client.post("/v1/assistant/voice/route", json={"text": "send an email to professor"})
    assert risky.status_code == 200
    risky_body = risky.json()
    assert risky_body["route"] == "needs_confirm"
    assert risky_body["intent"] == "send_email"
    assert risky_body["requires_non_voice_confirm"] is True

    llm = client.post("/v1/assistant/voice/route", json={"text": "explain TCP congestion control"})
    assert llm.status_code == 200
    llm_body = llm.json()
    assert llm_body["route"] == "llm"
    assert llm_body["intent"] is None
    assert llm_body["requires_non_voice_confirm"] is False


def test_security_headers_csp_allows_bundled_data_fonts_and_images(tmp_path: pathlib.Path, monkeypatch) -> None:
    csp = SECURITY_HEADERS["Content-Security-Policy"]
    assert "font-src 'self' data:" in csp
    assert "img-src 'self' data: blob:" in csp

    monkeypatch.setattr("openjarvis.server.assistant_routes.get_config_dir", lambda: tmp_path)
    app = FastAPI()
    sec_mw = create_security_middleware()
    assert sec_mw is not None
    app.add_middleware(sec_mw)
    app.include_router(assistant_router)
    client = TestClient(app)
    resp = client.get("/v1/assistant/status")
    assert resp.status_code == 200
    resp_csp = resp.headers["Content-Security-Policy"]
    assert "font-src 'self' data:" in resp_csp
    assert "img-src 'self' data: blob:" in resp_csp


def test_browser_profiles_fetch_and_open_routes(tmp_path: pathlib.Path, monkeypatch) -> None:
    client = _make_client(tmp_path, monkeypatch)

    profs = client.get("/v1/assistant/browser/profiles")
    assert profs.status_code == 200
    assert profs.json()["profiles"] == []

    # Invalid URL scheme blocked on fetch
    bad_fetch = client.post("/v1/assistant/browser/fetch", json={"url": "file:///etc/passwd"})
    assert bad_fetch.status_code == 400

    # Mock fetch_public_page for deterministic unit test
    monkeypatch.setattr(
        "openjarvis.server.assistant_routes.fetch_public_page",
        lambda url: f"[untrusted_web] fetched {url}",
    )
    ok_fetch = client.post("/v1/assistant/browser/fetch", json={"url": "https://example.com"})
    assert ok_fetch.status_code == 200
    assert "fetched https://example.com" in ok_fetch.json()["text"]

    # Invalid profile name blocked on open
    bad_open = client.post("/v1/assistant/browser/open", json={"profile": "../bad", "url": "https://example.com"})
    assert bad_open.status_code == 400

    # Valid open launches mocked Popen without spawning real browser
    launched: list[list[str]] = []
    monkeypatch.setattr(
        "openjarvis.server.assistant_routes.subprocess.Popen",
        lambda cmd, **kwargs: launched.append(cmd),
    )
    ok_open = client.post("/v1/assistant/browser/open", json={"profile": "college", "url": "https://example.com"})
    assert ok_open.status_code == 200
    assert ok_open.json()["status"] == "launched"
    assert ok_open.json()["profile"] == "college"
    assert launched and "open-profile" in launched[0]


def test_real_chrome_profiles_and_nonblocking_totp_routes(tmp_path: pathlib.Path, monkeypatch) -> None:
    from openjarvis.browser_hub.chrome_login import BrowserLoginManager, LoginSession

    client = _make_client(tmp_path, monkeypatch)

    monkeypatch.setattr(
        "openjarvis.server.assistant_routes.list_real_chrome_profiles",
        lambda: [{"profile_dir": "Profile 5", "name": "vit.edu"}],
    )
    cp = client.get("/v1/assistant/browser/chrome-profiles")
    assert cp.status_code == 200
    assert cp.json()["profiles"] == [{"profile_dir": "Profile 5", "name": "vit.edu"}]

    opened: list[tuple[str, str]] = []
    monkeypatch.setattr(
        "openjarvis.server.assistant_routes.open_real_chrome_profile",
        lambda d, u: opened.append((d, u)) or {"status": "launched", "profile_dir": d, "url": u},
    )
    oc = client.post(
        "/v1/assistant/browser/open-chrome",
        json={"profile_dir": "Profile 5", "url": "https://tpo.vierp.in"},
    )
    assert oc.status_code == 200
    assert opened == [("Profile 5", "https://tpo.vierp.in")]

    # Non-blocking TOTP handoff lifecycle via BrowserLoginManager
    mgr = BrowserLoginManager(profiles_dir=tmp_path / "profiles", vault_dir=tmp_path / "vault")
    fake = LoginSession(
        session_id="abc123",
        profile="tpo",
        site_id="tpo_portal",
        url="https://tpo.vierp.in",
        status="totp_required",
        message="Please enter your TOTP code.",
    )
    mgr._sessions["abc123"] = fake
    monkeypatch.setattr("openjarvis.server.assistant_routes._get_login_manager", lambda: mgr)

    st = client.get("/v1/assistant/browser/login-status/abc123")
    assert st.status_code == 200
    assert st.json()["status"] == "totp_required"

    # Reject non-numeric TOTP
    bad = client.post("/v1/assistant/browser/login-totp/abc123", json={"code": "abcd"})
    assert bad.status_code == 400

    # Accept numeric TOTP and signal event immediately
    ok = client.post("/v1/assistant/browser/login-totp/abc123", json={"code": "123456"})
    assert ok.status_code == 200
    assert ok.json()["status"] == "submitting_totp"
    assert fake._totp_event.is_set() is True

    # Cancel cleans up state
    cn = client.post("/v1/assistant/browser/login-cancel/abc123")
    assert cn.status_code == 200
    assert cn.json()["status"] == "cancelled"
