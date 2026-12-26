"""Tests for Sprint 2: local_vault, pluggable auth, and 3-tier ApprovalGate."""

from __future__ import annotations

import pathlib
import sys
import time
from typing import Any

import pyotp
import pytest

from openjarvis.core.types import ToolCall, ToolResult
from openjarvis.security.approval_gate import (
    ApprovalDecision,
    ApprovalGate,
    ApprovalRequest,
    ApprovalTier,
    scrub_details,
)
from openjarvis.security.local_vault import (
    AuthDeniedError,
    AuthProvider,
    AuthResult,
    DomainMismatchError,
    EphemeralSessionManager,
    LocalVault,
    SecretValue,
    SessionLockedError,
    TOTPProvider,
    VaultCorruptedError,
    WindowsHelloProvider,
    is_dpapi_available,
    protect_bytes,
    unprotect_bytes,
)
from openjarvis.tools._stubs import BaseTool, ToolExecutor, ToolSpec
from openjarvis.tools.proactive_tools import RecordDecisionTool


class _FakeHello(AuthProvider):
    provider_id = "windows_hello"

    def __init__(self, ok: bool = True) -> None:
        self.ok = ok
        self.calls = 0

    def is_available(self) -> bool:
        return True

    def verify(self, reason: str, *, require_fresh: bool = False) -> AuthResult:
        self.calls += 1
        if self.ok:
            return AuthResult(True, self.provider_id, "VERIFIED")
        return AuthResult(False, self.provider_id, "CANCELED", "User canceled")


class _DummyTool(BaseTool):
    def __init__(self, name: str, requires_confirmation: bool = False) -> None:
        self._name = name
        self._req = requires_confirmation
        self.runs = 0

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name=self._name,
            description=f"Dummy {self._name}",
            parameters={"type": "object", "properties": {}},
            requires_confirmation=self._req,
        )

    def execute(self, **params: Any) -> ToolResult:
        self.runs += 1
        return ToolResult(tool_name=self._name, content=f"ran:{self._name}", success=True)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows DPAPI only")
def test_dpapi_roundtrip() -> None:
    assert is_dpapi_available()
    secret = b"0123456789abcdef0123456789abcdef"
    blob = protect_bytes(secret)
    assert blob != secret
    assert secret not in blob
    assert unprotect_bytes(blob) == secret


@pytest.mark.skipif(sys.platform != "win32", reason="Windows Hello helper only")
def test_windows_hello_helper_available() -> None:
    provider = WindowsHelloProvider()
    assert provider.helper_path.exists()
    detail = provider.check_availability_detail()
    assert detail.status == "AVAILABLE"
    assert detail.ok is True


def test_secret_value_redacts_str_and_repr() -> None:
    s = SecretValue("super-secret-password")
    assert str(s) == "<REDACTED>"
    assert repr(s) == "<REDACTED>"
    assert s.expose() == "super-secret-password"
    scrubbed = scrub_details({"password": "abc", "nested": {"api_key": "xyz", "ok": s, "course": "DBMS"}})
    assert scrubbed == {"password": "<REDACTED>", "nested": {"api_key": "<REDACTED>", "ok": "<REDACTED>", "course": "DBMS"}}


def test_ephemeral_session_lock_and_expiry() -> None:
    mgr = EphemeralSessionManager(idle_timeout_seconds=0.05, max_lifetime_seconds=1.0)
    key = b"K" * 32
    tok = mgr.unlock(key, providers_used=("windows_hello",))
    assert mgr.is_unlocked
    assert mgr.get_master_key(tok) == key
    with pytest.raises(SessionLockedError):
        mgr.get_master_key("wrong-token")

    mgr.lock()
    assert not mgr.is_unlocked
    with pytest.raises(SessionLockedError):
        mgr.get_master_key(tok)

    tok2 = mgr.unlock(key, providers_used=("windows_hello",))
    time.sleep(0.08)
    assert not mgr.is_unlocked
    with pytest.raises(SessionLockedError):
        mgr.get_master_key(tok2)


