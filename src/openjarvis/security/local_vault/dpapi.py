"""Windows DPAPI wrapper (current-user scope) using ctypes and crypt32.dll.

No third-party packages required. Plaintext temporary buffers are zeroed before
being released. On non-Windows platforms all calls fail closed with RuntimeError.
"""

from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes

_CRYPTPROTECT_UI_FORBIDDEN = 0x1


class _DATA_BLOB(ctypes.Structure):
    _fields_ = [
        ("cbData", wintypes.DWORD),
        ("pbData", ctypes.POINTER(ctypes.c_char)),
    ]


def is_dpapi_available() -> bool:
    """Return True when running on Windows with crypt32.dll available."""
    return sys.platform == "win32"


def _make_blob(data: bytes) -> tuple[_DATA_BLOB, ctypes.Array[ctypes.c_char]]:
    buf = ctypes.create_string_buffer(data, len(data))
    blob = _DATA_BLOB(cbData=len(data), pbData=ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    return blob, buf


def _read_and_free_blob(blob: _DATA_BLOB) -> bytes:
    if not blob.pbData or blob.cbData == 0:
        return b""
    try:
        return ctypes.string_at(blob.pbData, blob.cbData)
    finally:
        # Zero the OS-allocated buffer before releasing it.
        ctypes.memset(blob.pbData, 0, blob.cbData)
        kernel32 = ctypes.windll.kernel32
        kernel32.LocalFree.argtypes = [ctypes.c_void_p]
        kernel32.LocalFree.restype = ctypes.c_void_p
        kernel32.LocalFree(blob.pbData)


def protect_bytes(
    data: bytes,
    *,
    entropy: bytes | None = None,
    description: str = "OpenJarvis Vault Key",
) -> bytes:
    """Encrypt *data* using Windows DPAPI tied to the current Windows user."""
    if not is_dpapi_available():
        raise RuntimeError("Windows DPAPI is only available on Windows.")
    if not isinstance(data, (bytes, bytearray)) or len(data) == 0:
        raise ValueError("DPAPI protect_bytes requires non-empty bytes.")

    raw = bytes(data)
    in_blob, in_buf = _make_blob(raw)
    out_blob = _DATA_BLOB()
    entropy_blob = None
    entropy_buf = None
    if entropy:
        entropy_blob, entropy_buf = _make_blob(entropy)

    crypt32 = ctypes.windll.crypt32
    crypt32.CryptProtectData.argtypes = [
        ctypes.POINTER(_DATA_BLOB),
        wintypes.LPCWSTR,
        ctypes.POINTER(_DATA_BLOB),
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(_DATA_BLOB),
    ]
    crypt32.CryptProtectData.restype = wintypes.BOOL

    try:
        ok = crypt32.CryptProtectData(
            ctypes.byref(in_blob),
            description,
            ctypes.byref(entropy_blob) if entropy_blob is not None else None,
            None,
            None,
            _CRYPTPROTECT_UI_FORBIDDEN,
            ctypes.byref(out_blob),
        )
        if not ok:
            err = ctypes.GetLastError()
            raise OSError(err, f"CryptProtectData failed (WinError {err})")
        return _read_and_free_blob(out_blob)
    finally:
        ctypes.memset(in_buf, 0, len(in_buf))
        if entropy_buf is not None:
            ctypes.memset(entropy_buf, 0, len(entropy_buf))


def unprotect_bytes(
    protected: bytes,
    *,
    entropy: bytes | None = None,
) -> bytes:
    """Decrypt a Windows DPAPI blob created by :func:`protect_bytes`."""
    if not is_dpapi_available():
        raise RuntimeError("Windows DPAPI is only available on Windows.")
    if not isinstance(protected, (bytes, bytearray)) or len(protected) == 0:
        raise ValueError("DPAPI unprotect_bytes requires non-empty bytes.")

    in_blob, in_buf = _make_blob(bytes(protected))
    out_blob = _DATA_BLOB()
    entropy_blob = None
    entropy_buf = None
    if entropy:
        entropy_blob, entropy_buf = _make_blob(entropy)

    crypt32 = ctypes.windll.crypt32
    crypt32.CryptUnprotectData.argtypes = [
        ctypes.POINTER(_DATA_BLOB),
        ctypes.POINTER(wintypes.LPWSTR),
        ctypes.POINTER(_DATA_BLOB),
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(_DATA_BLOB),
    ]
    crypt32.CryptUnprotectData.restype = wintypes.BOOL

    try:
        ok = crypt32.CryptUnprotectData(
            ctypes.byref(in_blob),
            None,
            ctypes.byref(entropy_blob) if entropy_blob is not None else None,
            None,
            None,
            _CRYPTPROTECT_UI_FORBIDDEN,
            ctypes.byref(out_blob),
        )
        if not ok:
            err = ctypes.GetLastError()
            raise OSError(err, f"CryptUnprotectData failed (WinError {err})")
        return _read_and_free_blob(out_blob)
    finally:
        ctypes.memset(in_buf, 0, len(in_buf))
        if entropy_buf is not None:
            ctypes.memset(entropy_buf, 0, len(entropy_buf))


__all__ = ["is_dpapi_available", "protect_bytes", "unprotect_bytes"]
