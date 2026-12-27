"""Single 3-tier fail-closed approval gate.

Tiers:
- ``SAFE`` (1): read-only / allowlisted inspection. Allowed automatically.
- ``TASK_SCOPED`` (2): low-risk navigation/selection inside an approved task.
  Cached strictly in memory under ``task_id`` and wiped on ``end_task()``.
  NEVER persisted to disk as "always approve".
- ``RISKY`` (3): sending emails/messages, deleting/rescheduling events,
  sharing docs, file writes/deletes, shell/code exec, credential injection,
  leaving allowlisted domains, payments, saving memory/playbooks.
  ALWAYS re-confirms with exact action summary (secrets scrubbed). Optionally
  requires a fresh non-replayed TOTP code (``risky_totp_stepup``).

All paths fail closed: missing callback, error, or non-True response -> DENY.
No LLM tool is allowed to record approvals or grant permanent permissions.
"""

from __future__ import annotations

import threading
import json
import hashlib
import queue
from dataclasses import dataclass, field
from enum import IntEnum
from typing import Any, Callable, Mapping

from openjarvis.security.local_vault.providers import AuthProvider
from openjarvis.security.local_vault.vault import SecretValue

_SENSITIVE_KEY_MARKERS = (
    "password",
    "passwd",
    "secret",
    "token",
    "api_key",
    "apikey",
    "authorization",
    "cookie",
    "credential",
    "otp",
    "totp",
    "pin",
)


class ApprovalTier(IntEnum):
    SAFE = 1
    TASK_SCOPED = 2
    RISKY = 3


class ApprovalDecision(str):
    APPROVED = "approved"
    DENIED = "denied"
    STEPUP_FAILED = "stepup_failed"
    NO_CALLBACK = "no_callback"
    CANCELLED = "cancelled"
    TIMEOUT = "timeout"


def scrub_details(obj: Any) -> Any:
    """Recursively redact SecretValue instances and sensitive-named fields."""
    if isinstance(obj, SecretValue):
        return "<REDACTED>"
    if isinstance(obj, Mapping):
        clean: dict[str, Any] = {}
        for k, v in obj.items():
            key_str = str(k)
            lower = key_str.lower()
            if any(marker in lower for marker in _SENSITIVE_KEY_MARKERS):
                clean[key_str] = "<REDACTED>"
            else:
                clean[key_str] = scrub_details(v)
        return clean
    if isinstance(obj, (list, tuple)):
        return [scrub_details(item) for item in obj]
    return obj


