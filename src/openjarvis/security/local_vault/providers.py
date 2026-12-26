"""Pluggable authentication providers for local_vault.

- ``WindowsHelloProvider`` (default): invokes the compiled .NET 8 helper exe
  calling ``UserConsentVerifierInterop.RequestVerificationForWindowAsync``.
- ``TOTPProvider`` (connectable): RFC 6238 6-digit authenticator verification
  with rate-limiting, lockout, and strict anti-replay timestep tracking.
  Never used directly as an offline encryption key.
- ``PassphraseRecoveryProvider`` (optional recovery): scrypt + AES-256-GCM
  wrapper for the same 256-bit vault master key.
"""

from __future__ import annotations

import base64
import hmac
import json
import os
import secrets
import subprocess
import sys
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Optional

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

_RECOVERY_AAD = b"OJV1|recovery|v1"
_SCRYPT_N = 2**15
_SCRYPT_R = 8
_SCRYPT_P = 1


@dataclass(frozen=True)
class AuthResult:
    ok: bool
    provider: str
    status: str
    message: str = ""


class AuthProvider(ABC):
    """Interface implemented by all pluggable vault unlock/step-up providers."""

    provider_id: str

    @abstractmethod
    def is_available(self) -> bool:
        """Return True if this provider can currently run on this host."""

    @abstractmethod
    def verify(self, reason: str, *, require_fresh: bool = False) -> AuthResult:
        """Perform user verification and return an AuthResult."""


def default_hello_helper_path() -> Path:
    """Locate the compiled Windows Hello helper executable."""
    env_override = os.environ.get("OPENJARVIS_HELLO_HELPER", "").strip()
    if env_override:
        return Path(env_override)
    repo_root = Path(__file__).resolve().parents[4]
    candidates = [
        repo_root
        / "native"
        / "windows_hello"
        / "bin"
        / "Release"
        / "net8.0-windows10.0.19041.0"
        / "WindowsHelloHelper.exe",
        repo_root
        / "native"
        / "windows_hello"
        / "bin"
        / "Debug"
        / "net8.0-windows10.0.19041.0"
        / "WindowsHelloHelper.exe",
    ]
    for path in candidates:
        if path.exists():
            return path
    return candidates[0]


class WindowsHelloProvider(AuthProvider):
    """Gate vault unlock or risky actions using native Windows Hello."""

    provider_id = "windows_hello"

    def __init__(
        self,
        helper_path: Path | str | None = None,
        *,
        timeout_seconds: float = 60.0,
    ) -> None:
        self._helper_path = Path(helper_path) if helper_path else default_hello_helper_path()
        self._timeout = float(timeout_seconds)

    @property
    def helper_path(self) -> Path:
        return self._helper_path

    def check_availability_detail(self) -> AuthResult:
        if sys.platform != "win32":
            return AuthResult(False, self.provider_id, "UNSUPPORTED_OS", "Windows only.")
        if not self._helper_path.exists():
            return AuthResult(
                False,
                self.provider_id,
                "HELPER_MISSING",
                f"Windows Hello helper not found at {self._helper_path}",
            )
        try:
            proc = subprocess.run(
                [str(self._helper_path), "--check"],
                capture_output=True,
                text=True,
                timeout=15.0,
                shell=False,
            )
        except Exception as exc:
            return AuthResult(False, self.provider_id, "CHECK_ERROR", str(exc))
        status = (proc.stdout or proc.stderr or "").strip() or "UNKNOWN"
        ok = proc.returncode == 0 and status == "AVAILABLE"
        return AuthResult(ok, self.provider_id, status, "" if ok else status)

    def is_available(self) -> bool:
        return self.check_availability_detail().ok

    def verify(self, reason: str, *, require_fresh: bool = False) -> AuthResult:
        del require_fresh  # Every Windows Hello call prompts interactively.
        if sys.platform != "win32":
            return AuthResult(False, self.provider_id, "UNSUPPORTED_OS", "Windows only.")
        if not self._helper_path.exists():
            return AuthResult(
                False,
                self.provider_id,
                "HELPER_MISSING",
                f"Windows Hello helper not found at {self._helper_path}",
            )
        safe_reason = " ".join((reason or "Verify your identity").split())[:160]
        try:
            proc = subprocess.run(
                [str(self._helper_path), "--prompt", safe_reason],
                capture_output=True,
                text=True,
                timeout=self._timeout,
                shell=False,
            )
        except subprocess.TimeoutExpired:
            return AuthResult(False, self.provider_id, "TIMEOUT", "Windows Hello timed out.")
        except Exception as exc:
            return AuthResult(False, self.provider_id, "EXEC_ERROR", str(exc))

        status = (proc.stdout or proc.stderr or "").strip().splitlines()
        code = status[-1].strip() if status else "UNKNOWN"
        if proc.returncode == 0 and code == "VERIFIED":
            return AuthResult(True, self.provider_id, "VERIFIED")
        return AuthResult(False, self.provider_id, code, f"Windows Hello returned {code}")


