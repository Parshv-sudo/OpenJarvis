"""Real Chrome profile launcher + non-blocking vault login with spoken TOTP handoff.

Security guarantees:
- Zero credentials live inside the repo; ``LocalVault`` stays strictly under
  ``%USERPROFILE%\\.openjarvis\\vault\\`` (AES-256-GCM + DPAPI/Windows Hello).
- Real Chrome profile discovery reads ONLY display names from Chrome's
  ``Local State`` metadata — never cookies, history, or saved passwords.
- Submitted TOTP codes stay in RAM for one fill operation, are cleared right
  after pressing Enter, and are never logged or written to disk.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

from openjarvis.browser_hub.profiles import ProfileManager, validate_profile_name
from openjarvis.security.local_vault import LocalVault

_CHROME_CANDIDATES = (
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
)
_USER_SELECTORS = (
    'input[type="email"]',
    'input[name*="user" i]',
    'input[name*="email" i]',
    'input[name*="login" i]',
    'input[id*="user" i]',
    'input[id*="email" i]',
    'input[autocomplete="username"]',
    'input[type="text"]',
)
_PASS_SELECTORS = ('input[type="password"]',)
_OTP_SELECTORS = (
    'input[autocomplete="one-time-code"]',
    'input[name*="totp" i]',
    'input[name*="otp" i]',
    'input[name*="2fa" i]',
    'input[name*="mfa" i]',
    'input[id*="totp" i]',
    'input[id*="otp" i]',
    'input[placeholder*="otp" i]',
    'input[placeholder*="totp" i]',
    'input[placeholder*="2fa" i]',
    'input[placeholder*="authenticator" i]',
    'input[placeholder*="verification code" i]',
)
_VISIBLE_OTP_TEXT_RE = re.compile(
    r"\b(enter\s+(?:the\s+)?(?:otp|totp|verification\s+code|authenticator\s+code)|two[- ]?factor\s+authentication|google\s+authenticator)\b",
    re.I,
)
_OTP_CODE_RE = re.compile(r"^\d{4,10}$")


def find_chrome_exe() -> str | None:
    local = os.environ.get("LOCALAPPDATA", "")
    candidates = list(_CHROME_CANDIDATES)
    if local:
        candidates.append(str(Path(local) / "Google" / "Chrome" / "Application" / "chrome.exe"))
    for path in candidates:
        if Path(path).is_file():
            return path
    return None


def list_real_chrome_profiles() -> list[dict[str, str]]:
    """Return display names & folder IDs from Chrome Local State (no secrets)."""
    local = os.environ.get("LOCALAPPDATA", "")
    if not local:
        return []
    state_path = Path(local) / "Google" / "Chrome" / "User Data" / "Local State"
    if not state_path.is_file():
        return []
    try:
        raw = json.loads(state_path.read_text(encoding="utf-8"))
        cache = raw.get("profile", {}).get("info_cache", {})
        result: list[dict[str, str]] = []
        for folder, meta in cache.items():
            if not isinstance(meta, dict):
                continue
            result.append(
                {
                    "profile_dir": str(folder),
                    "name": str(meta.get("name") or folder),
                }
            )
        return sorted(result, key=lambda item: (item["name"].lower(), item["profile_dir"]))
    except Exception:
        return []


def open_real_chrome_profile(profile_dir: str, url: str) -> dict[str, str]:
    """Launch real Google Chrome on an existing profile folder at *url*."""
    chrome = find_chrome_exe()
    if not chrome:
        raise FileNotFoundError("Google Chrome executable was not found.")
    allowed_dirs = {p["profile_dir"] for p in list_real_chrome_profiles()}
    if profile_dir not in allowed_dirs:
        raise ValueError(f"Unknown Chrome profile directory: {profile_dir!r}")
    clean_url = (url or "about:blank").strip()
    if clean_url != "about:blank":
        parsed = urlparse(clean_url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("Only valid http:// or https:// URLs are allowed.")
    subprocess.Popen(
        [chrome, f"--profile-directory={profile_dir}", clean_url],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return {"status": "launched", "profile_dir": profile_dir, "url": clean_url}


def _find_visible(page: Any, selectors: tuple[str, ...]) -> Any | None:
    for sel in selectors:
        try:
            loc = page.locator(sel)
            if loc.count() > 0:
                first = loc.first
                if first.is_visible():
                    return first
        except Exception:
            continue
    return None


@dataclass
class LoginSession:
    session_id: str
    profile: str
    site_id: str
    url: str
    status: str = "starting"  # starting | signing_in | totp_required | submitting_totp | logged_in | failed | cancelled
    message: str = "Opening Chrome profile..."
    created_at: float = field(default_factory=time.time)
    _totp_event: threading.Event = field(default_factory=threading.Event, repr=False)
    _totp_value: str | None = field(default=None, repr=False)
    _cancelled: bool = field(default=False, repr=False)

    def public_dict(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "profile": self.profile,
            "site_id": self.site_id,
            "url": self.url,
            "status": self.status,
            "message": self.message,
        }


class BrowserLoginManager:
    """Runs isolated Playwright vault logins with non-blocking TOTP handoff."""

    def __init__(
        self,
        *,
        profiles_dir: Path,
        vault_dir: Path,
        audit_fn: Callable[[str, str, str], None] | None = None,
        totp_timeout_sec: float = 180.0,
    ) -> None:
        self._profiles_dir = Path(profiles_dir)
        self._vault_dir = Path(vault_dir)
        self._audit_fn = audit_fn
        self._totp_timeout_sec = totp_timeout_sec
        self._lock = threading.Lock()
        self._sessions: dict[str, LoginSession] = {}

    def start_login(self, *, profile: str, url: str, site_id: str) -> LoginSession:
        safe_profile = validate_profile_name(profile)
        parsed = urlparse((url or "").strip())
        if parsed.scheme != "https" or not parsed.netloc:
            raise ValueError("Auto-login requires a valid https:// URL.")
        clean_site = (site_id or "").strip()
        if not clean_site:
            raise ValueError("site_id is required.")

        session = LoginSession(
            session_id=uuid.uuid4().hex[:12],
            profile=safe_profile,
            site_id=clean_site,
            url=url.strip(),
        )
        with self._lock:
            self._sessions[session.session_id] = session

        t = threading.Thread(
            target=self._run_session,
            args=(session,),
            name=f"aura-login-{session.session_id}",
            daemon=True,
        )
        t.start()
        return session

    def get_session(self, session_id: str) -> LoginSession | None:
        with self._lock:
            return self._sessions.get(session_id)

    def submit_totp(self, session_id: str, code: str) -> LoginSession:
        session = self.get_session(session_id)
        if session is None:
            raise KeyError("Login session not found.")
        cleaned = (code or "").strip().replace(" ", "")
        if not _OTP_CODE_RE.match(cleaned):
            raise ValueError("TOTP code must be 4-10 digits.")
        if session.status != "totp_required":
            raise RuntimeError(f"Session is not waiting for TOTP (status={session.status}).")
        session._totp_value = cleaned
        session.status = "submitting_totp"
        session.message = "Submitting verification code..."
        session._totp_event.set()
        return session

    def cancel_session(self, session_id: str) -> LoginSession:
        session = self.get_session(session_id)
        if session is None:
            raise KeyError("Login session not found.")
        session._cancelled = True
        session.status = "cancelled"
        session.message = "Login cancelled."
        session._totp_event.set()
        return session

    def _audit(self, action: str, status: str, err: str = "") -> None:
        if self._audit_fn is not None:
            try:
                self._audit_fn(action, status, err)
            except Exception:
                pass

    def _run_session(self, session: LoginSession) -> None:
        vault = LocalVault(self._vault_dir)
        pw = None
        ctx = None
        try:
            if not vault.is_initialized:
                session.status = "failed"
                session.message = "Vault is not initialized yet. Run `jarvis vault init --with-recovery`."
                return

            session.message = "Waiting for Windows Hello vault unlock..."
            token = vault.unlock(reason=f"Sign in to {session.site_id}")
            cred = vault.get_for_domain(session.site_id, session.url, session_token=token)
            vault.lock()

            session.status = "signing_in"
            session.message = f"Opening '{session.profile}' Chrome profile..."
            pm = ProfileManager(self._profiles_dir)
            pw, ctx = pm.launch_persistent(session.profile, headless=False, timeout_ms=30000)
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            page.goto(session.url, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(1200)

            pass_input = _find_visible(page, _PASS_SELECTORS)
            if pass_input is not None:
                user_input = _find_visible(page, _USER_SELECTORS)
                if user_input is not None:
                    user_input.fill(cred.username.expose())
                pass_input.fill(cred.password.expose())
                pass_input.press("Enter")
                page.wait_for_timeout(2000)
                try:
                    page.wait_for_load_state("domcontentloaded", timeout=10000)
                except Exception:
                    pass

            # Check whether a REAL visible TOTP/OTP field appeared after hitting Enter.
            # Never scan raw page.content() HTML — JS bundles and hidden templates
            # frequently contain words like "otp"/"2fa" and cause false positives on
            # password-only portals (such as learner.vierp.in).
            otp_input = _find_visible(page, _OTP_SELECTORS)
            still_on_password = _find_visible(page, _PASS_SELECTORS) is not None
            visible_text = ""
            if otp_input is None and not still_on_password:
                try:
                    visible_text = str(page.locator("body").inner_text(timeout=3000) or "")
                except Exception:
                    visible_text = ""
            if otp_input is not None or (not still_on_password and _VISIBLE_OTP_TEXT_RE.search(visible_text)):
                session.status = "totp_required"
                session.message = "Please enter your TOTP code."
                got = session._totp_event.wait(timeout=self._totp_timeout_sec)
                if session._cancelled:
                    return
                if not got or not session._totp_value:
                    session.status = "failed"
                    session.message = "TOTP entry timed out."
                    self._audit(f"browser.login.{session.site_id}", "error", "totp_timeout")
                    return
                code = session._totp_value
                session._totp_value = None  # wipe immediately from RAM
                otp_box = _find_visible(page, _OTP_SELECTORS)
                if otp_box is None:
                    session.status = "failed"
                    session.message = "Could not find the TOTP input field on the page."
                    return
                otp_box.fill(code)
                otp_box.press("Enter")
                del code
                page.wait_for_timeout(2500)

            if session._cancelled:
                return
            session.status = "logged_in"
            session.message = f"Signed in on '{session.profile}' profile ({session.url})."
            self._audit(f"browser.login.{session.site_id}", "ok")
            # Keep the visible window briefly so the user can inspect or take over cleanly.
            time.sleep(3)
        except Exception as exc:
            session._totp_value = None
            session.status = "failed"
            session.message = str(exc)[:240]
            self._audit(f"browser.login.{session.site_id}", "error", session.message)
        finally:
            try:
                vault.lock()
            except Exception:
                pass
            if ctx is not None:
                try:
                    ctx.close()
                except Exception:
                    pass
            if pw is not None:
                try:
                    pw.stop()
                except Exception:
                    pass


__all__ = [
    "BrowserLoginManager",
    "LoginSession",
    "find_chrome_exe",
    "list_real_chrome_profiles",
    "open_real_chrome_profile",
]
