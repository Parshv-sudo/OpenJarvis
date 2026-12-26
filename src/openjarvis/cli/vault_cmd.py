"""``jarvis vault`` — encrypted local vault (DPAPI + Windows Hello + TOTP).

Security rules enforced by this CLI:
- Never accept secrets as command-line arguments (hidden ``getpass`` prompt only).
- Never write plaintext keys to disk (no ``.vault_key`` file).
- Default unlock provider: ``windows_hello`` (connectable: ``totp``).
- Ephemeral sessions stay strictly in memory for the current process/daemon.
"""

from __future__ import annotations

import getpass
import sys
from pathlib import Path

import click
from rich.console import Console
from rich.table import Table

from openjarvis.core.paths import get_config_dir
from openjarvis.security.local_vault import (
    AuthDeniedError,
    LocalVault,
    VaultCorruptedError,
    VaultError,
    WindowsHelloProvider,
)


def _default_vault_dir() -> Path:
    return get_config_dir() / "vault"


def _make_vault() -> LocalVault:
    return LocalVault(
        _default_vault_dir(),
        totp_prompt_fn=lambda msg: getpass.getpass(msg),
    )


@click.group()
def vault() -> None:
    """Manage the encrypted local vault (Windows Hello + pluggable TOTP)."""


@vault.command("init")
@click.option(
    "--provider",
    "providers",
    multiple=True,
    type=click.Choice(["windows_hello", "totp"]),
    help="Unlock provider(s). Defaults to windows_hello.",
)
@click.option(
    "--with-recovery",
    is_flag=True,
    help="Also set an offline scrypt recovery passphrase (prompted hidden).",
)
def vault_init(providers: tuple[str, ...], with_recovery: bool) -> None:
    """Initialize a new AES-256-GCM vault wrapped with Windows DPAPI."""
    console = Console(stderr=True)
    v = _make_vault()
    recovery: str | None = None
    if with_recovery:
        p1 = getpass.getpass("Recovery passphrase (min 12 chars): ")
        if len(p1) < 12:
            console.print("[red]Recovery passphrase must be at least 12 characters.[/red]")
            sys.exit(1)
        p2 = getpass.getpass("Confirm recovery passphrase: ")
        if p1 != p2:
            console.print("[red]Passphrases do not match.[/red]")
            sys.exit(1)
        recovery = p1

    try:
        # TOTP can only be required after enrollment via `jarvis vault enable-totp`.
        chosen = list(providers) if providers else ["windows_hello"]
        if "totp" in chosen:
            chosen = [p for p in chosen if p != "totp"] or ["windows_hello"]
            console.print(
                "[yellow]Note: run `jarvis vault enable-totp` next to enroll TOTP.[/yellow]"
            )
        token = v.init_vault(unlock_providers=chosen, recovery_passphrase=recovery)
        v.lock()
        del token
        console.print(f"[green]Vault initialized at {v.vault_dir}[/green]")
        console.print(f"Unlock providers: {', '.join(chosen)}")
    except (VaultError, ValueError, RuntimeError) as exc:
        console.print(f"[red]Failed to initialize vault: {exc}[/red]")
        sys.exit(1)


@vault.command("status")
def vault_status() -> None:
    """Show non-secret vault configuration and Windows Hello availability."""
    console = Console()
    v = _make_vault()
    info = v.info()
    hello = WindowsHelloProvider().check_availability_detail()
    table = Table(title="Local Vault Status")
    table.add_column("Setting", style="cyan")
    table.add_column("Value")
    table.add_row("Initialized", str(info["initialized"]))
    table.add_row("Directory", str(info["vault_dir"]))
    table.add_row("Unlock providers", ", ".join(info["unlock_providers"]))
    table.add_row("TOTP enrolled", str(info["totp_enabled"]))
    table.add_row("Risky TOTP step-up", str(info["risky_totp_stepup"]))
    table.add_row("Recovery passphrase", str(info["recovery_configured"]))
    table.add_row("Windows Hello check", f"{hello.status} ({'ok' if hello.ok else 'unavailable'})")
    console.print(table)


@vault.command("test-hello")
def vault_test_hello() -> None:
    """Trigger a native Windows Hello prompt to verify the helper works."""
    console = Console(stderr=True)
    res = WindowsHelloProvider().verify("OpenJarvis Windows Hello test")
    if res.ok:
        console.print("[green]Windows Hello verified.[/green]")
    else:
        console.print(f"[red]Windows Hello failed: {res.status} — {res.message}[/red]")
        sys.exit(1)


@vault.command("enable-totp")
@click.option("--as-unlock/--no-as-unlock", default=True, help="Require TOTP on vault unlock.")
@click.option(
    "--for-risky/--no-for-risky",
    default=True,
    help="Require a fresh TOTP code on Tier-3 risky actions.",
)
def vault_enable_totp(as_unlock: bool, for_risky: bool) -> None:
    """Enroll an authenticator app (Aegis / 2FAS / Google Authenticator)."""
    console = Console(stderr=True)
    v = _make_vault()
    try:
        token = v.unlock(reason="Enroll TOTP authenticator")
        totp = v.enable_totp(
            session_token=token,
            enable_as_unlock=as_unlock,
            enable_for_risky_stepup=for_risky,
        )
        click.echo("\nScan this QR code in your authenticator app:\n")
        click.echo(totp.render_ascii_qr())
        click.echo(f"\nOr enter URI manually: {totp.provisioning_uri()}\n")
        console.print("[green]TOTP seed encrypted with Windows DPAPI.[/green]")
        v.lock()
    except (VaultError, AuthDeniedError, VaultCorruptedError) as exc:
        console.print(f"[red]{exc}[/red]")
        sys.exit(1)


