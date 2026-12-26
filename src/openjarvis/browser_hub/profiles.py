"""Per-account persistent Playwright Chrome/Chromium profile manager.

Each account (e.g., ``college``, ``personal``, ``tpo``) gets its own isolated
``user_data_dir`` under ``<OPENJARVIS_HOME>/profiles/<name>`` so cookies and
SSO sessions persist without touching your open everyday Chrome/Brave windows.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

_SAFE_PROFILE_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,47}$")
_WIN_RESERVED = frozenset(
    {"con", "prn", "aux", "nul"}
    | {f"com{i}" for i in range(1, 10)}
    | {f"lpt{i}" for i in range(1, 10)}
)


def validate_profile_name(name: str) -> str:
    clean = (name or "").strip().lower()
    if not _SAFE_PROFILE_RE.match(clean) or clean in _WIN_RESERVED:
        raise ValueError(
            f"Invalid profile name {name!r}: use 1-48 lowercase letters, digits, '-' or '_'."
        )
    return clean


def normalize_hostname(url_or_host: str) -> str:
    raw = (url_or_host or "").strip()
    if "://" in raw:
        parsed = urlsplit(raw)
        if parsed.username or parsed.password or "@" in (parsed.netloc or ""):
            raise PermissionError("Refusing URL containing userinfo '@'.")
        host = (parsed.hostname or "").lower().rstrip(".")
    else:
        host = raw.lower().rstrip(".")
    if not host or "*" in host or any(c in host for c in ("/", "\\", " ", "@")):
        raise ValueError(f"Invalid hostname: {url_or_host!r}")
    return host


def is_url_allowed(url: str, allowed_domains: tuple[str, ...] | list[str], *, require_https: bool = True) -> bool:
    parsed = urlsplit(url or "")
    scheme = parsed.scheme.lower()
    if require_https and scheme != "https":
        return False
    if not require_https and scheme not in {"http", "https"}:
        return False
    if parsed.username or parsed.password or "@" in (parsed.netloc or ""):
        return False
    host = (parsed.hostname or "").lower().rstrip(".")
    if not host:
        return False
    allowed = {normalize_hostname(d) for d in allowed_domains if d.strip()}
    return host in allowed


@dataclass(frozen=True)
class ProfileConfig:
    name: str
    user_data_dir: Path
    allowed_domains: tuple[str, ...] = ()
    headless: bool = True


class ProfileManager:
    """Manages isolated persistent Playwright profile directories."""

    def __init__(self, profiles_root: Path) -> None:
        self.profiles_root = Path(profiles_root)
        self.profiles_root.mkdir(parents=True, exist_ok=True)

    def profile_dir(self, name: str) -> Path:
        safe = validate_profile_name(name)
        target = (self.profiles_root / safe).resolve()
        root_resolved = self.profiles_root.resolve()
        if target.parent != root_resolved:
            raise ValueError(f"Profile path escapes profiles root: {name!r}")
        target.mkdir(parents=True, exist_ok=True)
        return target

    def list_profiles(self) -> list[str]:
        if not self.profiles_root.exists():
            return []
        return sorted(
            p.name
            for p in self.profiles_root.iterdir()
            if p.is_dir() and _SAFE_PROFILE_RE.match(p.name)
        )

    def launch_persistent(
        self,
        name: str,
        *,
        headless: bool = True,
        viewport: dict[str, int] | None = None,
        timeout_ms: int = 30000,
    ) -> tuple[Any, Any]:
        """Launch an isolated Playwright persistent context; caller must close."""
        from playwright.sync_api import sync_playwright

        user_dir = self.profile_dir(name)
        pw = sync_playwright().start()
        try:
            launch_kwargs: dict[str, Any] = {
                "user_data_dir": str(user_dir),
                "headless": headless,
                "accept_downloads": False,
            }
            if headless:
                launch_kwargs["viewport"] = viewport or {"width": 1280, "height": 800}
            else:
                launch_kwargs["no_viewport"] = True
            # Prefer real installed Google Chrome when available so portals that
            # stall on Playwright's bundled Chromium (e.g. TOTP/SSO checks) work cleanly.
            try:
                context = pw.chromium.launch_persistent_context(channel="chrome", **launch_kwargs)
            except Exception:
                context = pw.chromium.launch_persistent_context(**launch_kwargs)
            context.set_default_timeout(timeout_ms)
            return pw, context
        except Exception:
            pw.stop()
            raise


__all__ = [
    "ProfileConfig",
    "ProfileManager",
    "is_url_allowed",
    "normalize_hostname",
    "validate_profile_name",
]
