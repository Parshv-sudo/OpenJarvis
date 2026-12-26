"""Structured metadata-only audit log with hash chaining, reports, and gzip archival.

Never stores raw secrets, email bodies, passwords, or full prompt dumps.
Records: what happened, when, why, who/what initiated it, what data was
accessed, approval tier/result, outcome status, error summary, and duration.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import sqlite3
import threading
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from openjarvis.security.approval_gate import scrub_details

_GENESIS_HASH = "0" * 64

_SCHEMA = """
CREATE TABLE IF NOT EXISTS audit_events (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp_utc   TEXT    NOT NULL,
    event_type      TEXT    NOT NULL,
    action          TEXT    NOT NULL,
    why             TEXT    NOT NULL DEFAULT '',
    initiator       TEXT    NOT NULL,
    data_accessed   TEXT    NOT NULL DEFAULT '[]',
    approval_tier   INTEGER NOT NULL DEFAULT 1,
    approval_result TEXT    NOT NULL DEFAULT 'n/a',
    status          TEXT    NOT NULL,
    error_summary   TEXT    NOT NULL DEFAULT '',
    duration_ms     REAL    NOT NULL DEFAULT 0.0,
    prev_hash       TEXT    NOT NULL,
    entry_hash      TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_audit_ts ON audit_events(timestamp_utc);
CREATE INDEX IF NOT EXISTS idx_audit_status ON audit_events(status);
CREATE TABLE IF NOT EXISTS audit_meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def _compute_entry_hash(
    prev_hash: str,
    timestamp_utc: str,
    event_type: str,
    action: str,
    why: str,
    initiator: str,
    data_accessed_json: str,
    approval_tier: int,
    approval_result: str,
    status: str,
    error_summary: str,
    duration_ms: float,
) -> str:
    payload = "|".join(
        [
            prev_hash,
            timestamp_utc,
            event_type,
            action,
            why,
            initiator,
            data_accessed_json,
            str(int(approval_tier)),
            approval_result,
            status,
            error_summary,
            f"{float(duration_ms):.3f}",
        ]
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _sanitize_text(text: str, *, max_len: int = 300) -> str:
    cleaned = str(text or "").strip().replace("\r", " ").replace("\n", " ")
    if len(cleaned) > max_len:
        return cleaned[: max_len - 3] + "..."
    return cleaned


@dataclass(frozen=True)
class AuditRecord:
    id: int
    timestamp_utc: str
    event_type: str
    action: str
    why: str
    initiator: str
    data_accessed: list[str]
    approval_tier: int
    approval_result: str
    status: str
    error_summary: str
    duration_ms: float
    prev_hash: str
    entry_hash: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "timestamp_utc": self.timestamp_utc,
            "event_type": self.event_type,
            "action": self.action,
            "why": self.why,
            "initiator": self.initiator,
            "data_accessed": self.data_accessed,
            "approval_tier": self.approval_tier,
            "approval_result": self.approval_result,
            "status": self.status,
            "error_summary": self.error_summary,
            "duration_ms": self.duration_ms,
            "prev_hash": self.prev_hash,
            "entry_hash": self.entry_hash,
        }


class StructuredAuditLog:
    """Append-only SQLite metadata audit log with SHA-256 chain & gzip archives."""

    def __init__(self, db_path: str | Path, *, archive_dir: str | Path | None = None) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.archive_dir = Path(archive_dir) if archive_dir else self.db_path.parent / "audit_archives"
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(_SCHEMA)
        self._conn.commit()
        try:
            self.db_path.chmod(0o600)
        except OSError:
            pass

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def _get_anchor_hash(self) -> str:
        row = self._conn.execute(
            "SELECT value FROM audit_meta WHERE key = 'archive_anchor_hash'"
        ).fetchone()
        return str(row["value"]) if row else _GENESIS_HASH

    def _last_hash_locked(self) -> str:
        row = self._conn.execute(
            "SELECT entry_hash FROM audit_events ORDER BY id DESC LIMIT 1"
        ).fetchone()
        if row is not None:
            return str(row["entry_hash"])
        return self._get_anchor_hash()

    def record(
        self,
        *,
        event_type: str,
        action: str,
        initiator: str,
        status: str,
        why: str = "",
        data_accessed: list[str] | tuple[str, ...] | None = None,
        approval_tier: int = 1,
        approval_result: str = "n/a",
        error_summary: str = "",
        duration_ms: float = 0.0,
        timestamp_utc: str | None = None,
    ) -> AuditRecord:
        """Append one scrubbed, metadata-only event to the hash-chained log."""
        ts = timestamp_utc or datetime.now(timezone.utc).isoformat()
        safe_data = scrub_details([_sanitize_text(d, max_len=120) for d in (data_accessed or [])])
        data_json = json.dumps(safe_data, separators=(",", ":"), ensure_ascii=False)
        safe_event = _sanitize_text(event_type, max_len=64)
        safe_action = _sanitize_text(action, max_len=120)
        safe_why = _sanitize_text(why, max_len=240)
        safe_init = _sanitize_text(initiator, max_len=80)
        safe_approval = _sanitize_text(approval_result, max_len=40)
        safe_status = _sanitize_text(status, max_len=32)
        safe_error = _sanitize_text(error_summary, max_len=300)
        dur = float(duration_ms)

        with self._lock:
            prev_hash = self._last_hash_locked()
            entry_hash = _compute_entry_hash(
                prev_hash,
                ts,
                safe_event,
                safe_action,
                safe_why,
                safe_init,
                data_json,
                int(approval_tier),
                safe_approval,
                safe_status,
                safe_error,
                dur,
            )
            cur = self._conn.execute(
                """
                INSERT INTO audit_events (
                    timestamp_utc, event_type, action, why, initiator,
                    data_accessed, approval_tier, approval_result, status,
                    error_summary, duration_ms, prev_hash, entry_hash
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ts,
                    safe_event,
                    safe_action,
                    safe_why,
                    safe_init,
                    data_json,
                    int(approval_tier),
                    safe_approval,
                    safe_status,
                    safe_error,
                    dur,
                    prev_hash,
                    entry_hash,
                ),
            )
            self._conn.commit()
            return AuditRecord(
                id=int(cur.lastrowid),
                timestamp_utc=ts,
                event_type=safe_event,
                action=safe_action,
                why=safe_why,
                initiator=safe_init,
                data_accessed=list(safe_data),
                approval_tier=int(approval_tier),
                approval_result=safe_approval,
                status=safe_status,
                error_summary=safe_error,
                duration_ms=dur,
                prev_hash=prev_hash,
                entry_hash=entry_hash,
            )

    def _row_to_record(self, row: sqlite3.Row) -> AuditRecord:
        return AuditRecord(
            id=int(row["id"]),
            timestamp_utc=str(row["timestamp_utc"]),
            event_type=str(row["event_type"]),
            action=str(row["action"]),
            why=str(row["why"]),
            initiator=str(row["initiator"]),
            data_accessed=json.loads(row["data_accessed"] or "[]"),
            approval_tier=int(row["approval_tier"]),
            approval_result=str(row["approval_result"]),
            status=str(row["status"]),
            error_summary=str(row["error_summary"]),
            duration_ms=float(row["duration_ms"]),
            prev_hash=str(row["prev_hash"]),
            entry_hash=str(row["entry_hash"]),
        )

    def list_events(
        self,
        *,
        limit: int = 50,
        status: str | None = None,
        since_utc: str | None = None,
        until_utc: str | None = None,
    ) -> list[AuditRecord]:
        clauses: list[str] = []
        params: list[Any] = []
        if status:
            clauses.append("status = ?")
            params.append(status)
        if since_utc:
            clauses.append("timestamp_utc >= ?")
            params.append(since_utc)
        if until_utc:
            clauses.append("timestamp_utc <= ?")
            params.append(until_utc)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(max(1, int(limit)))
        with self._lock:
            rows = self._conn.execute(
                f"SELECT * FROM audit_events {where} ORDER BY id DESC LIMIT ?",
                params,
            ).fetchall()
        return [self._row_to_record(r) for r in rows]

    def verify_chain(self) -> tuple[bool, str]:
        """Recompute SHA-256 chain from archive anchor (or genesis) to head."""
        with self._lock:
            expected_prev = self._get_anchor_hash()
            rows = self._conn.execute("SELECT * FROM audit_events ORDER BY id ASC").fetchall()
        for row in rows:
            if row["prev_hash"] != expected_prev:
                return False, f"Broken prev_hash link at event id={row['id']}"
            recomputed = _compute_entry_hash(
                row["prev_hash"],
                row["timestamp_utc"],
                row["event_type"],
                row["action"],
                row["why"],
                row["initiator"],
                row["data_accessed"],
                int(row["approval_tier"]),
                row["approval_result"],
                row["status"],
                row["error_summary"],
                float(row["duration_ms"]),
            )
            if recomputed != row["entry_hash"]:
                return False, f"Hash mismatch (tampered record) at event id={row['id']}"
            expected_prev = row["entry_hash"]
        return True, f"Verified {len(rows)} live record(s)."

    def generate_report(
        self,
        *,
        period: str = "weekly",
        end_dt: datetime | None = None,
    ) -> dict[str, Any]:
        """Generate structured JSON + Markdown weekly or monthly summary."""
        if period not in {"weekly", "monthly"}:
            raise ValueError("period must be 'weekly' or 'monthly'.")
        end = (end_dt or datetime.now(timezone.utc)).astimezone(timezone.utc)
        days = 7 if period == "weekly" else 30
        start = end - timedelta(days=days)
        records = self.list_events(
            limit=100_000,
            since_utc=start.isoformat(),
            until_utc=end.isoformat(),
        )
        chain_ok, chain_msg = self.verify_chain()
        by_action = Counter(r.action for r in records)
        by_initiator = Counter(r.initiator for r in records)
        by_status = Counter(r.status for r in records)
        by_approval = Counter(r.approval_result for r in records)
        data_sources = Counter(d for r in records for d in r.data_accessed)
        failures = [
            {
                "id": r.id,
                "timestamp_utc": r.timestamp_utc,
                "action": r.action,
                "error_summary": r.error_summary,
            }
            for r in records
            if r.status in {"error", "failed"}
        ]
        summary = {
            "period": period,
            "window_start_utc": start.isoformat(),
            "window_end_utc": end.isoformat(),
            "total_events": len(records),
            "by_action": dict(by_action.most_common(20)),
            "by_initiator": dict(by_initiator.most_common(10)),
            "by_status": dict(by_status),
            "by_approval": dict(by_approval),
            "data_sources_accessed": dict(data_sources.most_common(20)),
            "failure_count": len(failures),
            "failures": failures[:20],
            "chain_verified": chain_ok,
            "chain_message": chain_msg,
        }
        lines = [
            f"# {period.title()} Audit Report",
            f"Window: `{start.isoformat()}` → `{end.isoformat()}`",
            f"Total events: **{len(records)}** | Failures: **{len(failures)}** | Chain: **{'OK' if chain_ok else 'TAMPERED'}**",
            "",
            "## By Status",
            *([f"- {k}: {v}" for k, v in sorted(by_status.items())] or ["- (none)"]),
            "",
            "## Top Actions",
            *([f"- {k}: {v}" for k, v in by_action.most_common(10)] or ["- (none)"]),
            "",
            "## Data Sources Accessed",
            *([f"- {k}: {v}" for k, v in data_sources.most_common(10)] or ["- (none)"]),
        ]
        if failures:
            lines.extend(["", "## Failures"])
            for f in failures[:10]:
                lines.append(f"- `{f['timestamp_utc']}` **{f['action']}**: {f['error_summary']}")
        summary["markdown"] = "\n".join(lines)
        return summary

    def archive_older_than(
        self,
        *,
        days: int = 30,
        now_dt: datetime | None = None,
    ) -> dict[str, Any]:
        """Compress old audit rows into gzipped JSONL archives and shrink live DB."""
        cutoff = ((now_dt or datetime.now(timezone.utc)).astimezone(timezone.utc) - timedelta(days=days)).isoformat()
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM audit_events WHERE timestamp_utc < ? ORDER BY id ASC",
                (cutoff,),
            ).fetchall()
            if not rows:
                return {"archived_count": 0, "files": []}

            self.archive_dir.mkdir(parents=True, exist_ok=True)
            buckets: dict[str, list[dict[str, Any]]] = {}
            last_archived_id = int(rows[-1]["id"])
            new_anchor = str(rows[-1]["entry_hash"])
            for row in rows:
                month_key = str(row["timestamp_utc"])[:7] or "unknown"
                buckets.setdefault(month_key, []).append(self._row_to_record(row).to_dict())

            written_files: list[str] = []
            for month_key, items in sorted(buckets.items()):
                gz_path = self.archive_dir / f"audit-{month_key}.jsonl.gz"
                with gzip.open(gz_path, "at", encoding="utf-8") as gz:
                    for item in items:
                        gz.write(json.dumps(item, separators=(",", ":"), ensure_ascii=False) + "\n")
                try:
                    gz_path.chmod(0o600)
                except OSError:
                    pass
                written_files.append(str(gz_path))

            # Advance anchor hash only if we archived a contiguous prefix from the oldest live row.
            self._conn.execute("DELETE FROM audit_events WHERE id <= ?", (last_archived_id,))
            self._conn.execute(
                "INSERT OR REPLACE INTO audit_meta (key, value) VALUES ('archive_anchor_hash', ?)",
                (new_anchor,),
            )
            self._conn.commit()
            self._conn.execute("VACUUM")
            return {
                "archived_count": len(rows),
                "files": written_files,
                "new_anchor_hash": new_anchor,
            }

    def search_archives(self, query: str, *, limit: int = 50) -> list[dict[str, Any]]:
        """Search compressed gzipped JSONL audit archives by substring."""
        needle = (query or "").strip().lower()
        if not needle or not self.archive_dir.exists():
            return []
        hits: list[dict[str, Any]] = []
        for gz_path in sorted(self.archive_dir.glob("audit-*.jsonl.gz"), reverse=True):
            with gzip.open(gz_path, "rt", encoding="utf-8") as gz:
                for line in gz:
                    if needle in line.lower():
                        try:
                            hits.append(json.loads(line))
                        except json.JSONDecodeError:
                            continue
                        if len(hits) >= limit:
                            return hits
        return hits


__all__ = ["AuditRecord", "StructuredAuditLog"]
