"""Speech subsystem — speech-to-text and text-to-speech backends."""

from __future__ import annotations

import importlib
import logging

logger = logging.getLogger(__name__)

# Local-only STT backends — cloud backends (openai_whisper, deepgram) removed.
for _mod in ("faster_whisper",):
    try:
        importlib.import_module(f".{_mod}", __name__)
    except ImportError as _exc:
        logger.debug("Optional STT backend %s not loaded: %s", _mod, _exc)

# Local-only TTS backends — cloud backends (cartesia, elevenlabs, openai_tts) removed.
for _mod in ("piper_tts", "kokoro_tts"):
    try:
        importlib.import_module(f".{_mod}", __name__)
    except ImportError as _exc:
        logger.debug("Optional TTS backend %s not loaded: %s", _mod, _exc)
