"""Encrypted local vault with pluggable Windows Hello + TOTP + RAM sessions."""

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
    default_hello_helper_path,
)
from openjarvis.security.local_vault.session import (
    EphemeralSessionManager,
    SessionLockedError,
    SessionStatus,
)
from openjarvis.security.local_vault.vault import (
    AuthDeniedError,
    DomainMismatchError,
    LocalVault,
    SecretValue,
    SiteCredential,
    VaultCorruptedError,
    VaultError,
)

__all__ = [
    "AuthDeniedError",
    "AuthProvider",
    "AuthResult",
    "DomainMismatchError",
    "EphemeralSessionManager",
    "LocalVault",
    "SecretValue",
    "SessionLockedError",
    "SessionStatus",
    "SiteCredential",
    "TOTPProvider",
    "VaultCorruptedError",
    "VaultError",
    "WindowsHelloProvider",
    "default_hello_helper_path",
    "is_dpapi_available",
    "protect_bytes",
    "unprotect_bytes",
]
