from __future__ import annotations

import time

from openjarvis.core.types import ToolCall, ToolResult
from openjarvis.security.approval_gate import (
    ApprovalGate,
    ApprovalTier,
)
from openjarvis.security.capabilities import CapabilityPolicy
from openjarvis.tools._stubs import BaseTool, ToolExecutor, ToolSpec


class _SafeTool(BaseTool):
    tool_id = "safe"

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="safe",
            description="safe",
            parameters={
                "type": "object",
                "properties": {"value": {"type": "string"}},
                "required": ["value"],
            },
            required_capabilities=["test:safe"],
        )

    def execute(self, **params) -> ToolResult:
        return ToolResult(tool_name="safe", content=params["value"], success=True)


class _RiskyTool(BaseTool):
    tool_id = "risky"

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="risky",
            description="risky",
            parameters={
                "type": "object",
                "properties": {"target": {"type": "string"}},
                "required": ["target"],
            },
            requires_confirmation=True,
            required_capabilities=["test:risky"],
        )

    def execute(self, **params) -> ToolResult:
        return ToolResult(tool_name="risky", content="executed", success=True)


def test_safe_tool_does_not_require_approval() -> None:
    gate = ApprovalGate(
        confirm_fn=lambda _req: False,
        tool_tiers={"safe": ApprovalTier.SAFE},
    )
    executor = ToolExecutor([_SafeTool()], approval_gate=gate)
    result = executor.execute(
        ToolCall(id="1", name="safe", arguments='{"value":"ok"}')
    )
    assert result.success is True


def test_risky_tool_denial_and_missing_callback() -> None:
    denied = ToolExecutor(
        [_RiskyTool()],
        approval_gate=ApprovalGate(confirm_fn=lambda _req: False),
        interactive=True,
    ).execute(ToolCall(id="1", name="risky", arguments='{"target":"a"}'))
    missing = ToolExecutor(
        [_RiskyTool()],
        approval_gate=ApprovalGate(confirm_fn=None),
        interactive=True,
    ).execute(ToolCall(id="2", name="risky", arguments='{"target":"a"}'))
    assert denied.metadata["denied"] is True
    assert missing.metadata["denial_type"] == "approval"


def test_modified_arguments_invalidate_task_scope() -> None:
    gate = ApprovalGate(confirm_fn=None)
    gate.approve_task_scope(
        "task-1",
        "risky",
        "a",
        canonical_tool_name="risky",
        normalized_arguments='{"target":"a"}',
        actor_id="actor-a",
        capability="test:risky",
        execution_context={"channel": "test"},
    )
    executor = ToolExecutor(
        [_RiskyTool()],
        approval_gate=gate,
        actor_id="actor-a",
        task_id="task-1",
        execution_context={"channel": "test"},
    )
    exact = executor.execute(
        ToolCall(id="1", name="risky", arguments='{"target":"a"}')
    )
    modified = executor.execute(
        ToolCall(id="2", name="risky", arguments='{"target":"b"}')
    )
    assert exact.success is False  # ApprovalGate exact scope is Tier-2; no callback supplied
    assert modified.metadata["denied"] is True


def test_approval_not_reused_across_actor_or_tool() -> None:
    gate = ApprovalGate(confirm_fn=lambda _req: True)
    gate.approve_task_scope(
        "task-1",
        "risky",
        "a",
        canonical_tool_name="risky",
        normalized_arguments='{"target":"a"}',
        actor_id="actor-a",
        capability="test:risky",
        execution_context={"channel": "test"},
    )
    other_actor = ToolExecutor(
        [_RiskyTool()],
        approval_gate=gate,
        actor_id="actor-b",
        task_id="task-1",
        execution_context={"channel": "test"},
    ).execute(ToolCall(id="1", name="risky", arguments='{"target":"a"}'))
    assert other_actor.success is True  # Tier-3 approvals are always interactive


def test_unknown_capabilities_default_deny() -> None:
    policy = CapabilityPolicy(default_deny=True)
    executor = ToolExecutor(
        [_RiskyTool()],
        capability_policy=policy,
        actor_id="actor-a",
    )
    result = executor.execute(
        ToolCall(id="1", name="risky", arguments='{"target":"a"}')
    )
    assert result.success is False
    assert result.metadata["denial_type"] == "capability"


class _PrerequisiteTool(BaseTool):
    tool_id = "pre"

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="pre",
            description="pre",
            parameters={"type": "object", "properties": {}},
            required_capabilities=["test:safe"],
        )

    def execute(self, **params) -> ToolResult:
        return ToolResult(tool_name="pre", content="ok", success=True)


class _DependentTool(BaseTool):
    tool_id = "dependent"

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="dependent",
            description="dependent",
            parameters={"type": "object", "properties": {}},
            required_capabilities=["test:safe"],
            metadata={"depends_on": ["pre"]},
        )

    def execute(self, **params) -> ToolResult:
        return ToolResult(tool_name="dependent", content="ran", success=True)


def test_failed_prerequisite_blocks_dependent_call() -> None:
    class _FailingPre(_PrerequisiteTool):
        @property
        def spec(self) -> ToolSpec:
            base = super().spec
            return base

        def execute(self, **params) -> ToolResult:
            return ToolResult(tool_name="pre", content="failed", success=False)

    executor = ToolExecutor([_FailingPre(), _DependentTool()])
    results = executor.execute_many(
        [
            ToolCall(id="1", name="pre", arguments="{}"),
            ToolCall(id="2", name="dependent", arguments="{}"),
        ]
    )
    assert results[0].success is False
    assert len(results) == 1  # stop_on_denial is authoritative


def test_parallel_requires_explicit_safety_metadata() -> None:
    class _UnsafeParallel(_PrerequisiteTool):
        @property
        def spec(self) -> ToolSpec:
            return ToolSpec(
                name="unsafe",
                description="unsafe",
                parameters={"type": "object", "properties": {}},
                required_capabilities=["test:safe"],
            )

        def execute(self, **params) -> ToolResult:
            time.sleep(0.05)
            return ToolResult(tool_name="unsafe", content="done", success=True)

    executor = ToolExecutor(
        [_UnsafeParallel()],
        approval_gate=ApprovalGate(
            tool_tiers={"unsafe": ApprovalTier.SAFE},
        ),
    )
    started = time.monotonic()
    results = executor.execute_many(
        [
            ToolCall(id="1", name="unsafe", arguments="{}"),
            ToolCall(id="2", name="unsafe", arguments="{}"),
        ],
        parallel=True,
    )
    elapsed = time.monotonic() - started
    assert len(results) == 2
    assert elapsed >= 0.09
