"""``jarvis audit`` — structured metadata-only audit log, reports, and archives."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import click
from rich.console import Console
from rich.table import Table

from openjarvis.audit_log import StructuredAuditLog
from openjarvis.core.paths import get_config_dir


def _audit_db() -> Path:
    return get_config_dir() / "audit_events.db"


@click.group()
def audit() -> None:
    """Inspect, verify, report on, and archive the structured audit log."""


@audit.command("list")
@click.option("--limit", default=25, show_default=True, type=int)
@click.option("--status", default=None, help="Filter by status (ok, failed, denied, ...).")
def audit_list(limit: int, status: str | None) -> None:
    """Show recent metadata-only audit events."""
    log = StructuredAuditLog(_audit_db())
    try:
        events = log.list_events(limit=limit, status=status)
    finally:
        log.close()

    console = Console()
    if not events:
        console.print("[dim]No audit events recorded.[/dim]")
        return
    table = Table(title="Audit Events (metadata only)")
    table.add_column("ID", style="dim")
    table.add_column("Time (UTC)")
    table.add_column("Action", style="cyan")
    table.add_column("Initiator")
    table.add_column("Tier")
    table.add_column("Status")
    table.add_column("Data")
    for e in events:
        table.add_row(
            str(e.id),
            e.timestamp_utc[:19],
            e.action,
            e.initiator,
            str(e.approval_tier),
            e.status,
            ", ".join(e.data_accessed) if e.data_accessed else "-",
        )
    console.print(table)


@audit.command("verify")
def audit_verify() -> None:
    """Verify SHA-256 hash chain integrity of the live audit log."""
    log = StructuredAuditLog(_audit_db())
    try:
        ok, msg = log.verify_chain()
    finally:
        log.close()
    console = Console(stderr=not ok)
    if ok:
        console.print(f"[green]OK:[/green] {msg}")
    else:
        console.print(f"[red]INTEGRITY FAILURE:[/red] {msg}")
        sys.exit(1)


@audit.command("report")
@click.option(
    "--period",
    type=click.Choice(["weekly", "monthly"]),
    default="weekly",
    show_default=True,
)
@click.option("--json-out", is_flag=True, help="Print raw JSON instead of Markdown.")
def audit_report(period: str, json_out: bool) -> None:
    """Generate a weekly or monthly audit summary report."""
    log = StructuredAuditLog(_audit_db())
    try:
        rep = log.generate_report(period=period)
    finally:
        log.close()
    if json_out:
        click.echo(json.dumps(rep, indent=2))
    else:
        click.echo(rep["markdown"])


@audit.command("archive")
@click.option("--days", default=30, show_default=True, type=int)
def audit_archive(days: int) -> None:
    """Compress audit entries older than --days into gzipped JSONL archives."""
    log = StructuredAuditLog(_audit_db())
    try:
        res = log.archive_older_than(days=days)
    finally:
        log.close()
    click.echo(json.dumps(res, indent=2))


@audit.command("search")
@click.argument("query")
@click.option("--limit", default=20, show_default=True, type=int)
def audit_search(query: str, limit: int) -> None:
    """Search compressed gzipped audit archives."""
    log = StructuredAuditLog(_audit_db())
    try:
        hits = log.search_archives(query, limit=limit)
    finally:
        log.close()
    if not hits:
        click.echo("No matches in archives.")
        return
    for item in hits:
        click.echo(f"{item.get('timestamp_utc')} | {item.get('action')} | {item.get('status')} | {item.get('error_summary')}")


__all__ = ["audit"]