@dataclass(frozen=True)
class ApprovalRequest:
    task_id: str
    action: str
    tier: ApprovalTier
    target: str
    summary: str
    details: dict[str, Any] = field(default_factory=dict)
    initiator: str = "agent"
    require_fresh_totp: bool = False
    # Exact invocation binding fields.  Canonical/normalized values prevent
    # a Tier-2 approval for one tool, actor, capability, or argument set from
    # being reused for another invocation.
    canonical_tool_name: str = ""
    normalized_arguments: str = ""
    actor_id: str = ""
    capability: str = ""
    execution_context: dict[str, Any] = field(default_factory=dict)

    @property
    def fingerprint(self) -> str:
        payload = {
            "tool": self.canonical_tool_name or self.action,
            "arguments": self.normalized_arguments,
            "actor": self.actor_id or self.initiator,
            "capability": self.capability,
            "execution_context": dict(self.execution_context or {}),
            "task": self.task_id,
        }
        encoded = json.dumps(
            payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()

    def format_prompt(self) -> str:
        safe = scrub_details(self.details)
        lines = [
            f"[TIER {int(self.tier)} — {self.tier.name}] {self.action}",
            f"  Target:    {self.target}",
            f"  Initiator: {self.initiator}",
            f"  Summary:   {self.summary}",
        ]
        if safe:
            lines.append(f"  Details:   {safe}")
        if self.require_fresh_totp:
            lines.append("  Step-up:   Fresh 6-digit TOTP code required")
        return "\n".join(lines)


@dataclass(frozen=True)
class ApprovalOutcome:
    allowed: bool
    decision: str
    tier: ApprovalTier
    reason: str = ""
    cached_for_task: bool = False


# Default tool -> tier classification (unknown tools fail safe to RISKY).
DEFAULT_TOOL_TIERS: dict[str, ApprovalTier] = {
    # Tier 1: pure/read-only local inspection
    "think": ApprovalTier.SAFE,
    "calculator": ApprovalTier.SAFE,
    "get_weather": ApprovalTier.SAFE,
    "calendar_upcoming": ApprovalTier.SAFE,
    "calendar_search": ApprovalTier.SAFE,
    "knowledge_search": ApprovalTier.SAFE,
    "memory_retrieve": ApprovalTier.SAFE,
    "memory_search": ApprovalTier.SAFE,
    "list_scheduled_tasks": ApprovalTier.SAFE,
    "channel_list": ApprovalTier.SAFE,
    "channel_status": ApprovalTier.SAFE,
    "agent_list": ApprovalTier.SAFE,
    "git_status": ApprovalTier.SAFE,
    "git_diff": ApprovalTier.SAFE,
    "git_log": ApprovalTier.SAFE,
    "web_search": ApprovalTier.SAFE,
    "browser_extract": ApprovalTier.SAFE,
    "browser_axtree": ApprovalTier.SAFE,
    "file_read": ApprovalTier.TASK_SCOPED,
    "pdf_extract": ApprovalTier.TASK_SCOPED,
    "browser_navigate": ApprovalTier.TASK_SCOPED,
    "browser_click": ApprovalTier.TASK_SCOPED,
    "browser_select": ApprovalTier.TASK_SCOPED,
    "browser_screenshot": ApprovalTier.TASK_SCOPED,
    # Tier 3: ALWAYS re-confirm with exact action summary
    "shell_exec": ApprovalTier.RISKY,
    "docker_shell_exec": ApprovalTier.RISKY,
    "repl": ApprovalTier.RISKY,
    "code_interpreter": ApprovalTier.RISKY,
    "code_interpreter_docker": ApprovalTier.RISKY,
    "file_write": ApprovalTier.RISKY,
    "apply_patch": ApprovalTier.RISKY,
    "git_commit": ApprovalTier.RISKY,
    "db_query": ApprovalTier.RISKY,
    "http_request": ApprovalTier.RISKY,
    "browser_type": ApprovalTier.RISKY,
    "browser_login": ApprovalTier.RISKY,
    "channel_send": ApprovalTier.RISKY,
    "skill_manage": ApprovalTier.RISKY,
    "memory_manage": ApprovalTier.RISKY,
    "user_profile_manage": ApprovalTier.RISKY,
    "schedule_task": ApprovalTier.RISKY,
    "cancel_scheduled_task": ApprovalTier.RISKY,
    "agent_spawn": ApprovalTier.RISKY,
    "agent_kill": ApprovalTier.RISKY,
    "record_decision": ApprovalTier.RISKY,
    "execute_pending_actions": ApprovalTier.RISKY,
}


def classify_tool_tier(tool_name: str, *, explicit_requires_confirmation: bool = False) -> ApprovalTier:
    """Return the ApprovalTier for *tool_name* (unknown tools default to RISKY)."""
    if explicit_requires_confirmation:
        return ApprovalTier.RISKY
    return DEFAULT_TOOL_TIERS.get(tool_name, ApprovalTier.RISKY)


class ApprovalGate:
    """Central 3-tier fail-closed approval gate (no bypass flags)."""

    def __init__(
        self,
        *,
        confirm_fn: Callable[[ApprovalRequest], bool] | None = None,
        stepup_provider: AuthProvider | None = None,
        tool_tiers: Mapping[str, ApprovalTier] | None = None,
        confirmation_timeout_seconds: float = 30.0,
        timeout_seconds: float | None = None,
    ) -> None:
        self._confirm_fn = confirm_fn
        self._stepup_provider = stepup_provider
        self._tool_tiers = dict(DEFAULT_TOOL_TIERS)
        if tool_tiers:
            self._tool_tiers.update(tool_tiers)
        configured_timeout = (
            timeout_seconds
            if timeout_seconds is not None
            else confirmation_timeout_seconds
        )
        if (
            isinstance(configured_timeout, bool)
            or not isinstance(configured_timeout, (int, float))
            or configured_timeout <= 0
        ):
            raise ValueError("confirmation timeout must be positive")
        self._confirmation_timeout_seconds = float(configured_timeout)
        self._lock = threading.RLock()
        # In-memory ONLY: task_id -> set of (action, target) scopes.
        self._task_approvals: dict[str, set[tuple[str, str]]] = {}
        self._task_fingerprints: dict[str, set[str]] = {}

    def set_stepup_provider(self, provider: AuthProvider | None) -> None:
        with self._lock:
            self._stepup_provider = provider

    def tier_for(self, tool_name: str, *, explicit_requires_confirmation: bool = False) -> ApprovalTier:
        if explicit_requires_confirmation:
            return ApprovalTier.RISKY
        return self._tool_tiers.get(tool_name, ApprovalTier.RISKY)

    def approve_task_scope(
        self,
        task_id: str,
        action: str,
        target: str = "*",
        *,
        canonical_tool_name: str = "",
        normalized_arguments: str = "",
        actor_id: str = "",
        capability: str = "",
        execution_context: dict[str, Any] | None = None,
    ) -> None:
        """Grant an in-memory Tier-2 approval scoped strictly to *task_id*."""
        if not task_id:
            raise ValueError("task_id is required for task-scoped approvals.")
        with self._lock:
            self._task_approvals.setdefault(task_id, set()).add((action, target))
            if canonical_tool_name:
                binding = ApprovalRequest(
                    task_id=task_id,
                    action=action,
                    tier=ApprovalTier.TASK_SCOPED,
                    target=target,
                    summary="",
                    canonical_tool_name=canonical_tool_name,
                    normalized_arguments=normalized_arguments,
                    actor_id=actor_id,
                    capability=capability,
                    execution_context=dict(execution_context or {}),
                )
                self._task_fingerprints.setdefault(task_id, set()).add(
                    binding.fingerprint
                )

    def end_task(self, task_id: str) -> None:
        """Wipe all Tier-2 approvals associated with *task_id*."""
        with self._lock:
            self._task_approvals.pop(task_id, None)
            self._task_fingerprints.pop(task_id, None)

    def clear_all_tasks(self) -> None:
        with self._lock:
            self._task_approvals.clear()
            self._task_fingerprints.clear()

    def _has_task_scope(self, task_id: str, action: str, target: str) -> bool:
        with self._lock:
            scopes = self._task_approvals.get(task_id)
            if not scopes:
                return False
            return (
                (action, target) in scopes
                or (action, "*") in scopes
                or ("*", target) in scopes
                or ("*", "*") in scopes
            )

    def request_approval(self, req: ApprovalRequest) -> ApprovalOutcome:
        """Evaluate *req* strictly and fail closed on any missing/failed check."""
        if req.tier == ApprovalTier.SAFE:
            return ApprovalOutcome(True, ApprovalDecision.APPROVED, req.tier)

        if req.tier == ApprovalTier.TASK_SCOPED:
            if req.task_id:
                with self._lock:
                    exact = self._task_fingerprints.get(req.task_id, set())
                if req.canonical_tool_name and req.fingerprint in exact:
                    return ApprovalOutcome(
                        True,
                        ApprovalDecision.APPROVED,
                        req.tier,
                        cached_for_task=True,
                    )
                # Once an exact binding exists for the task, no legacy broad
                # scope may authorize a modified or unrelated invocation.
                if req.canonical_tool_name and exact:
                    return ApprovalOutcome(
                        False,
                        ApprovalDecision.DENIED,
                        req.tier,
                        reason="Task-scoped approval is bound to different exact arguments or context.",
                    )
            if req.task_id and self._has_task_scope(req.task_id, req.action, req.target):
                return ApprovalOutcome(
                    True,
                    ApprovalDecision.APPROVED,
                    req.tier,
                    cached_for_task=True,
                )

        # Tier-2 without prior task approval, OR any Tier-3 risky action:
        # ALWAYS invoke interactive confirmation (Tier-3 is never cached!).
        if self._confirm_fn is None:
            return ApprovalOutcome(
                False,
                ApprovalDecision.NO_CALLBACK,
                req.tier,
                reason=f"Action {req.action!r} requires explicit user approval (no callback).",
            )

        scrubbed_req = ApprovalRequest(
            task_id=req.task_id,
            action=req.action,
            tier=req.tier,
            target=req.target,
            summary=req.summary,
            details=scrub_details(req.details),
            initiator=req.initiator,
            require_fresh_totp=req.require_fresh_totp or (
                req.tier == ApprovalTier.RISKY and self._stepup_provider is not None
            ),
            canonical_tool_name=req.canonical_tool_name or req.action,
            normalized_arguments=req.normalized_arguments,
            actor_id=req.actor_id or req.initiator,
            capability=req.capability,
            execution_context=dict(req.execution_context or {}),
        )
        try:
            result_queue: queue.Queue[tuple[str, Any]] = queue.Queue(maxsize=1)

            def _invoke() -> None:
                try:
                    result_queue.put(("result", self._confirm_fn(scrubbed_req)))
                except BaseException as exc:
                    result_queue.put(("error", exc))

            worker = threading.Thread(
                target=_invoke,
                name="openjarvis-approval-confirm",
                daemon=True,
            )
            worker.start()
            try:
                status, value = result_queue.get(
                    timeout=self._confirmation_timeout_seconds
                )
            except queue.Empty:
                return ApprovalOutcome(
                    False,
                    ApprovalDecision.TIMEOUT,
                    req.tier,
                    reason="Approval confirmation timed out.",
                )
            if status == "error":
                raise value
            approved = value
        except Exception as exc:
            return ApprovalOutcome(
                False,
                ApprovalDecision.DENIED,
                req.tier,
                reason=f"Approval callback error (fail-closed): {exc}",
            )

        if approved is not True:
            return ApprovalOutcome(
                False,
                ApprovalDecision.DENIED,
                req.tier,
                reason=f"User denied action {req.action!r}.",
            )

        # Optional fresh TOTP step-up for Tier-3 risky actions.
        if scrubbed_req.require_fresh_totp:
            with self._lock:
                stepup = self._stepup_provider
            if stepup is None:
                return ApprovalOutcome(
                    False,
                    ApprovalDecision.STEPUP_FAILED,
                    req.tier,
                    reason="Fresh TOTP step-up required, but no step-up provider is configured.",
                )
            res = stepup.verify(
                f"Confirm risky action: {req.action} on {req.target}",
                require_fresh=True,
            )
            if not res.ok:
                return ApprovalOutcome(
                    False,
                    ApprovalDecision.STEPUP_FAILED,
                    req.tier,
                    reason=f"Step-up denied ({res.status}): {res.message}",
                )

        return ApprovalOutcome(True, ApprovalDecision.APPROVED, req.tier)


__all__ = [
    "ApprovalDecision",
    "ApprovalGate",
    "ApprovalOutcome",
    "ApprovalRequest",
    "ApprovalTier",
    "DEFAULT_TOOL_TIERS",
    "classify_tool_tier",
    "scrub_details",
]
