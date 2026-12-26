"""RAM-only, CPU-first voice pipeline with mute, lecture pause, echo guard, and barge-in.

Design rules:
- Mic audio stays strictly in RAM (never written to disk).
- STT & TTS run on CPU (``0 MiB`` VRAM) so RTX 4050 keeps all headroom for ``qwen3.5:4b``.
- Continuous listening auto-pauses during lectures/calls or when explicitly muted.
- Echo guard suppresses self-triggering while ``state == SPEAKING`` unless barge-in fires.
- Risky (Tier-3) actions triggered by voice NEVER execute on voice "yes" alone —
  the pipeline returns a confirmation request for desktop/phone/TOTP approval.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from enum import Enum
from typing import Any, Callable

from openjarvis.voice.commands import VoiceIntent, match_voice_command


class VoiceState(str, Enum):
    MUTED = "muted"
    PAUSED_CONTEXT = "paused_context"
    IDLE = "idle"
    LISTENING = "listening"
    THINKING = "thinking"
    SPEAKING = "speaking"


@dataclass(frozen=True)
class VoiceTurnResult:
    handled: bool
    transcript: str
    response_text: str
    route: str  # "ignored_muted" | "ignored_context" | "ignored_echo" | "deterministic" | "needs_confirm" | "llm"
    intent: VoiceIntent | None = None
    spoken: bool = False


class VoiceAssistantPipeline:
    """State-safe orchestrator for continuous local voice interaction."""

    def __init__(
        self,
        *,
        stt_transcribe: Callable[[bytes], str] | None = None,
        tts_speak: Callable[[str, threading.Event], None] | None = None,
        deterministic_handler: Callable[[VoiceIntent], str] | None = None,
        llm_handler: Callable[[str], str] | None = None,
        hotwords: str = "OpenJarvis VOLP TPO DBMS attendance briefing",
    ) -> None:
        self._stt = stt_transcribe
        self._tts = tts_speak
        self._det = deterministic_handler
        self._llm = llm_handler
        self._hotwords = hotwords
        self._lock = threading.RLock()
        self._state = VoiceState.IDLE
        self._muted = False
        self._context_paused = False
        self._cancel_event = threading.Event()

    @property
    def state(self) -> VoiceState:
        with self._lock:
            return self._state

    @property
    def hotwords(self) -> str:
        return self._hotwords

    def set_muted(self, muted: bool) -> VoiceState:
        with self._lock:
            self._muted = bool(muted)
            if self._muted:
                self._cancel_event.set()
                self._state = VoiceState.MUTED
            else:
                self._state = VoiceState.PAUSED_CONTEXT if self._context_paused else VoiceState.IDLE
            return self._state

    def update_context_pause(self, *, in_lecture: bool = False, in_call: bool = False) -> VoiceState:
        """Auto-pause continuous listening during lectures or active calls."""
        with self._lock:
            self._context_paused = bool(in_lecture or in_call)
            if self._muted:
                self._state = VoiceState.MUTED
            elif self._context_paused:
                self._cancel_event.set()
                self._state = VoiceState.PAUSED_CONTEXT
            elif self._state == VoiceState.PAUSED_CONTEXT:
                self._state = VoiceState.IDLE
            return self._state

    def barge_in(self) -> None:
        """Interrupt active TTS playback immediately."""
        self._cancel_event.set()
        with self._lock:
            if self._state == VoiceState.SPEAKING:
                self._state = VoiceState.IDLE

    def handle_audio_bytes(
        self,
        audio_wav_bytes: bytes,
        *,
        is_ptt: bool = False,
        allow_speak: bool = True,
    ) -> VoiceTurnResult:
        """Process one RAM-only audio utterance (no temp files written)."""
        with self._lock:
            if self._muted:
                return VoiceTurnResult(False, "", "", "ignored_muted")
            if self._context_paused and not is_ptt:
                return VoiceTurnResult(False, "", "", "ignored_context")
            if self._state == VoiceState.SPEAKING:
                if not is_ptt:
                    # Echo guard: never trigger off our own speaker output.
                    return VoiceTurnResult(False, "", "", "ignored_echo")
                self._cancel_event.set()
            self._state = VoiceState.LISTENING

        if self._stt is None:
            with self._lock:
                self._state = VoiceState.IDLE
            raise RuntimeError("No STT backend configured.")

        transcript = (self._stt(audio_wav_bytes) or "").strip()
        if not transcript:
            with self._lock:
                self._state = VoiceState.IDLE
            return VoiceTurnResult(False, "", "", "ignored_empty")
        return self.handle_transcript(transcript, allow_speak=allow_speak)

    def handle_transcript(self, transcript: str, *, allow_speak: bool = True) -> VoiceTurnResult:
        """Route a transcribed command: deterministic first, LLM fallback, risky blocked."""
        text = " ".join((transcript or "").strip().split())
        if not text:
            return VoiceTurnResult(False, "", "", "ignored_empty")

        intent = match_voice_command(text)
        # Allow "unmute" to recover from muted state; block everything else when muted.
        if self._muted and (intent is None or intent.intent != "unmute_mic"):
            return VoiceTurnResult(False, text, "", "ignored_muted")

        with self._lock:
            self._state = VoiceState.THINKING

        reply = ""
        route = "llm"
        if intent is not None:
            if intent.intent == "mute_mic":
                self.set_muted(True)
                return VoiceTurnResult(True, text, "Mic muted.", "deterministic", intent=intent, spoken=False)
            if intent.intent == "unmute_mic":
                self.set_muted(False)
                reply = "Listening resumed."
                route = "deterministic"
            elif intent.requires_non_voice_confirm:
                # Safety rule: voice alone NEVER confirms Tier-3 risky actions.
                reply = (
                    f"Action '{intent.intent}' is risky and cannot be confirmed by voice alone. "
                    "Approve it on your laptop prompt or phone notification."
                )
                route = "needs_confirm"
            elif self._det is not None:
                reply = self._det(intent)
                route = "deterministic"
            else:
                reply = f"Matched command: {intent.intent}"
                route = "deterministic"
        else:
            if self._llm is not None:
                reply = self._llm(text)
            else:
                reply = "No local LLM handler configured."
            route = "llm"

        spoken = False
        if allow_speak and reply and self._tts is not None and not self._muted and not self._context_paused:
            self._cancel_event.clear()
            with self._lock:
                self._state = VoiceState.SPEAKING
            try:
                self._tts(reply, self._cancel_event)
                spoken = not self._cancel_event.is_set()
            finally:
                with self._lock:
                    if self._state == VoiceState.SPEAKING:
                        self._state = VoiceState.IDLE
        else:
            with self._lock:
                if self._state == VoiceState.THINKING:
                    self._state = VoiceState.MUTED if self._muted else (
                        VoiceState.PAUSED_CONTEXT if self._context_paused else VoiceState.IDLE
                    )

        return VoiceTurnResult(True, text, reply, route, intent=intent, spoken=spoken)

    def status(self) -> dict[str, Any]:
        with self._lock:
            return {
                "state": self._state.value,
                "muted": self._muted,
                "context_paused": self._context_paused,
                "stt_configured": self._stt is not None,
                "tts_configured": self._tts is not None,
                "hotwords": self._hotwords,
            }


__all__ = ["VoiceAssistantPipeline", "VoiceState", "VoiceTurnResult"]
