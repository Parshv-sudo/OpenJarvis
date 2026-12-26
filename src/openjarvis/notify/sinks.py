"""Notification delivery sinks: Windows 11 toast, private ntfy (Tailscale), Telegram allowlist."""

from __future__ import annotations

import subprocess
import sys
import xml.sax.saxutils as xml_escape
from typing import Any

import httpx

from openjarvis.notify.router import NotificationItem


class WindowsToastSink:
    """Native Windows 11 toast notification via PowerShell WinRT (shell=False, XML-escaped)."""

    def __init__(self, *, app_id: str = "OpenJarvis Local") -> None:
        self._app_id = app_id

    def __call__(self, item: NotificationItem) -> bool:
        if sys.platform != "win32":
            return False
        title = xml_escape.escape(item.title)
        body = xml_escape.escape(item.body)
        app_id = xml_escape.escape(self._app_id)
        ps_script = (
            "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null; "
            "$template = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent("
            "[Windows.UI.Notifications.ToastTemplateType]::ToastText02); "
            "$nodes = $template.GetElementsByTagName('text'); "
            f"$nodes.Item(0).AppendChild($template.CreateTextNode('{title}')) > $null; "
            f"$nodes.Item(1).AppendChild($template.CreateTextNode('{body}')) > $null; "
            "$toast = [Windows.UI.Notifications.ToastNotification]::new($template); "
            f"[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('{app_id}').Show($toast)"
        )
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True,
            timeout=10.0,
            shell=False,
        )
        return proc.returncode == 0


class NtfySink:
    """Android 16 push notifications with action buttons via private Tailscale/self-hosted ntfy."""

    _PRIO_MAP = {"urgent": "5", "high": "4", "normal": "3", "low": "2"}

    def __init__(
        self,
        *,
        server_url: str,
        topic: str,
        token: str | None = None,
        callback_base_url: str | None = None,
        http_client: Any | None = None,
    ) -> None:
        clean_url = (server_url or "").strip().rstrip("/")
        if not clean_url:
            raise ValueError("NtfySink requires an explicit server_url (e.g. Tailscale host).")
        clean_topic = (topic or "").strip().strip("/")
        if not clean_topic:
            raise ValueError("NtfySink requires a non-empty topic.")
        self._endpoint = f"{clean_url}/{clean_topic}"
        self._token = token
        self._callback_base = (callback_base_url or "").rstrip("/")
        self._client = http_client

    def _build_actions_header(self, item: NotificationItem) -> str:
        if not self._callback_base or not item.actions:
            return ""
        parts: list[str] = []
        for act in item.actions[:3]:
            aid = act.get("id", "act")
            label = act.get("label", aid).replace(",", " ").replace(";", " ")
            url = f"{self._callback_base}/v1/notifications/{item.id}/action?action={aid}&device=android"
            parts.append(f"http, {label}, {url}, method=POST, clear=true")
        return "; ".join(parts)

    def __call__(self, item: NotificationItem) -> bool:
        headers = {
            "Title": item.title,
            "Priority": self._PRIO_MAP.get(item.priority, "3"),
        }
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        actions_hdr = self._build_actions_header(item)
        if actions_hdr:
            headers["Actions"] = actions_hdr
        if self._client is not None:
            resp = self._client.post(self._endpoint, content=item.body.encode("utf-8"), headers=headers)
            return 200 <= resp.status_code < 300
        with httpx.Client(timeout=5.0) as client:
            resp = client.post(self._endpoint, content=item.body.encode("utf-8"), headers=headers)
            return 200 <= resp.status_code < 300


class TelegramAllowlistSink:
    """Fail-closed Telegram sender requiring explicit non-empty allowed_chat_ids."""

    def __init__(
        self,
        *,
        bot_token: str,
        allowed_chat_ids: list[str],
        http_client: Any | None = None,
    ) -> None:
        cleaned = [str(cid).strip() for cid in allowed_chat_ids if str(cid).strip()]
        if not cleaned:
            raise ValueError("TelegramAllowlistSink requires non-empty allowed_chat_ids (fail-closed).")
        if not (bot_token or "").strip():
            raise ValueError("TelegramAllowlistSink requires a bot_token.")
        self._bot_token = bot_token.strip()
        self._allowed = cleaned
        self._client = http_client

    def is_sender_allowed(self, chat_id: str | int) -> bool:
        return str(chat_id).strip() in self._allowed

    def __call__(self, item: NotificationItem) -> bool:
        url = f"https://api.telegram.org/bot{self._bot_token}/sendMessage"
        ok_any = False
        text = f"[{item.priority.upper()}] {item.title}\n{item.body}"
        for cid in self._allowed:
            payload = {"chat_id": cid, "text": text}
            if self._client is not None:
                resp = self._client.post(url, json=payload)
            else:
                with httpx.Client(timeout=5.0) as client:
                    resp = client.post(url, json=payload)
            if 200 <= resp.status_code < 300:
                ok_any = True
        return ok_any


__all__ = ["NtfySink", "TelegramAllowlistSink", "WindowsToastSink"]