class TOTPProvider(AuthProvider):
    """RFC 6238 authenticator-app provider with lockout and anti-replay.

    Designed for live daemon unlock and Tier-3 risky step-up confirmation.
    NOT used as an offline encryption key for ``vault.enc``.
    """

    provider_id = "totp"

    def __init__(
        self,
        secret_b32: str,
        *,
        code_prompt_fn: Callable[[str], str] | None = None,
        issuer: str = "OpenJarvis-Local",
        account_name: str = "owner",
        max_attempts: int = 3,
        lockout_seconds: float = 300.0,
        interval: int = 30,
        valid_window: int = 1,
        state_reader: Callable[[], dict[str, Any]] | None = None,
        state_writer: Callable[[dict[str, Any]], None] | None = None,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self._secret_b32 = secret_b32.strip().replace(" ", "")
        self._code_prompt_fn = code_prompt_fn
        self._issuer = issuer
        self._account_name = account_name
        self._max_attempts = max(1, int(max_attempts))
        self._lockout_seconds = float(lockout_seconds)
        self._interval = int(interval)
        self._valid_window = int(valid_window)
        self._state_reader = state_reader
        self._state_writer = state_writer
        self._clock = clock or time.time
        self._memory_state: dict[str, Any] = {
            "failed_attempts": 0,
            "locked_until": 0.0,
            "last_used_timestep": -1,
        }

    @staticmethod
    def generate_secret() -> str:
        import pyotp

        return pyotp.random_base32()

    def provisioning_uri(self) -> str:
        import pyotp

        return pyotp.TOTP(self._secret_b32, interval=self._interval).provisioning_uri(
            name=self._account_name,
            issuer_name=self._issuer,
        )

    def render_ascii_qr(self) -> str:
        import qrcode

        qr = qrcode.QRCode(border=1)
        qr.add_data(self.provisioning_uri())
        qr.make(fit=True)
        lines: list[str] = []
        matrix = qr.get_matrix()
        for row in matrix:
            lines.append("".join("██" if cell else "  " for cell in row))
        return "\n".join(lines)

    def _load_state(self) -> dict[str, Any]:
        if self._state_reader is not None:
            loaded = self._state_reader()
            if isinstance(loaded, dict):
                return {
                    "failed_attempts": int(loaded.get("failed_attempts", 0)),
                    "locked_until": float(loaded.get("locked_until", 0.0)),
                    "last_used_timestep": int(loaded.get("last_used_timestep", -1)),
                }
        return dict(self._memory_state)

    def _save_state(self, state: dict[str, Any]) -> None:
        self._memory_state = dict(state)
        if self._state_writer is not None:
            self._state_writer(dict(state))

    def is_available(self) -> bool:
        return bool(self._secret_b32) and self._code_prompt_fn is not None

    def verify_code(self, code: str, *, require_fresh: bool = True) -> AuthResult:
        """Verify a submitted 6-digit TOTP code with lockout and replay check."""
        import pyotp

        now = float(self._clock())
        state = self._load_state()
        if state["locked_until"] > now:
            wait = int(state["locked_until"] - now) + 1
            return AuthResult(
                False,
                self.provider_id,
                "LOCKED_OUT",
                f"TOTP temporarily locked for {wait}s after failed attempts.",
            )

        normalized = (code or "").strip().replace(" ", "")
        if not (len(normalized) == 6 and normalized.isdigit()):
            return self._record_failure(state, now, "INVALID_FORMAT", "Expected 6 digits.")

        totp = pyotp.TOTP(self._secret_b32, interval=self._interval)
        current_step = int(now // self._interval)
        matched_step: Optional[int] = None
        for offset in range(-self._valid_window, self._valid_window + 1):
            candidate_step = current_step + offset
            expected = totp.at(candidate_step * self._interval)
            if hmac.compare_digest(expected, normalized):
                matched_step = candidate_step
                break

        if matched_step is None:
            return self._record_failure(state, now, "INVALID_CODE", "Incorrect TOTP code.")

        if require_fresh and matched_step <= state["last_used_timestep"]:
            return AuthResult(
                False,
                self.provider_id,
                "REPLAYED_CODE",
                "This TOTP code was already used. Wait for the next 30s code.",
            )

        state["failed_attempts"] = 0
        state["locked_until"] = 0.0
        if require_fresh:
            state["last_used_timestep"] = matched_step
        self._save_state(state)
        return AuthResult(True, self.provider_id, "VERIFIED")

    def _record_failure(
        self, state: dict[str, Any], now: float, status: str, message: str
    ) -> AuthResult:
        attempts = state["failed_attempts"] + 1
        state["failed_attempts"] = attempts
        if attempts >= self._max_attempts:
            state["locked_until"] = now + self._lockout_seconds
            state["failed_attempts"] = 0
            self._save_state(state)
            return AuthResult(
                False,
                self.provider_id,
                "LOCKED_OUT",
                f"Too many failed attempts; locked for {int(self._lockout_seconds)}s.",
            )
        self._save_state(state)
        return AuthResult(False, self.provider_id, status, message)

    def verify(self, reason: str, *, require_fresh: bool = True) -> AuthResult:
        if self._code_prompt_fn is None:
            return AuthResult(
                False,
                self.provider_id,
                "NO_PROMPT",
                "No TOTP input callback configured.",
            )
        try:
            code = self._code_prompt_fn(f"{reason} — enter 6-digit TOTP code: ")
        except (EOFError, KeyboardInterrupt):
            return AuthResult(False, self.provider_id, "CANCELED", "TOTP entry canceled.")
        return self.verify_code(code, require_fresh=require_fresh)


def wrap_master_key_with_passphrase(master_key: bytes, passphrase: str) -> dict[str, Any]:
    """Wrap *master_key* using scrypt + AES-256-GCM for offline recovery."""
    if len(master_key) != 32:
        raise ValueError("Master key must be 32 bytes.")
    if len(passphrase) < 12:
        raise ValueError("Recovery passphrase must be at least 12 characters.")
    salt = secrets.token_bytes(16)
    nonce = secrets.token_bytes(12)
    kdf = Scrypt(salt=salt, length=32, n=_SCRYPT_N, r=_SCRYPT_R, p=_SCRYPT_P)
    kek = kdf.derive(passphrase.encode("utf-8"))
    ct = AESGCM(kek).encrypt(nonce, master_key, _RECOVERY_AAD)
    return {
        "version": 1,
        "kdf": "scrypt",
        "n": _SCRYPT_N,
        "r": _SCRYPT_R,
        "p": _SCRYPT_P,
        "salt_b64": base64.b64encode(salt).decode("ascii"),
        "nonce_b64": base64.b64encode(nonce).decode("ascii"),
        "ct_b64": base64.b64encode(ct).decode("ascii"),
    }


def unwrap_master_key_with_passphrase(blob: dict[str, Any], passphrase: str) -> bytes:
    """Recover the 32-byte master key from a blob created by wrap_master_key_with_passphrase."""
    if blob.get("version") != 1 or blob.get("kdf") != "scrypt":
        raise ValueError("Unsupported recovery blob format.")
    salt = base64.b64decode(blob["salt_b64"])
    nonce = base64.b64decode(blob["nonce_b64"])
    ct = base64.b64decode(blob["ct_b64"])
    kdf = Scrypt(
        salt=salt,
        length=32,
        n=int(blob["n"]),
        r=int(blob["r"]),
        p=int(blob["p"]),
    )
    kek = kdf.derive(passphrase.encode("utf-8"))
    return AESGCM(kek).decrypt(nonce, ct, _RECOVERY_AAD)


__all__ = [
    "AuthProvider",
    "AuthResult",
    "TOTPProvider",
    "WindowsHelloProvider",
    "default_hello_helper_path",
    "unwrap_master_key_with_passphrase",
    "wrap_master_key_with_passphrase",
]
