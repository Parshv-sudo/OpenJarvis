"""Tests for Sprint 5: CPU-only RAM voice pipeline, notification router, and sinks."""

from __future__ import annotations

import io
import pathlib
from datetime import datetime, timedelta, timezone

import pytest

from openjarvis.audit_log import StructuredAuditLog
from openjarvis.core.alerts import FailureAlert, FailureAlerter
from openjarvis.notify import (
    NotificationRouter,
    NtfySink,
    TelegramAllowlistSink,
    UserContext,
)
from openjarvis.speech.faster_whisper import FasterWhisperBackend
from openjarvis.tasks import TaskStore
from openjarvis.voice import VoiceAssistantPipeline, VoiceState, match_voice_command


def test_faster_whisper_defaults_cpu_ram_only(monkeypatch: pytest.MonkeyPatch) -> None:
    backend = FasterWhisperBackend()
    assert backend._device == "cpu"
    assert backend._compute_type == "int8"

    captured = {}

    class _FakeSeg:
        text = " check attendance "
        start = 0.0
        end = 1.2

    class _FakeModel:
        def transcribe(self, audio_source, **kwargs):
            captured["source"] = audio_source
            captured["kwargs"] = kwargs
            return [_FakeSeg()], object()

    monkeypatch.setattr(backend, "_ensure_model", lambda: _FakeModel())
    res = backend.transcribe(b"RIFFfakewav", hotwords="VOLP TPO")
    assert isinstance(captured["source"], io.BytesIO)
    assert captured["kwargs"]["vad_filter"] is True
    assert res.text == "check attendance"


def test_voice_router_deterministic_risky_and_llm_fallback() -> None:
    att = match_voice_command("check my attendance for sem 4")
    assert att is not None and att.intent == "check_attendance" and att.args["semester"] == "sem 4"

    tpo = match_voice_command("any new placement drives today?")
    assert tpo is not None and tpo.intent == "check_tpo"

    risky = match_voice_command("send an email to professor")
    assert risky is not None and risky.requires_non_voice_confirm is True

    assert match_voice_command("explain normalization in DBMS with an example") is None


def test_voice_pipeline_mute_pause_echo_guard_and_barge_in() -> None:
    llm_calls = []
    det_calls = []
    tts_events = []

    def _tts(text: str, cancel):
        tts_events.append((text, cancel))

    pipe = VoiceAssistantPipeline(
        stt_transcribe=lambda _b: "what's due today",
        tts_speak=_tts,
        deterministic_handler=lambda i: (det_calls.append(i.intent), "Nothing overdue.")[1],
        llm_handler=lambda t: (llm_calls.append(t), "LLM reply")[1],
    )

    # Risky voice command never executes silently.
    r_risky = pipe.handle_transcript("send an email to prof")
    assert r_risky.route == "needs_confirm"
    assert not llm_calls and not det_calls

    # Deterministic command skips LLM entirely.
    r_det = pipe.handle_transcript("what's due today")
    assert r_det.route == "deterministic" and r_det.spoken is True
    assert not llm_calls and det_calls == ["deadlines"]

    # Mute blocks ambient audio/commands except unmute.
    pipe.handle_transcript("mute mic")
    assert pipe.state == VoiceState.MUTED
    assert pipe.handle_audio_bytes(b"wav").route == "ignored_muted"
    assert pipe.handle_transcript("unmute").route == "deterministic"
    assert pipe.state == VoiceState.IDLE

    # Lecture/call context pauses ambient capture but allows PTT.
    pipe.update_context_pause(in_lecture=True)
    assert pipe.handle_audio_bytes(b"wav", is_ptt=False).route == "ignored_context"
    assert pipe.handle_audio_bytes(b"wav", is_ptt=True).route == "deterministic"
    pipe.update_context_pause(in_lecture=False)

    # Echo guard suppresses ambient mic while speaking; barge-in interrupts.
    pipe._state = VoiceState.SPEAKING
    assert pipe.handle_audio_bytes(b"wav", is_ptt=False).route == "ignored_echo"
    pipe.barge_in()
    assert pipe.state == VoiceState.IDLE