def test_totp_anti_replay_and_lockout() -> None:
    now = [1_700_000_010.0]
    seed = TOTPProvider.generate_secret()
    totp = TOTPProvider(seed, max_attempts=3, lockout_seconds=60.0, clock=lambda: now[0])
    code = pyotp.TOTP(seed).at(now[0])

    # First use succeeds.
    assert totp.verify_code(code, require_fresh=True).ok is True
    # Replaying same code in same timestep fails.
    replay = totp.verify_code(code, require_fresh=True)
    assert replay.ok is False
    assert replay.status == "REPLAYED_CODE"

    # Next 30s window works.
    now[0] += 30.0
    next_code = pyotp.TOTP(seed).at(now[0])
    assert totp.verify_code(next_code, require_fresh=True).ok is True

    # 3 wrong attempts trigger lockout.
    assert totp.verify_code("000000").status == "INVALID_CODE"
    assert totp.verify_code("000000").status == "INVALID_CODE"
    locked = totp.verify_code("000000")
    assert locked.ok is False
    assert locked.status == "LOCKED_OUT"
    # Even a valid code is rejected while locked out.
    now[0] += 30.0
    assert totp.verify_code(pyotp.TOTP(seed).at(now[0])).status == "LOCKED_OUT"


def test_vault_encrypt_domain_pin_and_tamper_fails_loudly(tmp_path: pathlib.Path) -> None:
    hello = _FakeHello(ok=True)
    v = LocalVault(
        tmp_path / "vault",
        protect_fn=lambda b: b"WRAP:" + b[::-1],
        unprotect_fn=lambda b: b[5:][::-1],
        hello_provider=hello,
    )
    tok = v.init_vault(unlock_providers=["windows_hello"], recovery_passphrase="correct-horse-battery-staple")
    # Plaintext .vault_key must never exist.
    assert not (v.vault_dir / ".vault_key").exists()
    assert v.vault_path.exists()

    v.set_site_credential(
        session_token=tok,
        site_id="college_portal",
        label="College Attendance",
        allowed_domains=["portal.college.edu"],
        username="student@college.edu",
        password="my-portal-password-123",
    )
    assert b"my-portal-password-123" not in v.vault_path.read_bytes()

    # Exact HTTPS match succeeds and wraps secrets.
    cred = v.get_for_domain("college_portal", "https://portal.college.edu/login", session_token=tok)
    assert str(cred.password) == "<REDACTED>"
    assert cred.password.expose() == "my-portal-password-123"

    # HTTP downgrade, spoofed suffix, subdomain, and userinfo URLs all fail closed.
    for bad_url in (
        "http://portal.college.edu/login",
        "https://portal.college.edu.evil.com/login",
        "https://evil-portal.college.edu/login",
        "https://portal.college.edu@evil.com/login",
    ):
        with pytest.raises(DomainMismatchError):
            v.get_for_domain("college_portal", bad_url, session_token=tok)

    # list_metadata never reveals secrets.
    meta = v.list_metadata(session_token=tok)
    assert "my-portal-password-123" not in repr(meta)
    assert meta["sites"][0]["allowed_domains"] == ["portal.college.edu"]

    # Recovery passphrase works when locked.
    v.lock()
    with pytest.raises(AuthDeniedError):
        v.unlock_with_recovery("wrong-passphrase-123")
    rec_tok = v.unlock_with_recovery("correct-horse-battery-staple")
    assert v.get_for_domain("college_portal", "https://portal.college.edu/", session_token=rec_tok).username.expose() == "student@college.edu"

    # Windows Hello denial blocks unlock.
    v.lock()
    hello.ok = False
    with pytest.raises(AuthDeniedError):
        v.unlock()

    # Tampering vault.enc raises VaultCorruptedError (never silently returns {}).
    raw = bytearray(v.vault_path.read_bytes())
    raw[-1] ^= 0xFF
    v.vault_path.write_bytes(bytes(raw))
    hello.ok = True
    with pytest.raises(VaultCorruptedError):
        v.unlock()


def test_vault_totp_unlock_integration(tmp_path: pathlib.Path) -> None:
    hello = _FakeHello(ok=True)
    v = LocalVault(
        tmp_path / "vault_totp",
        protect_fn=lambda b: b[::-1],
        unprotect_fn=lambda b: b[::-1],
        hello_provider=hello,
    )
    tok = v.init_vault()
    totp_enrolled = v.enable_totp(session_token=tok, enable_as_unlock=True, enable_for_risky_stepup=True)
    seed = totp_enrolled._secret_b32
    v.lock()

    code = pyotp.TOTP(seed).now()
    tok2 = v.unlock(totp_code=code)
    assert v.session.is_unlocked
    v.lock()
    # Replaying the exact same TOTP code right away must be blocked.
    with pytest.raises(AuthDeniedError):
        v.unlock(totp_code=code)
    del tok2


