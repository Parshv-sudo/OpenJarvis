"""Selective opt-in long-term memory.

Nothing is stored automatically. Every write either:
- comes directly from an explicit user command, or
- is proposed as a recurring pattern and requires Tier-3 ApprovalGate approval
  showing the exact text before hitting SQLite.
"""

from __future__ import annotations

import sqlite3
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from openjarvis.security.approval_gate import (
    ApprovalGate,
    ApprovalRequest,
    ApprovalTier,
)

_VALID_CATEGORIES = frozenset({"preference", "project", "habit", "pattern", "fact"})

_SCHEMA = """
CREATE TABLE IF NOT EXISTS selective_memories (
    id             TEXT PRIMARY KEY,
    category       TEXT NOT NULL,
    content        TEXT NOT NULL,
    source         TEXT NOT NULL,
    created_at_utc TEXT NOT NULL
);
"""


@dataclass(frozen=True)
class MemoryEntry:
    id: str
    category: str
    content: str
    source: str
    created_at_utc: str


class SelectiveMemoryStore:
    """Explicit opt-in memory store (never records chats or tool dumps silently)."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(_SCHEMA)
        self._conn.commit()
        try:
            self.db_path.chmod(0o600)
        except OSError:
            pass
        # Proposed patterns stay strictly in RAM until explicitly approved.
        self._pending_proposals: dict[str, tuple[str, str, str]] = {}

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def propose_pattern(self, content: str, *, category: str = "pattern", source: str = "observer") -> str:
        """Stage a candidate memory in RAM (NOT saved until approved)."""
        cat = category.strip().lower()
        if cat not in _VALID_CATEGORIES:
            raise ValueError(f"Invalid memory category {category!r}")
        text = (content or "").strip()
        if not text:
            raise ValueError("Memory content cannot be empty.")
        pid = f"prop_{uuid.uuid4().hex[:8]}"
        with self._lock:
            self._pending_proposals[pid] = (cat, text, source.strip() or "observer")
        return pid

    def list_proposals(self) -> list[dict[str, str]]:
        with self._lock:
            return [
                {"id": pid, "category": cat, "content": text, "source": src}
                for pid, (cat, text, src) in self._pending_proposals.items()
            ]

    def save_with_approval(
        self,
        content: str,
        *,
        category: str = "fact",
        source: str = "user",
        gate: ApprovalGate,
        task_id: str = "memory",
    ) -> MemoryEntry:
        """Persist *content* ONLY if the Tier-3 ApprovalGate explicitly approves."""
        cat = category.strip().lower()
        if cat not in _VALID_CATEGORIES:
            raise ValueError(f"Invalid memory category {category!r}")
        text = (content or "").strip()
        if not text:
            raise ValueError("Memory content cannot be empty.")
        outcome = gate.request_approval(
            ApprovalRequest(
                task_id=task_id,
                action="memory_save",
                tier=ApprovalTier.RISKY,
                target="selective_memory.db",
                summary=f"Save {cat} to long-term memory",
                details={"category": cat, "content": text, "source": source},
                initiator=source,
            )
        )
        if not outcome.allowed:
            raise PermissionError(f"Memory save denied: {outcome.reason}")
        return self._insert(cat, text, source)

    def approve_proposal(self, proposal_id: str, *, gate: ApprovalGate) -> MemoryEntry:
        with self._lock:
            item = self._pending_proposals.get(proposal_id)
        if item is None:
            raise KeyError(f"Unknown proposal_id: {proposal_id!r}")
        cat, text, src = item
        entry = self.save_with_approval(text, category=cat, source=src, gate=gate, task_id=proposal_id)
        with self._lock:
            self._pending_proposals.pop(proposal_id, None)
        return entry

    def discard_proposal(self, proposal_id: str) -> bool:
        with self._lock:
            return self._pending_proposals.pop(proposal_id, None) is not None

    def _insert(self, category: str, content: str, source: str) -> MemoryEntry:
        mid = f"mem_{uuid.uuid4().hex[:10]}"
        ts = datetime.now(timezone.utc).isoformat()
        with self._lock:
            self._conn.execute(
                "INSERT INTO selective_memories (id, category, content, source, created_at_utc) VALUES (?, ?, ?, ?, ?)",
                (mid, category, content, source, ts),
            )
            self._conn.commit()
        return MemoryEntry(id=mid, category=category, content=content, source=source, created_at_utc=ts)

    def list_memories(self, *, category: str | None = None) -> list[MemoryEntry]:
        with self._lock:
            if category:
                rows = self._conn.execute(
                    "SELECT * FROM selective_memories WHERE category = ? ORDER BY created_at_utc DESC",
                    (category.strip().lower(),),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM selective_memories ORDER BY created_at_utc DESC"
                ).fetchall()
        return [
            MemoryEntry(
                id=str(r["id"]),
                category=str(r["category"]),
                content=str(r["content"]),
                source=str(r["source"]),
                created_at_utc=str(r["created_at_utc"]),
            )
            for r in rows
        ]

    def search(self, query: str) -> list[MemoryEntry]:
        needle = f"%{(query or '').strip().lower()}%"
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM selective_memories WHERE lower(content) LIKE ? ORDER BY created_at_utc DESC",
                (needle,),
            ).fetchall()
        return [
            MemoryEntry(
                id=str(r["id"]),
                category=str(r["category"]),
                content=str(r["content"]),
                source=str(r["source"]),
                created_at_utc=str(r["created_at_utc"]),
            )
            for r in rows
        ]

    def delete(self, memory_id: str) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM selective_memories WHERE id = ?", (memory_id,))
            self._conn.commit()
            return cur.rowcount > 0


__all__ = ["MemoryEntry", "SelectiveMemoryStore"]