def test_notification_router_context_sync_and_offline_queue(tmp_path: pathlib.Path) -> None:
    now = datetime(2026, 12, 26, 10, 0, tzinfo=timezone.utc)
    delivered: list[str] = []
    voiced: list[str] = []
    alerts: list[FailureAlert] = []
    online = [True]

    def _sink(item):
        if not online[0]:
            return False
        delivered.append(item.title)
        return True

    tstore = TaskStore(tmp_path / "tasks.db")
    task = tstore.add_task("VOLP Lab", reminder_at=now - timedelta(minutes=1), follow_up_minutes=15)
    rem = tstore.get_due_reminders(now=now)[0]

    audit = StructuredAuditLog(tmp_path / "audit.db")
    alerter = FailureAlerter(audit_log=audit, sinks=[alerts.append], stderr_fallback=False)
    router = NotificationRouter(
        tmp_path / "notifications.db",
        sinks=[_sink],
        voice_announce=voiced.append,
        task_store=tstore,
        failure_alerter=alerter,
        offline_retry_seconds=600,
    )

    # Unknown location prompts labeling.
    assert router.check_location_prompt("18.52,73.85") is not None
    router.label_location("18.52,73.85", "College Campus", category="college")
    assert router.check_location_prompt("18.52,73.85") is None

    # Non-urgent in lecture is deferred until next_gap_utc.
    gap = now + timedelta(minutes=45)
    n_lec = router.enqueue(
        "Assignment update",
        "Check portal",
        priority="normal",
        ctx=UserContext(in_lecture=True, next_gap_utc=gap, location_key="18.52,73.85"),
        reminder_id=rem.id,
        now=now,
    )
    assert n_lec.status == "deferred" and n_lec.allow_voice is False
    assert delivered == []

    # Urgent bypasses deferral immediately (no voice when at college location!).
    n_urg = router.enqueue(
        "Interview in 10 min",
        "Join Meet link",
        priority="urgent",
        ctx=UserContext(in_lecture=True, pc_active=True, location_key="18.52,73.85"),
        now=now,
    )
    assert n_urg.status == "delivered" and voiced == []

    # In practical without active phone -> waits for phone.
    n_prac = router.enqueue(
        "Club message",
        "Agenda posted",
        priority="normal",
        ctx=UserContext(in_practical=True, phone_active=False),
        now=now,
    )
    assert n_prac.status == "waiting_phone"
    router.flush(ctx=UserContext(phone_active=False), now=gap)
    assert delivered == ["Interview in 10 min", "Assignment update"]
    router.flush(ctx=UserContext(phone_active=True), now=gap + timedelta(minutes=1))
    assert "Club message" in delivered

    # Two-way sync: dismissing on Android schedules TaskStore follow-up.
    router.record_action(n_lec.id, "dismiss", device="android", now=gap)
    updated_rem = tstore.get_reminder(rem.id)
    assert updated_rem is not None and updated_rem.dismiss_count == 1

    # Offline expiry alerts via FailureAlerter after 10 min window.
    online[0] = False
    n_off = router.enqueue("Sync check", "Retry test", priority="normal", now=now)
    assert n_off.status == "queued"
    res = router.flush(now=now + timedelta(minutes=11))
    assert res["expired"] == 1
    assert len(alerts) == 1

    tstore.close()
    audit.close()
    router.close()


def test_ntfy_actions_and_telegram_allowlist_fail_closed() -> None:
    with pytest.raises(ValueError):
        TelegramAllowlistSink(bot_token="tok", allowed_chat_ids=[])

    tg = TelegramAllowlistSink(bot_token="tok", allowed_chat_ids=["12345"])
    assert tg.is_sender_allowed("12345") is True
    assert tg.is_sender_allowed("99999") is False

    posted = {}

    class _FakeResp:
        status_code = 200

    class _FakeClient:
        def post(self, url, content=None, headers=None):
            posted["url"] = url
            posted["headers"] = headers
            return _FakeResp()

    ntfy = NtfySink(
        server_url="http://100.64.0.10:8080",
        topic="jarvis-private",
        token="secret-tok",
        callback_base_url="http://100.64.0.10:8000",
        http_client=_FakeClient(),
    )
    from openjarvis.notify import NotificationItem

    item = NotificationItem(
        id="ntf_1",
        title="Meeting",
        body="Starts in 15m",
        priority="urgent",
        status="queued",
        deliver_after_utc=None,
        created_at_utc="2026-12-26T10:00:00+00:00",
        expires_at_utc="2026-12-26T10:10:00+00:00",
        delivered_at_utc=None,
        acted_device="",
        action_taken="",
        reminder_id=None,
        allow_voice=False,
        actions=[{"id": "complete", "label": "Done"}, {"id": "snooze_30", "label": "Snooze 30m"}],
    )
    assert ntfy(item) is True
    assert posted["url"] == "http://100.64.0.10:8080/jarvis-private"
    assert posted["headers"]["Authorization"] == "Bearer secret-tok"
    assert "http, Done," in posted["headers"]["Actions"]
