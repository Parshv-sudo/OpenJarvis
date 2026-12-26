"""AES-256-GCM encrypted local vault with DPAPI key wrap and domain-pinned lookup.

Security properties:
- ``vault.enc`` holds AES-256-GCM ciphertext with random 12-byte nonce and AAD.
- The 256-bit master key is NEVER stored plaintext on disk (wrapped with
  Windows DPAPI in ``vault.key.dpapi``, plus optional scrypt recovery blob).
- Decrypt errors ALWAYS raise ``VaultCorruptedError`` (never return ``{}``).
- Atomic writes (temp file + fsync + ``os.replace``) prevent truncation.
- ``get_for_domain(site_id, current_url, session_token=...)`` validates HTTPS
  and exact pinned hostname before returning ``SecretValue``-wrapped credentials
  inside Python only.
"""

from __future__ import annotations

import json
import os
import secrets
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Optional
from urllib.parse import urlsplit

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from openjarvis.security.local_vault.dpapi import (
    is_dpapi_available,
    protect_bytes,
    unprotect_bytes,
)
from openjarvis.security.local_vault.providers import (
    AuthProvider,
    AuthResult,
    TOTPProvider,
    WindowsHelloProvider,
    unwrap_master_key_with_passphrase,
    wrap_master_key_with_passphrase,
)
from openjarvis.security.local_vault.session import EphemeralSessionManager

_MAGIC = b"OJV1"
_NONCE_LEN = 12
_AAD = b"OJV1|local_vault|v1"
_DEFAULT_AUTH_PROVIDERS = ["windows_hello"]


class VaultError(RuntimeError):
    """Base exception for vault failures."""


class VaultCorruptedError(VaultError):
    """Raised when vault.enc cannot be authenticated or parsed."""


class DomainMismatchError(PermissionError):
    """Raised when credential lookup URL does not match a pinned domain."""


class AuthDeniedError(PermissionError):
    """Raised when an unlock or step-up authentication provider denies access."""


class SecretValue:
    """Wrapper that prevents accidental secret leaks in str/repr/logs."""

    __slots__ = ("_value",)

    def __init__(self, value: str) -> None:
        self._value = value

    def expose(self) -> str:
        """Return the raw secret string — call ONLY inside trusted Python sinks."""
        return self._value

    def __repr__(self) -> str:
        return "<REDACTED>"

    def __str__(self) -> str:
        return "<REDACTED>"

    def __bool__(self) -> bool:
        return bool(self._value)


@dataclass(frozen=True)
class SiteCredential:
    site_id: str
    label: str
    allowed_domains: tuple[str, ...]
    username: SecretValue
    password: SecretValue
    notes: SecretValue | None = None


def _normalize_domain(host: str) -> str:
    cleaned = (host or "").strip().lower().rstrip(".")
    if not cleaned or any(ch in cleaned for ch in ("/", "\\", "@", " ", "?")):
        raise ValueError(f"Invalid domain: {host!r}")
    # Strip surrounding brackets for IPv6 not expected here, reject wildcard.
    if "*" in cleaned:
        raise ValueError(f"Wildcard domains are not allowed: {host!r}")
    return cleaned


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    _atomic_write_bytes(path, json.dumps(payload, indent=2, sort_keys=True).encode("utf-8"))


