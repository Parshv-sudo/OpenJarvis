"""Ephemeral RAM-only session manager for local_vault.

Issues a random 256-bit session token per unlock/boot. Never writes tokens or
keys to disk, Notepad, screenshots, or clipboard. Calling ``lock()`` overwrites
the mutable in-memory master key buffer with zeros before dropping it.
"""

from __future__ import annotations

import hmac
import secrets
import threading
import time
from dataclasses import dataclass


class SessionLockedError(PermissionError):
    """Raised when an operation requires an active unlocked session."""


@dataclass(frozen=True)
class SessionStatus:
    unlocked: bool
    providers_used: tuple[str, ...]
    expires_in_seconds: float | None
    idle_remaining_seconds: float | None


class EphemeralSessionManager:
    """Manages one RAM-only unlocked vault session per process/boot."""

    def __init__(
        self,
        *,
        idle_timeout_seconds: float = 900.0,
        max_lifetime_seconds: float = 28800.0,
    ) -> None:
        if idle_timeout_seconds <= 0 or max_lifetime_seconds <= 0:
            raise ValueError("Session timeouts must be positive.")
        self._idle_timeout = float(idle_timeout_seconds)
        self._max_lifetime = float(max_lifetime_seconds)
        self._lock = threading.RLock()
        self._token: str | None = None
        self._master_key: bytearray | None = None
        self._providers_used: tuple[str, ...] = ()
        self._created_at: float = 0.0
        self._last_used_at: float = 0.0

    def _wipe_locked(self) -> None:
        if self._master_key is not None:
            for i in range(len(self._master_key)):
                self._master_key[i] = 0
        self._master_key = None
        self._token = None
        self._providers_used = ()
        self._created_at = 0.0
        self._last_used_at = 0.0

    def _expire_if_needed_locked(self, now: float) -> bool:
        if self._token is None or self._master_key is None:
            return False
        if (now - self._created_at) >= self._max_lifetime:
            self._wipe_locked()
            return False
        if (now - self._last_used_at) >= self._idle_timeout:
            self._wipe_locked()
            return False
        return True

    def unlock(self, master_key: bytes, *, providers_used: tuple[str, ...]) -> str:
        """Store *master_key* in RAM and return a new ephemeral session token."""
        if len(master_key) != 32:
            raise ValueError("Master key must be exactly 32 bytes (AES-256).")
        now = time.monotonic()
        with self._lock:
            self._wipe_locked()
            self._master_key = bytearray(master_key)
            self._token = secrets.token_urlsafe(32)
            self._providers_used = tuple(providers_used)
            self._created_at = now
            self._last_used_at = now
            return self._token

    def lock(self) -> None:
        """Immediately wipe master key and invalidate the session token."""
        with self._lock:
            self._wipe_locked()

    @property
    def is_unlocked(self) -> bool:
        with self._lock:
            return self._expire_if_needed_locked(time.monotonic())

    def status(self) -> SessionStatus:
        now = time.monotonic()
        with self._lock:
            if not self._expire_if_needed_locked(now):
                return SessionStatus(
                    unlocked=False,
                    providers_used=(),
                    expires_in_seconds=None,
                    idle_remaining_seconds=None,
                )
            return SessionStatus(
                unlocked=True,
                providers_used=self._providers_used,
                expires_in_seconds=max(0.0, self._max_lifetime - (now - self._created_at)),
                idle_remaining_seconds=max(0.0, self._idle_timeout - (now - self._last_used_at)),
            )

    def get_master_key(self, session_token: str | None) -> bytes:
        """Verify *session_token* in constant time and return the master key."""
        now = time.monotonic()
        with self._lock:
            if not self._expire_if_needed_locked(now) or self._token is None:
                raise SessionLockedError("Vault session is locked or expired.")
            if not session_token or not hmac.compare_digest(self._token, session_token):
                raise SessionLockedError("Invalid vault session token.")
            assert self._master_key is not None
            self._last_used_at = now
            return bytes(self._master_key)

    def touch(self, session_token: str | None = None) -> bool:
        """Refresh idle timer when unlocked (and token matches if provided)."""
        now = time.monotonic()
        with self._lock:
            if not self._expire_if_needed_locked(now) or self._token is None:
                return False
            if session_token is not None and not hmac.compare_digest(
                self._token, session_token
            ):
                return False
            self._last_used_at = now
            return True


__all__ = ["EphemeralSessionManager", "SessionLockedError", "SessionStatus"]