def test_approval_gate_three_tiers_and_stepup() -> None:
    seen: list[ApprovalRequest] = []
    seed = TOTPProvider.generate_secret()
    now = [1_700_000_010.0]
    code_holder = [pyotp.TOTP(seed).at(now[0])]
    totp = TOTPProvider(
        seed,
        code_prompt_fn=lambda _msg: code_holder[0],
        clock=lambda: now[0],
    )

    gate = ApprovalGate(
        confirm_fn=lambda req: (seen.append(req), True)[1],
        stepup_provider=totp,
    )

    # Tier 1: auto-allowed without prompting.
    r1 = gate.request_approval(ApprovalRequest("t1", "web_search", ApprovalTier.SAFE, "web", "search"))
    assert r1.allowed and not seen

    # Tier 2: prompts once, cached ONLY for task_id, wiped by end_task().
    r2a = gate.request_approval(ApprovalRequest("t1", "browser_click", ApprovalTier.TASK_SCOPED, "portal.college.edu", "click Academics"))
    assert r2a.allowed and len(seen) == 1
    gate.approve_task_scope("t1", "browser_click", "portal.college.edu")
    r2b = gate.request_approval(ApprovalRequest("t1", "browser_click", ApprovalTier.TASK_SCOPED, "portal.college.edu", "click Attendance"))
    assert r2b.allowed and r2b.cached_for_task and len(seen) == 1
    # Different task is NOT cached.
    r2c = gate.request_approval(ApprovalRequest("t2", "browser_click", ApprovalTier.TASK_SCOPED, "portal.college.edu", "click"))
    assert r2c.allowed and not r2c.cached_for_task and len(seen) == 2
    gate.end_task("t1")
    r2d = gate.request_approval(ApprovalRequest("t1", "browser_click", ApprovalTier.TASK_SCOPED, "portal.college.edu", "click again"))
    assert r2d.allowed and not r2d.cached_for_task and len(seen) == 3

    # Tier 3: ALWAYS prompts, scrubs secrets, requires fresh TOTP.
    r3a = gate.request_approval(
        ApprovalRequest(
            "t1",
            "shell_exec",
            ApprovalTier.RISKY,
            "cmd",
            "run command",
            details={"password": "leak", "cmd": "dir"},
        )
    )
    assert r3a.allowed and len(seen) == 4
    assert seen[-1].details["password"] == "<REDACTED>"

    # Replaying same TOTP for second Tier-3 action MUST fail step-up.
    r3b = gate.request_approval(ApprovalRequest("t1", "shell_exec", ApprovalTier.RISKY, "cmd", "run again"))
    assert not r3b.allowed and r3b.decision == ApprovalDecision.STEPUP_FAILED

    # Fail closed with no callback.
    no_cb_gate = ApprovalGate(confirm_fn=None)
    assert not no_cb_gate.request_approval(ApprovalRequest("t1", "file_write", ApprovalTier.RISKY, "a.txt", "write")).allowed

    # Fail closed if callback raises or returns non-bool truthy value.
    bad_gate = ApprovalGate(confirm_fn=lambda _r: "yes")  # type: ignore[arg-type, return-value]
    assert not bad_gate.request_approval(ApprovalRequest("t1", "file_write", ApprovalTier.RISKY, "a.txt", "write")).allowed


def test_tool_executor_and_no_hardcoded_auto_approve() -> None:
    safe_tool = _DummyTool("calculator")
    risky_tool = _DummyTool("file_write", requires_confirmation=False)
    exec_no_cb = ToolExecutor(tools=[safe_tool, risky_tool], interactive=False, confirm_callback=None)

    assert exec_no_cb.execute(ToolCall(id="1", name="calculator", arguments="{}")).success is True
    assert safe_tool.runs == 1
    res_risky = exec_no_cb.execute(ToolCall(id="2", name="file_write", arguments="{}"))
    assert res_risky.success is False
    assert risky_tool.runs == 0

    # RecordDecisionTool must never self-approve.
    rd = RecordDecisionTool()
    rd_res = rd.execute(action_id="a1", approved=True, remember=True)
    assert rd_res.success is False
    assert rd_res.metadata.get("blocked") is True

    # Confirm zero hardcoded lambda _prompt: True bypasses exist in server/agent code.
    src_root = pathlib.Path(__file__).resolve().parents[2] / "src" / "openjarvis"
    hits = []
    for path in src_root.rglob("*.py"):
        text = path.read_text(encoding="utf-8", errors="replace")
        if "lambda _prompt: True" in text or "lambda prompt: True" in text:
            hits.append(str(path.relative_to(src_root)))
    assert hits == [], f"Unexpected auto-approve lambdas remain: {hits}"
