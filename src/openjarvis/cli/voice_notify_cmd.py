"""``jarvis voice`` and ``jarvis notify`` CLI commands."""

from __future__ import annotations

import click

from openjarvis.core.paths import get_config_dir
from openjarvis.notify import NotificationRouter, WindowsToastSink
from openjarvis.voice import VoiceAssistantPipeline, match_voice_command


@click.group("voice")
def voice() -> None:
    """CPU-only local voice pipeline helpers."""


@voice.command("route")
@click.argument("text")
def voice_route(text: str) -> None:
    """Test how a spoken phrase is routed (deterministic vs risky vs LLM)."""
    intent = match_voice_command(text)
    if intent is None:
        click.echo("Route: llm (would pass to local Ollama qwen3.5:4b)")
        return
    if intent.requires_non_voice_confirm:
        click.echo(f"Route: needs_confirm ({intent.intent}) — blocked from voice-only execution")
        return
    click.echo(f"Route: deterministic ({intent.intent}) args={intent.args}")


@voice.command("status")
def voice_status() -> None:
    """Show local voice pipeline defaults."""
    p = VoiceAssistantPipeline()
    st = p.status()
    click.echo(f"State: {st['state']} | device=cpu compute_type=int8 (0 MiB VRAM)")
    click.echo(f"Hotwords: {st['hotwords']}")


@click.group("notify")
def notify() -> None:
    """Context-aware notifications, location labels, and offline queue."""


@notify.command("status")
def notify_status() -> None:
    """Show pending/deferred notification counts."""
    router = NotificationRouter(get_config_dir() / "notifications.db")
    try:
        items = router.list_notifications(limit=100)
    finally:
        router.close()
    counts: dict[str, int] = {}
    for it in items:
        counts[it.status] = counts.get(it.status, 0) + 1
    click.echo(f"Notifications: {counts or {'total': 0}}")


@notify.command("label-location")
@click.argument("location_key")
@click.argument("label")
@click.option(
    "--category",
    type=click.Choice(["college", "home", "work", "other"]),
    default="other",
    show_default=True,
)
def notify_label_location(location_key: str, label: str, category: str) -> None:
    """Label a location key so notifications respect your context."""
    router = NotificationRouter(get_config_dir() / "notifications.db")
    try:
        router.label_location(location_key, label, category=category)
    finally:
        router.close()
    click.echo(f"Labeled '{location_key}' as '{label}' ({category}).")


@notify.command("test-toast")
@click.option("--title", default="OpenJarvis")
@click.option("--body", default="Local notifications are working.")
def notify_test_toast(title: str, body: str) -> None:
    """Send a local Windows 11 toast notification."""
    router = NotificationRouter(
        get_config_dir() / "notifications.db",
        sinks=[WindowsToastSink()],
    )
    try:
        item = router.enqueue(title, body, priority="urgent")
    finally:
        router.close()
    click.echo(f"Toast {item.id}: status={item.status}")


__all__ = ["notify", "voice"]
