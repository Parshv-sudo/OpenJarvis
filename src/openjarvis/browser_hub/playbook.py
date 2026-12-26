"""Bucket-2 deterministic site playbooks (attendance, VOLP, TPO, repeat portals).

Security & anti-bot guarantees:
- Zero-exposure credential login: ``ensure_logged_in`` pulls credentials from
  ``LocalVault.get_for_domain(...)`` strictly inside Python after checking
  HTTPS + exact pinned hostname. Values NEVER enter LLM prompts, logs, or output.
- Never bypasses CAPTCHAs or 2FA: detects common gates/OTP fields and pauses
  cleanly with ``status="manual_action_required"`` so the user completes them
  directly in a visible window.
- Supports ``select`` / ``select_if_param`` (``page.select_option``) for
  dropdowns such as college attendance semesters.
- Saving or modifying playbooks requires Tier-3 ``ApprovalGate`` approval.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from openjarvis.browser_hub.profiles import is_url_allowed, normalize_hostname
from openjarvis.browser_hub.public_fetch import frame_untrusted_web
from openjarvis.security.approval_gate import (
    ApprovalGate,
    ApprovalRequest,
    ApprovalTier,
)
from openjarvis.security.local_vault import LocalVault
from openjarvis.security.ssrf import check_ssrf

_CAPTCHA_RE = re.compile(
    r"(recaptcha|hcaptcha|turnstile|cf-challenge|verify you are human|i am not a robot)",
    re.I,
)
_OTP_HINT_RE = re.compile(
    r"(one[- ]?time|2fa|two[- ]?factor|verification code|enter otp|authenticator code)",
    re.I,
)


@dataclass(frozen=True)
class PlaybookStep:
    action: str
    args: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Playbook:
    id: str
    label: str
    profile: str
    allowed_domains: tuple[str, ...]
    start_url: str
    steps: tuple[PlaybookStep, ...]
    credential_ref: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "label": self.label,
            "profile": self.profile,
            "allowed_domains": list(self.allowed_domains),
            "start_url": self.start_url,
            "credential_ref": self.credential_ref,
            "steps": [{s.action: dict(s.args)} for s in self.steps],
        }


@dataclass(frozen=True)
class PlaybookRunResult:
    playbook_id: str
    status: str  # "ok" | "manual_action_required" | "denied" | "error"
    data: dict[str, Any] = field(default_factory=dict)
    message: str = ""
    steps_completed: int = 0


def load_playbook(path: Path) -> Playbook:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"Playbook at {path} must be a YAML mapping.")
    allowed = tuple(normalize_hostname(d) for d in raw.get("allowed_domains", []))
    if not allowed:
        raise ValueError(f"Playbook {raw.get('id')!r} must define non-empty allowed_domains.")
    steps: list[PlaybookStep] = []
    for item in raw.get("steps", []):
        if not isinstance(item, dict) or len(item) != 1:
            raise ValueError(f"Invalid playbook step entry: {item!r}")
        action, step_args = next(iter(item.items()))
        if not isinstance(step_args, dict):
            raise ValueError(f"Step {action!r} arguments must be a mapping.")
        steps.append(PlaybookStep(action=str(action).strip(), args=dict(step_args)))
    return Playbook(
        id=str(raw["id"]).strip(),
        label=str(raw.get("label") or raw["id"]).strip(),
        profile=str(raw["profile"]).strip(),
        allowed_domains=allowed,
        start_url=str(raw["start_url"]).strip(),
        credential_ref=str(raw.get("credential_ref") or "").strip(),
        steps=tuple(steps),
    )


def save_playbook_with_approval(
    playbook: Playbook,
    playbooks_dir: Path,
    *,
    gate: ApprovalGate,
    initiator: str = "user",
) -> Path:
    """Persist a playbook ONLY after Tier-3 approval showing exact YAML steps."""
    safe_id = re.sub(r"[^a-z0-9_-]", "", playbook.id.strip().lower())
    if not safe_id:
        raise ValueError(f"Invalid playbook id: {playbook.id!r}")
    target = Path(playbooks_dir) / f"{safe_id}.yaml"
    rendered = yaml.safe_dump(playbook.to_dict(), sort_keys=False)
    outcome = gate.request_approval(
        ApprovalRequest(
            task_id=f"save_pb_{safe_id}",
            action="playbook.save",
            tier=ApprovalTier.RISKY,
            target=str(target),
            summary=f"Save browser playbook '{playbook.label}' (profile={playbook.profile}, domains={list(playbook.allowed_domains)})",
            details={"yaml": rendered},
            initiator=initiator,
        )
    )
    if not outcome.allowed:
        raise PermissionError(f"Playbook save denied: {outcome.reason}")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(rendered, encoding="utf-8")
    return target


def detect_manual_gate(page_html_or_text: str) -> str | None:
    """Detect CAPTCHA/anti-bot or 2FA/OTP prompts so we pause cleanly for the user."""
    text = page_html_or_text or ""
    if _CAPTCHA_RE.search(text):
        return "CAPTCHA or human-verification challenge detected. Complete it manually in a visible browser window."
    if _OTP_HINT_RE.search(text):
        return "2FA/OTP verification required. Enter the code yourself in the visible browser window."
    return None


class PlaybookRunner:
    """Executes Bucket-2 playbooks against a Playwright Page (or mock in tests)."""

    def __init__(
        self,
        *,
        gate: ApprovalGate,
        vault: LocalVault | None = None,
        audit_log: Any | None = None,
    ) -> None:
        self._gate = gate
        self._vault = vault
        self._audit_log = audit_log

    def _audit(self, playbook_id: str, status: str, *, data_accessed: list[str] | None = None, error: str = "") -> None:
        if self._audit_log is None:
            return
        try:
            self._audit_log.record(
                event_type="browser_playbook",
                action=f"playbook.{playbook_id}",
                initiator="browser_hub",
                status=status,
                data_accessed=data_accessed or [],
                error_summary=error,
            )
        except Exception:
            pass

    def _require_allowed_url(self, playbook: Playbook, url: str) -> None:
        if not is_url_allowed(url, playbook.allowed_domains, require_https=True):
            raise PermissionError(
                f"URL {url!r} is outside playbook {playbook.id!r} allowed_domains {playbook.allowed_domains!r}."
            )
        ssrf_err = check_ssrf(url)
        if ssrf_err:
            raise PermissionError(f"Blocked by SSRF policy: {ssrf_err}")

    def run(
        self,
        playbook: Playbook,
        page: Any,
        *,
        params: dict[str, str] | None = None,
        session_token: str | None = None,
        task_id: str | None = None,
    ) -> PlaybookRunResult:
        """Run *playbook* step by step, pausing cleanly on 2FA/CAPTCHA or denials."""
        run_params = dict(params or {})
        tid = task_id or f"pb_{playbook.id}"
        extracted: dict[str, Any] = {}
        completed = 0

        try:
            self._require_allowed_url(playbook, playbook.start_url)
            for step in playbook.steps:
                act = step.action
                args = step.args

                if act == "goto":
                    url = str(args["url"])
                    self._require_allowed_url(playbook, url)
                    oc = self._gate.request_approval(
                        ApprovalRequest(
                            task_id=tid,
                            action="browser_navigate",
                            tier=ApprovalTier.TASK_SCOPED,
                            target=url,
                            summary=f"Navigate to {url}",
                            initiator=f"playbook:{playbook.id}",
                        )
                    )
                    if not oc.allowed:
                        self._audit(playbook.id, "denied", error=oc.reason)
                        return PlaybookRunResult(playbook.id, "denied", extracted, oc.reason, completed)
                    page.goto(url, wait_until=args.get("wait_until", "domcontentloaded"))

                elif act == "check_2fa_or_captcha":
                    content = page.content()
                    gate_msg = detect_manual_gate(content)
                    if gate_msg:
                        self._audit(playbook.id, "manual_action_required", error=gate_msg)
                        return PlaybookRunResult(playbook.id, "manual_action_required", extracted, gate_msg, completed)

                elif act == "ensure_logged_in":
                    user_sel = str(args["user"])
                    pass_sel = str(args["pass"])
                    submit_sel = str(args["submit"])
                    if page.locator(pass_sel).count() > 0:
                        if not playbook.credential_ref:
                            return PlaybookRunResult(
                                playbook.id, "error", extracted,
                                "Login form visible but playbook has no credential_ref.", completed,
                            )
                        if self._vault is None or not session_token:
                            return PlaybookRunResult(
                                playbook.id, "manual_action_required", extracted,
                                "Vault is locked; unlock vault (Windows Hello/TOTP) to sign in.", completed,
                            )
                        current_url = str(page.url)
                        self._require_allowed_url(playbook, current_url)
                        # Tier-3 confirmation before injecting credentials (values never shown!).
                        oc = self._gate.request_approval(
                            ApprovalRequest(
                                task_id=tid,
                                action="browser_login",
                                tier=ApprovalTier.RISKY,
                                target=current_url,
                                summary=f"Inject saved login for '{playbook.credential_ref}' into {current_url}",
                                details={"site_id": playbook.credential_ref, "url": current_url},
                                initiator=f"playbook:{playbook.id}",
                            )
                        )
                        if not oc.allowed:
                            self._audit(playbook.id, "denied", error=oc.reason)
                            return PlaybookRunResult(playbook.id, "denied", extracted, oc.reason, completed)
                        # Zero-exposure lookup: credentials stay inside Python only.
                        cred = self._vault.get_for_domain(
                            playbook.credential_ref,
                            current_url,
                            session_token=session_token,
                        )
                        page.fill(user_sel, cred.username.expose())
                        page.fill(pass_sel, cred.password.expose())
                        page.click(submit_sel)
                        page.wait_for_load_state("domcontentloaded")
                        # Immediately check if login led to a 2FA/CAPTCHA challenge.
                        gate_msg = detect_manual_gate(page.content())
                        if gate_msg:
                            self._audit(playbook.id, "manual_action_required", error=gate_msg)
                            return PlaybookRunResult(playbook.id, "manual_action_required", extracted, gate_msg, completed)

                elif act == "click":
                    oc = self._gate.request_approval(
                        ApprovalRequest(
                            task_id=tid,
                            action="browser_click",
                            tier=ApprovalTier.TASK_SCOPED,
                            target=str(page.url),
                            summary=f"Click {args.get('text') or args.get('selector')}",
                            initiator=f"playbook:{playbook.id}",
                        )
                    )
                    if not oc.allowed:
                        return PlaybookRunResult(playbook.id, "denied", extracted, oc.reason, completed)
                    if "selector" in args:
                        page.click(str(args["selector"]))
                    else:
                        page.get_by_text(str(args["text"]), exact=bool(args.get("exact", False))).first.click()
                    page.wait_for_load_state("domcontentloaded")

                elif act in {"select", "select_if_param"}:
                    sel = str(args["selector"])
                    if act == "select_if_param":
                        pname = str(args["param"])
                        value = run_params.get(pname, "").strip()
                        if not value:
                            completed += 1
                            continue
                    else:
                        value = str(args.get("label") or args.get("value") or "")
                    oc = self._gate.request_approval(
                        ApprovalRequest(
                            task_id=tid,
                            action="browser_select",
                            tier=ApprovalTier.TASK_SCOPED,
                            target=sel,
                            summary=f"Select '{value}' in dropdown {sel}",
                            initiator=f"playbook:{playbook.id}",
                        )
                    )
                    if not oc.allowed:
                        return PlaybookRunResult(playbook.id, "denied", extracted, oc.reason, completed)
                    page.select_option(sel, label=value)
                    page.wait_for_load_state("domcontentloaded")

                elif act == "extract_table":
                    sel = str(args["selector"])
                    key = str(args.get("as") or "table")
                    table_data = page.eval_on_selector(
                        sel,
                        """(el) => {
                            const headers = [...el.querySelectorAll('thead th, tr:first-child th')].map(t => t.innerText.trim());
                            const rows = [...el.querySelectorAll('tbody tr')].map(tr =>
                                [...tr.querySelectorAll('td')].map(td => td.innerText.trim())
                            ).filter(r => r.length > 0);
                            return { headers, rows };
                        }""",
                    )
                    extracted[key] = table_data

                elif act == "extract_text":
                    sel = str(args.get("selector", "body"))
                    key = str(args.get("as") or "text")
                    raw_text = page.locator(sel).first.inner_text()
                    extracted[key] = frame_untrusted_web(str(page.url), raw_text)

                else:
                    return PlaybookRunResult(
                        playbook.id, "error", extracted, f"Unsupported playbook step action: {act!r}", completed
                    )
                completed += 1

            self._audit(playbook.id, "ok", data_accessed=[f"profile:{playbook.profile}", *playbook.allowed_domains])
            return PlaybookRunResult(playbook.id, "ok", extracted, "Completed.", completed)
        except Exception as exc:
            self._audit(playbook.id, "failed", error=str(exc))
            return PlaybookRunResult(playbook.id, "error", extracted, str(exc), completed)
        finally:
            # Wipe Tier-2 task-scoped approvals immediately when the playbook finishes.
            self._gate.end_task(tid)


__all__ = [
    "Playbook",
    "PlaybookRunResult",
    "PlaybookRunner",
    "PlaybookStep",
    "detect_manual_gate",
    "load_playbook",
    "save_playbook_with_approval",
]
