"""``jarvis browser`` — per-profile Playwright browser hub, playbooks, and public fetch."""

from __future__ import annotations

import getpass
import json
import sys
from pathlib import Path

import click

from openjarvis.audit_log import StructuredAuditLog
from openjarvis.browser_hub import (
    PlaybookRunner,
    ProfileManager,
    fetch_public_page,
    load_playbook,
)
from openjarvis.core.paths import get_config_dir
from openjarvis.security.approval_gate import ApprovalGate
from openjarvis.security.local_vault import LocalVault


def _profiles_dir() -> Path:
    return get_config_dir() / "profiles"


def _playbooks_dir() -> Path:
    return get_config_dir() / "playbooks"


@click.group("browser")
def browser() -> None:
    """Manage per-account Chrome profiles, site playbooks, and safe public fetch."""


@browser.command("profiles")
def browser_profiles() -> None:
    """List isolated persistent browser profiles."""
    pm = ProfileManager(_profiles_dir())
    profs = pm.list_profiles()
    if not profs:
        click.echo(f"No browser profiles yet in {pm.profiles_root}.")
        return
    for name in profs:
        click.echo(name)


@browser.command("open-profile")
@click.argument("profile_name")
@click.option("--url", default="about:blank", help="Initial URL to open in visible Chromium.")
def browser_open_profile(profile_name: str, url: str) -> None:
    """Open a persistent profile in a visible window for initial login / 2FA setup."""
    pm = ProfileManager(_profiles_dir())
    pw, ctx = pm.launch_persistent(profile_name, headless=False)
    try:
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        if url and url != "about:blank":
            page.goto(url)
        click.echo(
            f"Opened profile '{profile_name}' ({pm.profile_dir(profile_name)}). "
            "Sign in / finish 2FA manually, then press Enter here to save & close."
        )
        input()
    finally:
        ctx.close()
        pw.stop()


@browser.command("playbooks")
def browser_playbooks() -> None:
    """List saved Bucket-2 site playbooks."""
    pb_dir = _playbooks_dir()
    if not pb_dir.exists():
        click.echo(f"No playbooks in {pb_dir}. See configs/openjarvis/playbooks/*.example.yaml.")
        return
    files = sorted(pb_dir.glob("*.yaml")) + sorted(pb_dir.glob("*.yml"))
    if not files:
        click.echo(f"No playbooks in {pb_dir}.")
        return
    for f in files:
        click.echo(f.name)


@browser.command("run")
@click.argument("playbook_path", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--param", "params", multiple=True, help="Key=Value parameter (e.g. semester='Sem 4').")
@click.option("--headed", is_flag=True, help="Show visible Chromium window (needed for manual 2FA/CAPTCHA).")
def browser_run(playbook_path: Path, params: tuple[str, ...], headed: bool) -> None:
    """Run a saved Bucket-2 playbook with per-profile Playwright & 3-tier approvals."""
    pb = load_playbook(playbook_path)
    parsed_params: dict[str, str] = {}
    for kv in params:
        if "=" not in kv:
            click.echo(f"Invalid --param {kv!r}; expected key=value.", err=True)
            sys.exit(1)
        k, v = kv.split("=", 1)
        parsed_params[k.strip()] = v.strip()

    gate = ApprovalGate(
        confirm_fn=lambda req: click.confirm(f"\n{req.format_prompt()}\nApprove?", default=False)
    )
    vault = LocalVault(
        get_config_dir() / "vault",
        totp_prompt_fn=lambda msg: getpass.getpass(msg),
    )
    session_token: str | None = None
    if pb.credential_ref and vault.is_initialized:
        session_token = vault.unlock(reason=f"Unlock vault for playbook '{pb.id}'")

    audit = StructuredAuditLog(get_config_dir() / "audit_events.db")
    pm = ProfileManager(_profiles_dir())
    pw, ctx = pm.launch_persistent(pb.profile, headless=not headed)
    try:
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        runner = PlaybookRunner(gate=gate, vault=vault, audit_log=audit)
        res = runner.run(pb, page, params=parsed_params, session_token=session_token)
        click.echo(json.dumps({"status": res.status, "message": res.message, "data": res.data}, indent=2))
        if res.status == "manual_action_required" and headed:
            click.echo("Complete the challenge in the browser window, then press Enter to close.")
            input()
    finally:
        vault.lock()
        ctx.close()
        pw.stop()
        audit.close()


@browser.command("fetch")
@click.argument("url")
def browser_fetch(url: str) -> None:
    """Bucket-1 safe SSRF-checked fetch returning clean framed text."""
    try:
        text = fetch_public_page(url)
    except Exception as exc:
        click.echo(f"Fetch failed: {exc}", err=True)
        sys.exit(1)
    click.echo(text)


__all__ = ["browser"]
