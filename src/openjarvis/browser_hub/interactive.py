"""Bucket-3 generic interactive browser for unfamiliar/one-off sites.

Extracts a compact numbered list of ONLY visible interactive elements
(links, buttons, inputs, and ``<select>`` dropdowns with their options) so
``qwen3.5:4b`` stays well inside ``num_ctx=4096``. Records non-secret steps
in memory so a successful run can be promoted to a reusable Bucket-2 playbook.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from openjarvis.browser_hub.playbook import (
    Playbook,
    PlaybookStep,
    save_playbook_with_approval,
)
from openjarvis.browser_hub.public_fetch import frame_untrusted_web
from openjarvis.security.approval_gate import ApprovalGate

COMPACT_ELEMENTS_JS = """() => {
  const out = [];
  const els = document.querySelectorAll('a[href], button, input, select, textarea, [role="button"], [role="link"]');
  for (const el of els) {
    const r = el.getBoundingClientRect();
    if (r.width === 0 || r.height === 0) continue;
    const tag = el.tagName.toLowerCase();
    const type = (el.getAttribute('type') || '').toLowerCase();
    if (type === 'hidden') continue;
    const text = (
      tag === 'select'
        ? (el.getAttribute('aria-label') || el.getAttribute('name') || el.id || 'dropdown')
        : (el.innerText || el.getAttribute('aria-label') || el.getAttribute('placeholder') || el.getAttribute('name') || '')
    ).trim().replace(/\\s+/g, ' ').slice(0, 60);
    const idAttr = el.id ? '#' + el.id : '';
    const nameAttr = el.getAttribute('name') ? `[name="${el.getAttribute('name')}"]` : '';
    const selector = idAttr || (nameAttr ? tag + nameAttr : tag);
    const entry = { id: out.length + 1, tag, type, text, selector };
    if (tag === 'select') {
      entry.options = [...el.options].slice(0, 15).map(o => (o.selected ? o.text.trim() + '*' : o.text.trim()));
    }
    out.push(entry);
    if (out.length >= 40) break;
  }
  return out;
}"""


def format_compact_elements(url: str, elements: list[dict[str, Any]]) -> str:
    """Render visible interactive elements into a tiny numbered prompt block."""
    lines: list[str] = []
    for el in elements:
        idx = el.get("id")
        tag = el.get("tag", "")
        typ = el.get("type", "")
        label = el.get("text", "")
        role = f"{tag}[{typ}]" if typ else tag
        if tag == "select":
            opts = ", ".join(el.get("options", []))
            lines.append(f'[{idx}] select "{label}" options: [{opts}]')
        else:
            lines.append(f'[{idx}] {role} "{label}"')
    return frame_untrusted_web(url, "\n".join(lines) or "(no visible interactive elements)")


@dataclass(frozen=True)
class RecordedAction:
    action: str
    args: dict[str, Any]


class InteractiveBrowserSession:
    """Tracks non-secret steps for a one-off browsing session & promotes to playbook."""

    def __init__(self, *, profile: str, start_url: str, allowed_domains: list[str]) -> None:
        self.profile = profile
        self.start_url = start_url
        self.allowed_domains = tuple(allowed_domains)
        self._history: list[RecordedAction] = []

    def record_goto(self, url: str) -> None:
        self._history.append(RecordedAction("goto", {"url": url}))

    def record_click(self, selector_or_text: str, *, is_selector: bool = True) -> None:
        key = "selector" if is_selector else "text"
        self._history.append(RecordedAction("click", {key: selector_or_text}))

    def record_select(self, selector: str, label: str, *, as_param: str | None = None) -> None:
        if as_param:
            self._history.append(RecordedAction("select_if_param", {"param": as_param, "selector": selector}))
        else:
            self._history.append(RecordedAction("select", {"selector": selector, "label": label}))

    def record_extract_table(self, selector: str, *, as_key: str = "table") -> None:
        self._history.append(RecordedAction("extract_table", {"selector": selector, "as": as_key}))

    def history(self) -> list[RecordedAction]:
        return list(self._history)

    def promote_to_playbook(
        self,
        *,
        playbook_id: str,
        label: str,
        playbooks_dir: Path,
        gate: ApprovalGate,
        credential_ref: str = "",
    ) -> Path:
        """Promote recorded non-secret steps to a reusable Bucket-2 YAML playbook."""
        steps = tuple(PlaybookStep(r.action, dict(r.args)) for r in self._history)
        pb = Playbook(
            id=playbook_id,
            label=label,
            profile=self.profile,
            allowed_domains=self.allowed_domains,
            start_url=self.start_url,
            credential_ref=credential_ref,
            steps=steps,
        )
        return save_playbook_with_approval(pb, playbooks_dir, gate=gate, initiator="interactive_promote")


__all__ = [
    "COMPACT_ELEMENTS_JS",
    "InteractiveBrowserSession",
    "RecordedAction",
    "format_compact_elements",
]
