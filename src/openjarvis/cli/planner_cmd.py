"""``jarvis briefing`` and ``jarvis google`` CLI commands."""

from __future__ import annotations

import getpass
import sys
from pathlib import Path

import click

from openjarvis.audit_log import StructuredAuditLog
from openjarvis.core.paths import get_config_dir
from openjarvis.planner import GoogleWorkspaceService, build_daily_briefing
from openjarvis.security.approval_gate import ApprovalGate
from openjarvis.security.local_vault import LocalVault
from openjarvis.tasks import TaskStore


def _google_config_path() -> Path:
    return get_config_dir() / "google_accounts.json"


def _make_cli_gate() -> ApprovalGate:
    return ApprovalGate(
        confirm_fn=lambda req: click.confirm(f"\n{req.format_prompt()}\nApprove?", default=False)
    )


def _make_vault() -> LocalVault:
    return LocalVault(
        get_config_dir() / "vault",
        totp_prompt_fn=lambda msg: getpass.getpass(msg),
    )


@click.command("briefing")
@click.option("--hours", default=72.0, show_default=True, type=float)
def briefing_cmd(hours: float) -> None:
    """Print today's deterministic daily briefing (agenda, deadlines, failures)."""
    tstore = TaskStore(get_config_dir() / "tasks.db")
    audit = StructuredAuditLog(get_config_dir() / "audit_events.db")
    try:
        rep = build_daily_briefing(
            task_store=tstore,
            events=[],
            audit_log=audit,
            deadline_hours=hours,
        )
    finally:
        tstore.close()
        audit.close()
    click.echo(rep["markdown"])


@click.group("google")
def google() -> None:
    """Vault-backed Google Calendar, Tasks, and approved-account Gmail."""


@google.command("approve-account")
@click.argument("email")
def google_approve_account(email: str) -> None:
    """Explicitly approve an email account for monitoring."""
    svc = GoogleWorkspaceService(
        config_path=_google_config_path(),
        audit_log=StructuredAuditLog(get_config_dir() / "audit_events.db"),
    )
    try:
        svc.approve_account(email, gate=_make_cli_gate())
    except (PermissionError, ValueError) as exc:
        click.echo(str(exc), err=True)
        sys.exit(1)
    click.echo(f"Approved account: {email.strip().lower()}")


@google.command("accounts")
def google_accounts() -> None:
    """List email accounts approved for monitoring."""
    svc = GoogleWorkspaceService(config_path=_google_config_path())
    accts = svc.list_approved_accounts()
    if not accts:
        click.echo("No approved Google accounts.")
        return
    for a in accts:
        click.echo(a)


@google.command("auth")
@click.argument("email")
@click.option(
    "--client-secret",
    required=True,
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help="Path to Google Desktop OAuth client_secret.json (stored outside repo).",
)
def google_auth(email: str, client_secret: Path) -> None:
    """Authorize a Google account and store its token inside LocalVault."""
    v = _make_vault()
    audit = StructuredAuditLog(get_config_dir() / "audit_events.db")
    try:
        tok = v.unlock(reason=f"Store Google OAuth token for {email}")
        svc = GoogleWorkspaceService(
            vault=v,
            config_path=_google_config_path(),
            audit_log=audit,
        )
        svc.authorize_account(email, client_secret, session_token=tok)
        v.lock()
    except Exception as exc:
        click.echo(f"Google auth failed: {exc}", err=True)
        sys.exit(1)
    finally:
        audit.close()
    click.echo(f"Stored encrypted OAuth token for {email} inside LocalVault.")


__all__ = ["briefing_cmd", "google"]
