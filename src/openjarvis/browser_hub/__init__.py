"""3-Bucket Browser Hub: public fetch, per-profile playbooks, and compact interactive browsing."""

from openjarvis.browser_hub.interactive import (
    COMPACT_ELEMENTS_JS,
    InteractiveBrowserSession,
    RecordedAction,
    format_compact_elements,
)
from openjarvis.browser_hub.playbook import (
    Playbook,
    PlaybookRunResult,
    PlaybookRunner,
    PlaybookStep,
    detect_manual_gate,
    load_playbook,
    save_playbook_with_approval,
)
from openjarvis.browser_hub.profiles import (
    ProfileConfig,
    ProfileManager,
    is_url_allowed,
    normalize_hostname,
    validate_profile_name,
)
from openjarvis.browser_hub.public_fetch import (
    fetch_public_page,
    frame_untrusted_web,
    html_to_clean_text,
)

__all__ = [
    "COMPACT_ELEMENTS_JS",
    "InteractiveBrowserSession",
    "Playbook",
    "PlaybookRunResult",
    "PlaybookRunner",
    "PlaybookStep",
    "ProfileConfig",
    "ProfileManager",
    "RecordedAction",
    "detect_manual_gate",
    "fetch_public_page",
    "format_compact_elements",
    "frame_untrusted_web",
    "html_to_clean_text",
    "is_url_allowed",
    "load_playbook",
    "normalize_hostname",
    "save_playbook_with_approval",
    "validate_profile_name",
]