@vault.command("add-site")
@click.option("--site-id", required=True, help="Short identifier (e.g. college_portal, tpo).")
@click.option("--label", default="", help="Human-readable label.")
@click.option(
    "--domain",
    "domains",
    multiple=True,
    required=True,
    help="Pinned HTTPS hostname (repeat for multiple exact domains).",
)
def vault_add_site(site_id: str, label: str, domains: tuple[str, ...]) -> None:
    """Save a domain-pinned website credential (prompted hidden, never CLI args)."""
    console = Console(stderr=True)
    v = _make_vault()
    try:
        token = v.unlock(reason=f"Save credentials for {site_id}")
        username = getpass.getpass(f"Username/email for {site_id} (hidden): ")
        password = getpass.getpass(f"Password for {site_id} (hidden): ")
        v.set_site_credential(
            session_token=token,
            site_id=site_id,
            label=label or site_id,
            allowed_domains=list(domains),
            username=username,
            password=password,
        )
        v.lock()
        console.print(f"[green]Saved site credential '{site_id}' (domains: {', '.join(domains)}).[/green]")
    except (VaultError, AuthDeniedError, VaultCorruptedError, ValueError) as exc:
        console.print(f"[red]{exc}[/red]")
        sys.exit(1)


@vault.command("set")
@click.argument("key")
def vault_set(key: str) -> None:
    """Store a named secret (value prompted hidden — NEVER passed on CLI)."""
    console = Console(stderr=True)
    v = _make_vault()
    try:
        token = v.unlock(reason=f"Store secret '{key}'")
        value = getpass.getpass(f"Value for '{key}' (hidden): ")
        v.set_secret(session_token=token, key=key, value=value)
        v.lock()
        console.print(f"[green]Stored secret '{key}'.[/green]")
    except (VaultError, AuthDeniedError, VaultCorruptedError, ValueError) as exc:
        console.print(f"[red]{exc}[/red]")
        sys.exit(1)


@vault.command("list")
def vault_list() -> None:
    """List saved site IDs, pinned domains, and secret key names (no values)."""
    console = Console()
    v = _make_vault()
    try:
        token = v.unlock(reason="List vault entry metadata")
        meta = v.list_metadata(session_token=token)
        v.lock()
    except (VaultError, AuthDeniedError, VaultCorruptedError) as exc:
        Console(stderr=True).print(f"[red]{exc}[/red]")
        sys.exit(1)

    if meta["sites"]:
        t = Table(title="Site Credentials (metadata only)")
        t.add_column("Site ID", style="cyan")
        t.add_column("Label")
        t.add_column("Pinned Domains")
        for s in meta["sites"]:
            t.add_row(s["site_id"], s["label"], ", ".join(s["allowed_domains"]))
        console.print(t)
    if meta["secret_keys"]:
        t2 = Table(title="Secret Keys (values hidden)")
        t2.add_column("Key", style="cyan")
        for k in meta["secret_keys"]:
            t2.add_row(k)
        console.print(t2)
    if not meta["sites"] and not meta["secret_keys"]:
        console.print("[dim]Vault is empty.[/dim]")


@vault.command("remove")
@click.option("--site", is_flag=True, help="Remove a site credential instead of a secret key.")
@click.argument("entry_id")
def vault_remove(site: bool, entry_id: str) -> None:
    """Remove a site credential or named secret from the vault."""
    console = Console(stderr=True)
    v = _make_vault()
    try:
        token = v.unlock(reason=f"Remove '{entry_id}' from vault")
        removed = v.remove_entry(
            session_token=token,
            kind="site" if site else "secret",
            entry_id=entry_id,
        )
        v.lock()
        if removed:
            console.print(f"[green]Removed '{entry_id}'.[/green]")
        else:
            console.print(f"[yellow]Entry '{entry_id}' not found.[/yellow]")
            sys.exit(1)
    except (VaultError, AuthDeniedError, VaultCorruptedError) as exc:
        console.print(f"[red]{exc}[/red]")
        sys.exit(1)


@vault.command("set-recovery")
def vault_set_recovery() -> None:
    """Add or rotate an offline scrypt recovery passphrase."""
    console = Console(stderr=True)
    v = _make_vault()
    try:
        token = v.unlock(reason="Set vault recovery passphrase")
        p1 = getpass.getpass("New recovery passphrase (min 12 chars): ")
        p2 = getpass.getpass("Confirm recovery passphrase: ")
        if p1 != p2:
            console.print("[red]Passphrases do not match.[/red]")
            v.lock()
            sys.exit(1)
        v.set_recovery_passphrase(session_token=token, passphrase=p1)
        v.lock()
        console.print("[green]Recovery passphrase updated.[/green]")
    except (VaultError, AuthDeniedError, VaultCorruptedError, ValueError) as exc:
        console.print(f"[red]{exc}[/red]")
        sys.exit(1)


@vault.command("set-providers")
@click.option(
    "--provider",
    "providers",
    multiple=True,
    required=True,
    type=click.Choice(["windows_hello", "totp"]),
)
def vault_set_providers(providers: tuple[str, ...]) -> None:
    """Configure which unlock providers are required (windows_hello, totp, or both)."""
    console = Console(stderr=True)
    v = _make_vault()
    try:
        token = v.unlock(reason="Change vault unlock providers")
        v.set_unlock_providers(session_token=token, providers=list(providers))
        v.lock()
        console.print(f"[green]Unlock providers updated: {', '.join(providers)}[/green]")
    except (VaultError, AuthDeniedError, VaultCorruptedError, ValueError) as exc:
        console.print(f"[red]{exc}[/red]")
        sys.exit(1)


__all__ = ["vault"]
