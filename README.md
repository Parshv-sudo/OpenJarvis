# BayMax — Local-First, Voice-First Personal AI Operating System

> **Origin & Attribution:** **BayMax** began as a clone/fork of [OpenJarvis](https://github.com/open-jarvis/OpenJarvis) and has been **heavily modified, stripped down, and re-architected** into a strictly local-first, voice-first personal assistant for **Windows 11**. All cloud LLM paths, telemetry/analytics (PostHog/Supabase), upstream auto-updaters, mining/evals, and Tauri/Rust desktop wrappers were removed or disabled.

---

## What BayMax Does

BayMax runs entirely on your own machine with **zero cloud API keys required** and is tuned for a laptop with **6 GB VRAM / 16 GB RAM** (e.g., RTX 4050 + Ryzen 7 7435HS):

### 1. Local AI & Voice-First Interaction
- **LLM Inference:** Local **Ollama** (`qwen3.5:4b`, pinned at `JARVIS_NUM_CTX=4096`) on GPU (`~4.6 GB` VRAM used, `~1.2 GB` free margin). Cloud fallbacks are disabled.
- **Speech-to-Text (STT):** Local **CPU `faster-whisper`** (`device="cpu"`, `compute_type="int8"`, **`0 MiB` VRAM**). Audio is transcribed strictly in RAM (`BytesIO`) and never written to disk.
- **Text-to-Speech (TTS):** Local **CPU Piper neural TTS** (`en_GB-vctk-medium`, speaker **`p304`**, `22050 Hz`, **`0 MiB` VRAM**), with offline OS `SpeechSynthesis` fallback.
- **Hands-Free Voice Loop:** Local Web Audio API silence detection (`AnalyserNode`) automatically stops and transcribes after a `~1.1s` pause and resumes listening after speaking (with echo guard, mute kill-switch, and interrupt control).
- **Instant Deterministic Routing:** Common commands (`what time is it`, `what day is it`, `what's due`, `list tasks`, `check attendance`, `daily briefing`) run in `<1 ms` without calling the LLM. Risky intents (`send_email`, `delete_event`, `reschedule_meeting`, `run_shell`) are blocked from voice-only execution.

### 2. Encrypted Local Vault & 3-Tier Approvals
- **Zero Repo Secrets:** Credentials are stored strictly outside the repo at `%USERPROFILE%\.openjarvis\vault\` (AES-256-GCM wrapped with **Windows DPAPI**).
- **Windows Hello Default:** Unlocks via a compiled .NET 8 helper (`native/windows_hello/WindowsHelloHelper.exe` calling `IUserConsentVerifierInterop`), with optional pluggable **TOTP** and **scrypt** recovery passphrase.
- **Fail-Closed 3-Tier Approval Gate:** Sending emails, deleting/rescheduling events, running shell commands, saving/deleting long-term memory, and injecting site credentials always require explicit confirmation.

### 3. Browser Hub & Real Chrome Profiles
- **Real Chrome Profile Launcher:** Discovers display names from Chrome's `Local State` (never cookies/passwords) and launches any profile directly (`--profile-directory=...`), even while Chrome is already open.
- **Isolated Persistent Profiles & Playbooks:** Per-account Playwright Chrome profiles (`college`, `personal`, `tpo`) using `channel="chrome"`, domain-pinned zero-exposure vault login, and `select_option` dropdown support.
- **Non-Blocking Spoken TOTP Handoff:** When a real visible OTP/2FA field appears, BayMax speaks `"Please enter your TOTP code."` aloud while simultaneously opening an auto-focused input modal so you can type immediately even while it is speaking. Codes stay in RAM for one fill and are never logged or saved.
- **Safe Public Fetch:** SSRF-checked webpage reader returning clean framed text without launching a browser.

### 4. Modern Multi-Screen Desktop UI (1440×900 & Responsive)
A Voxis-inspired dark `#080B14` interface using bundled offline **Geist Variable** typography (zero Google Fonts CDN calls):
- **Overview** (prominent glowing voice orb + horizontal cyan-to-violet waveform, quick actions, agenda, insights, contextual right panel)
- **Assistant**, **Agenda** (Day/Week/Month + Conflict Resolution), **Tasks** (List & Kanban Board, live `tasks.db`), **Projects**, **Inbox** (approval-gated draft replies), **Intelligence** (Observations / Recommendations / Actions), **Memory** (approval-gated), **Activity Log** (SHA-256 hash-chained `audit_events.db`), **Integrations** (including live Browser Hub & Playbooks), and **Settings**.
- Includes a header toggle between **`Demo Data: ON`** (preview data for unlinked connectors) and **`Live Only`**.

### 5. Lightweight Windows 11 Auto-Start (No Rust/Tauri Required)
Built under `windows_app/` with the .NET 8 SDK:
- **`AuraTray.exe`** (`WinExe` system-tray launcher) starts automatically at Windows logon via Task Scheduler (`AURA Local Assistant`), waits for **Ollama** to come online, launches the local **backend + scheduler + compiled UI** (`127.0.0.1:8000`) silently in the background, and opens **BayMax** in a standalone chromeless app window.

---

## Key Modifications from Upstream OpenJarvis
- **Removed:** `desktop/`, `frontend/src-tauri/`, `deploy/posthog/`, `analytics/`, `mining/`, `evals/`, `bench/`, cloud LLM engines (`litellm`, `cloud`, `nim`, `apple_fm`, `gemma_cpp`), cloud speech/TTS backends, unused channels/CLI commands, and upstream CI workflows/updaters.
- **Added:** `security/local_vault/`, `security/approval_gate.py`, `native/windows_hello/`, `audit_log/`, `tasks/`, `memory/selective_memory.py`, `planner/`, `voice/`, `notify/`, `browser_hub/`, `speech/piper_tts.py`, `server/assistant_routes.py`, `frontend/src/aura/`, and `windows_app/`.
- **Hardened:** Strict local-only CSP headers, `JARVIS_NUM_CTX=4096`, CPU-only `faster-whisper` (`int8`) + CPU-only `piper` (`p304`), and early recovery passphrase validation.

---

## Quick Start (Windows 11)

### One-Time Setup
```powershell
# 1. Install Python dependencies
uv sync --extra voice --extra browser --extra google

# 2. Build the BayMax React frontend into src/openjarvis/server/static/
Set-Location frontend; npm ci --ignore-scripts; npm run build; Set-Location ..

# 3. Build the .NET 8 tray launcher + register Windows logon task + Start Menu shortcut
powershell -ExecutionPolicy Bypass -File "windows_app\install-aura-startup.ps1"
```

### Vault Initialization (run privately in your own terminal)
```powershell
.\.venv\Scripts\jarvis.exe vault test-hello
.\.venv\Scripts\jarvis.exe vault init --with-recovery
.\.venv\Scripts\jarvis.exe vault add-site --site-id college_portal --label "College Portal" --domain learner.vierp.in
```

### Every Time You Update Code
- **UI changes (`frontend/`):** `Set-Location frontend; npm run build; Set-Location ..` then `Ctrl + Shift + R`.
- **Backend changes (`src/openjarvis/`):** Right-click the tray icon → **Restart Backend**.
- **Tray changes (`windows_app/tray/`):** Re-run `windows_app\install-aura-startup.ps1`.
- **Disable auto-start:** `powershell -ExecutionPolicy Bypass -File "windows_app\uninstall-aura-startup.ps1"`.

---

## Privacy & License
- Runtime data, vault files, models, and logs live outside the repo under `%USERPROFILE%\.openjarvis\`.
- Never commit `.env`, `vault.enc`, `vault.key.dpapi`, OAuth JSON files, or plaintext password files.
- See [LICENSE](LICENSE) for license details.