class LocalVault:
    """Single-user encrypted vault with pluggable auth and ephemeral sessions."""

    def __init__(
        self,
        vault_dir: Path,
        *,
        session: EphemeralSessionManager | None = None,
        protect_fn: Callable[[bytes], bytes] | None = None,
        unprotect_fn: Callable[[bytes], bytes] | None = None,
        hello_provider: AuthProvider | None = None,
        totp_prompt_fn: Callable[[str], str] | None = None,
    ) -> None:
        self.vault_dir = Path(vault_dir)
        self.vault_path = self.vault_dir / "vault.enc"
        self.key_path = self.vault_dir / "vault.key.dpapi"
        self.recovery_path = self.vault_dir / "vault.key.recovery"
        self.totp_path = self.vault_dir / "vault.totp.dpapi"
        self.meta_path = self.vault_dir / "vault.meta.json"
        self.totp_state_path = self.vault_dir / "vault.totp.state.json"

        self.session = session or EphemeralSessionManager()
        self._protect = protect_fn or protect_bytes
        self._unprotect = unprotect_fn or unprotect_bytes
        self._hello = hello_provider or WindowsHelloProvider()
        self._totp_prompt_fn = totp_prompt_fn

    @property
    def is_initialized(self) -> bool:
        return self.vault_path.exists() and self.key_path.exists()

    def _load_meta(self) -> dict[str, Any]:
        if not self.meta_path.exists():
            return {
                "version": 1,
                "unlock_providers": list(_DEFAULT_AUTH_PROVIDERS),
                "risky_totp_stepup": False,
                "totp_enabled": False,
            }
        return json.loads(self.meta_path.read_text(encoding="utf-8"))

    def _save_meta(self, meta: dict[str, Any]) -> None:
        _atomic_write_json(self.meta_path, meta)

    def _encrypt_payload(self, master_key: bytes, payload: dict[str, Any]) -> bytes:
        nonce = secrets.token_bytes(_NONCE_LEN)
        plaintext = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
        ct = AESGCM(master_key).encrypt(nonce, plaintext, _AAD)
        return _MAGIC + nonce + ct

    def _decrypt_payload(self, master_key: bytes, raw: bytes) -> dict[str, Any]:
        if len(raw) < len(_MAGIC) + _NONCE_LEN + 16 or raw[: len(_MAGIC)] != _MAGIC:
            raise VaultCorruptedError("Vault header invalid or file truncated.")
        nonce = raw[len(_MAGIC) : len(_MAGIC) + _NONCE_LEN]
        ct = raw[len(_MAGIC) + _NONCE_LEN :]
        try:
            plaintext = AESGCM(master_key).decrypt(nonce, ct, _AAD)
        except InvalidTag as exc:
            raise VaultCorruptedError("Vault authentication failed (wrong key or tampered file).") from exc
        try:
            data = json.loads(plaintext.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise VaultCorruptedError("Vault payload is not valid JSON.") from exc
        if not isinstance(data, dict):
            raise VaultCorruptedError("Vault payload root must be an object.")
        return data

    def init_vault(
        self,
        *,
        unlock_providers: list[str] | None = None,
        risky_totp_stepup: bool = False,
        recovery_passphrase: str | None = None,
    ) -> str:
        """Create a brand-new encrypted vault and return an initial session token."""
        if self.is_initialized:
            raise VaultError(f"Vault already exists at {self.vault_dir}")
        if self._protect is protect_bytes and not is_dpapi_available():
            raise VaultError("Windows DPAPI is required to initialize the vault on this OS.")

        providers = list(unlock_providers or _DEFAULT_AUTH_PROVIDERS)
        for p in providers:
            if p not in {"windows_hello", "totp"}:
                raise ValueError(f"Unsupported unlock provider: {p!r}")

        master_key = secrets.token_bytes(32)
        wrapped_key = self._protect(master_key)
        empty_payload = {"version": 1, "sites": {}, "secrets": {}}
        encrypted = self._encrypt_payload(master_key, empty_payload)

        self.vault_dir.mkdir(parents=True, exist_ok=True)
        _atomic_write_bytes(self.key_path, wrapped_key)
        _atomic_write_bytes(self.vault_path, encrypted)
        if recovery_passphrase:
            blob = wrap_master_key_with_passphrase(master_key, recovery_passphrase)
            _atomic_write_json(self.recovery_path, blob)

        meta = {
            "version": 1,
            "unlock_providers": providers,
            "risky_totp_stepup": bool(risky_totp_stepup),
            "totp_enabled": False,
        }
        self._save_meta(meta)
        return self.session.unlock(master_key, providers_used=("init",))

    def _read_totp_state(self) -> dict[str, Any]:
        if not self.totp_state_path.exists():
            return {}
        try:
            return json.loads(self.totp_state_path.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _write_totp_state(self, state: dict[str, Any]) -> None:
        _atomic_write_json(self.totp_state_path, state)

    def get_totp_provider(
        self, *, code_prompt_fn: Callable[[str], str] | None = None
    ) -> Optional[TOTPProvider]:
        if not self.totp_path.exists():
            return None
        try:
            raw_seed = self._unprotect(self.totp_path.read_bytes()).decode("ascii")
        except Exception as exc:
            raise VaultError(f"Failed to unwrap TOTP seed: {exc}") from exc
        return TOTPProvider(
            raw_seed,
            code_prompt_fn=code_prompt_fn or self._totp_prompt_fn,
            state_reader=self._read_totp_state,
            state_writer=self._write_totp_state,
        )

    def enable_totp(
        self,
        *,
        session_token: str,
        enable_as_unlock: bool = True,
        enable_for_risky_stepup: bool = True,
    ) -> TOTPProvider:
        """Generate and DPAPI-wrap a new TOTP authenticator seed."""
        # Require active unlocked session before modifying auth config.
        self.session.get_master_key(session_token)
        secret_b32 = TOTPProvider.generate_secret()
        wrapped = self._protect(secret_b32.encode("ascii"))
        _atomic_write_bytes(self.totp_path, wrapped)
        meta = self._load_meta()
        meta["totp_enabled"] = True
        providers = list(meta.get("unlock_providers") or list(_DEFAULT_AUTH_PROVIDERS))
        if enable_as_unlock and "totp" not in providers:
            providers.append("totp")
        meta["unlock_providers"] = providers
        if enable_for_risky_stepup:
            meta["risky_totp_stepup"] = True
        self._save_meta(meta)
        return self.get_totp_provider()  # type: ignore[return-value]

    def set_recovery_passphrase(self, *, session_token: str, passphrase: str) -> None:
        master_key = self.session.get_master_key(session_token)
        blob = wrap_master_key_with_passphrase(master_key, passphrase)
        _atomic_write_json(self.recovery_path, blob)

    def set_unlock_providers(self, *, session_token: str, providers: list[str]) -> None:
        self.session.get_master_key(session_token)
        if not providers:
            raise ValueError("At least one unlock provider is required.")
        for p in providers:
            if p not in {"windows_hello", "totp"}:
                raise ValueError(f"Unsupported unlock provider: {p!r}")
        if "totp" in providers and not self.totp_path.exists():
            raise VaultError("Enable TOTP first before adding it as an unlock provider.")
        meta = self._load_meta()
        meta["unlock_providers"] = list(dict.fromkeys(providers))
        self._save_meta(meta)

    def set_risky_totp_stepup(self, *, session_token: str, enabled: bool) -> None:
        self.session.get_master_key(session_token)
        if enabled and not self.totp_path.exists():
            raise VaultError("Enable TOTP first before enabling risky TOTP step-up.")
        meta = self._load_meta()
        meta["risky_totp_stepup"] = bool(enabled)
        self._save_meta(meta)

    def is_risky_totp_stepup_enabled(self) -> bool:
        return bool(self._load_meta().get("risky_totp_stepup", False))

    def unlock(
        self,
        *,
        reason: str = "Unlock OpenJarvis vault",
        totp_code: str | None = None,
        require_providers: list[str] | None = None,
    ) -> str:
        """Authenticate via configured providers, unwrap key, issue RAM session."""
        if not self.is_initialized:
            raise VaultError(f"Vault not initialized at {self.vault_dir}")

        meta = self._load_meta()
        providers = list(require_providers or meta.get("unlock_providers") or _DEFAULT_AUTH_PROVIDERS)
        if not providers:
            raise AuthDeniedError("No unlock providers configured; refusing to unlock.")

        verified: list[str] = []
        for provider_id in providers:
            if provider_id == "windows_hello":
                res: AuthResult = self._hello.verify(reason)
                if not res.ok:
                    raise AuthDeniedError(f"Windows Hello denied ({res.status}): {res.message}")
                verified.append("windows_hello")
            elif provider_id == "totp":
                totp = self.get_totp_provider()
                if totp is None:
                    raise AuthDeniedError("TOTP is required but not enrolled.")
                if totp_code is not None:
                    res = totp.verify_code(totp_code, require_fresh=True)
                else:
                    res = totp.verify(reason, require_fresh=True)
                if not res.ok:
                    raise AuthDeniedError(f"TOTP denied ({res.status}): {res.message}")
                verified.append("totp")
            else:
                raise AuthDeniedError(f"Unknown unlock provider: {provider_id!r}")

        try:
            master_key = self._unprotect(self.key_path.read_bytes())
        except Exception as exc:
            raise VaultError(f"Failed to unwrap master key via DPAPI: {exc}") from exc

        # Validate decryption right away so corrupt vaults fail immediately.
        self._decrypt_payload(master_key, self.vault_path.read_bytes())
        return self.session.unlock(master_key, providers_used=tuple(verified))

    def unlock_with_recovery(self, passphrase: str) -> str:
        """Unlock using the optional scrypt recovery passphrase blob."""
        if not self.recovery_path.exists():
            raise VaultError("No recovery passphrase is configured for this vault.")
        blob = json.loads(self.recovery_path.read_text(encoding="utf-8"))
        try:
            master_key = unwrap_master_key_with_passphrase(blob, passphrase)
        except InvalidTag as exc:
            raise AuthDeniedError("Incorrect recovery passphrase.") from exc
        self._decrypt_payload(master_key, self.vault_path.read_bytes())
        return self.session.unlock(master_key, providers_used=("recovery",))

    def lock(self) -> None:
        self.session.lock()

    def _read_data(self, session_token: str) -> tuple[bytes, dict[str, Any]]:
        master_key = self.session.get_master_key(session_token)
        data = self._decrypt_payload(master_key, self.vault_path.read_bytes())
        return master_key, data

    def _write_data(self, master_key: bytes, data: dict[str, Any]) -> None:
        _atomic_write_bytes(self.vault_path, self._encrypt_payload(master_key, data))

    def set_site_credential(
        self,
        *,
        session_token: str,
        site_id: str,
        label: str,
        allowed_domains: list[str],
        username: str,
        password: str,
        notes: str = "",
    ) -> None:
        """Add or update a domain-pinned website credential."""
        clean_id = site_id.strip().lower()
        if not clean_id:
            raise ValueError("site_id cannot be empty.")
        domains = [_normalize_domain(d) for d in allowed_domains if d.strip()]
        if not domains:
            raise ValueError("At least one pinned allowed_domain is required.")
        master_key, data = self._read_data(session_token)
        sites = data.setdefault("sites", {})
        sites[clean_id] = {
            "label": label.strip() or clean_id,
            "allowed_domains": sorted(set(domains)),
            "username": username,
            "password": password,
            "notes": notes,
        }
        self._write_data(master_key, data)

    def get_for_domain(
        self,
        site_id: str,
        current_url: str,
        *,
        session_token: str,
    ) -> SiteCredential:
        """Return SecretValue-wrapped credentials ONLY if *current_url* matches pinned domains."""
        parsed = urlsplit(current_url or "")
        if parsed.scheme.lower() != "https":
            raise DomainMismatchError(
                f"Refusing credential injection over non-HTTPS URL: {parsed.scheme!r}"
            )
        if parsed.username or parsed.password or "@" in (parsed.netloc or ""):
            raise DomainMismatchError("Refusing credential injection on URL with userinfo '@'.")
        host = _normalize_domain(parsed.hostname or "")

        _, data = self._read_data(session_token)
        entry = (data.get("sites") or {}).get(site_id.strip().lower())
        if not entry:
            raise KeyError(f"Unknown site_id: {site_id!r}")
        allowed = tuple(_normalize_domain(d) for d in entry.get("allowed_domains", []))
        if host not in allowed:
            raise DomainMismatchError(
                f"Host {host!r} is not in pinned allowed_domains {allowed!r} for site {site_id!r}."
            )
        return SiteCredential(
            site_id=site_id.strip().lower(),
            label=entry.get("label", site_id),
            allowed_domains=allowed,
            username=SecretValue(entry.get("username", "")),
            password=SecretValue(entry.get("password", "")),
            notes=SecretValue(entry["notes"]) if entry.get("notes") else None,
        )

    def set_secret(self, *, session_token: str, key: str, value: str) -> None:
        """Store a non-site secret (e.g., Telegram bot token, OAuth client secret)."""
        clean_key = key.strip()
        if not clean_key:
            raise ValueError("Secret key cannot be empty.")
        master_key, data = self._read_data(session_token)
        data.setdefault("secrets", {})[clean_key] = value
        self._write_data(master_key, data)

    def get_secret(self, key: str, *, session_token: str) -> SecretValue:
        """Retrieve a named secret wrapped in SecretValue."""
        _, data = self._read_data(session_token)
        secrets_map = data.get("secrets") or {}
        if key not in secrets_map:
            raise KeyError(f"Unknown secret key: {key!r}")
        return SecretValue(secrets_map[key])

    def remove_entry(self, *, session_token: str, kind: str, entry_id: str) -> bool:
        """Delete a site ('site') or generic secret ('secret')."""
        if kind not in {"site", "secret"}:
            raise ValueError("kind must be 'site' or 'secret'.")
        bucket = "sites" if kind == "site" else "secrets"
        master_key, data = self._read_data(session_token)
        target = entry_id.strip().lower() if kind == "site" else entry_id.strip()
        if target in (data.get(bucket) or {}):
            del data[bucket][target]
            self._write_data(master_key, data)
            return True
        return False

    def list_metadata(self, *, session_token: str) -> dict[str, Any]:
        """List entry names/domains only — NEVER returns secret values."""
        _, data = self._read_data(session_token)
        sites_meta = [
            {
                "site_id": sid,
                "label": entry.get("label", sid),
                "allowed_domains": entry.get("allowed_domains", []),
            }
            for sid, entry in sorted((data.get("sites") or {}).items())
        ]
        meta = self._load_meta()
        return {
            "sites": sites_meta,
            "secret_keys": sorted((data.get("secrets") or {}).keys()),
            "unlock_providers": meta.get("unlock_providers", list(_DEFAULT_AUTH_PROVIDERS)),
            "totp_enabled": self.totp_path.exists(),
            "risky_totp_stepup": bool(meta.get("risky_totp_stepup", False)),
            "recovery_configured": self.recovery_path.exists(),
        }

    def info(self) -> dict[str, Any]:
        """Return safe status metadata WITHOUT needing an unlocked session."""
        meta = self._load_meta()
        sess = self.session.status()
        return {
            "initialized": self.is_initialized,
            "vault_dir": str(self.vault_dir),
            "unlocked": sess.unlocked,
            "providers_used": list(sess.providers_used),
            "unlock_providers": meta.get("unlock_providers", list(_DEFAULT_AUTH_PROVIDERS)),
            "totp_enabled": self.totp_path.exists(),
            "risky_totp_stepup": bool(meta.get("risky_totp_stepup", False)),
            "recovery_configured": self.recovery_path.exists(),
            "idle_remaining_seconds": sess.idle_remaining_seconds,
        }


__all__ = [
    "AuthDeniedError",
    "DomainMismatchError",
    "LocalVault",
    "SecretValue",
    "SiteCredential",
    "VaultCorruptedError",
    "VaultError",
]
