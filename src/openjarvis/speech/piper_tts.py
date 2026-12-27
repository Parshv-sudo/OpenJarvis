"""Piper local neural TTS backend (CPU ONNX, 0 MiB VRAM).

Defaults to ``en_GB-vctk-medium`` with speaker ``p304`` (Great Britain),
stored outside the repo at ``%USERPROFILE%\\.openjarvis\\models\\piper\\``.
"""

from __future__ import annotations

import io
import json
import logging
import wave
from pathlib import Path
from typing import Any, List, Optional

from openjarvis.core.paths import get_config_dir
from openjarvis.core.registry import TTSRegistry
from openjarvis.speech.tts import TTSBackend, TTSResult

logger = logging.getLogger(__name__)

_DEFAULT_MODEL_NAME = "en_GB-vctk-medium"
_DEFAULT_SPEAKER = "p304"


def _default_model_dir() -> Path:
    return get_config_dir() / "models" / "piper"


@TTSRegistry.register("piper")
class PiperTTSBackend(TTSBackend):
    """Local offline neural TTS powered by Piper (ONNX Runtime on CPU)."""

    backend_id = "piper"

    def __init__(
        self,
        model_path: Optional[Path] = None,
        default_voice: str = _DEFAULT_SPEAKER,
    ) -> None:
        self._model_path = Path(model_path) if model_path else (_default_model_dir() / f"{_DEFAULT_MODEL_NAME}.onnx")
        self._config_path = Path(f"{self._model_path}.json")
        self._default_voice = default_voice
        self._voice: Any = None
        self._speaker_map: dict[str, int] = {}

    def _load_speaker_map(self) -> dict[str, int]:
        if not self._speaker_map and self._config_path.is_file():
            try:
                meta = json.loads(self._config_path.read_text(encoding="utf-8"))
                raw_map = meta.get("speaker_id_map") or {}
                if isinstance(raw_map, dict):
                    self._speaker_map = {str(k): int(v) for k, v in raw_map.items()}
            except Exception as exc:
                logger.debug("Could not read Piper config %s: %s", self._config_path, exc)
        return self._speaker_map

    def _ensure_voice(self) -> Any:
        if self._voice is None:
            from piper import PiperVoice

            if not self._model_path.is_file():
                raise FileNotFoundError(
                    f"Piper model not found at {self._model_path}. "
                    "Download en_GB-vctk-medium.onnx and .onnx.json into ~/.openjarvis/models/piper/."
                )
            self._voice = PiperVoice.load(
                str(self._model_path),
                config_path=str(self._config_path) if self._config_path.is_file() else None,
                use_cuda=False,
            )
            self._load_speaker_map()
        return self._voice

    def _resolve_speaker_id(self, voice_id: str) -> Optional[int]:
        smap = self._load_speaker_map()
        if not smap:
            return None
        chosen = (voice_id or self._default_voice or _DEFAULT_SPEAKER).strip()
        if chosen in smap:
            return smap[chosen]
        if chosen.isdigit():
            val = int(chosen)
            if val in smap.values():
                return val
        return smap.get(_DEFAULT_SPEAKER)

    def synthesize(
        self,
        text: str,
        *,
        voice_id: str = "",
        speed: float = 1.0,
        output_format: str = "wav",
    ) -> TTSResult:
        del output_format
        clean = (text or "").strip()
        if not clean:
            raise ValueError("Text to synthesize cannot be empty.")

        voice = self._ensure_voice()
        speaker_id = self._resolve_speaker_id(voice_id)
        length_scale = max(0.5, min(2.0, 1.0 / max(0.5, float(speed))))

        buf = io.BytesIO()
        try:
            # piper-tts >= 1.3 uses SynthesisConfig
            from piper.config import SynthesisConfig

            syn_cfg = SynthesisConfig(speaker_id=speaker_id, length_scale=length_scale)
            with wave.open(buf, "wb") as wf:
                voice.synthesize_wav(clean, wf, syn_config=syn_cfg)
        except (ImportError, TypeError):
            # Compatibility fallback for older piper-tts signatures
            with wave.open(buf, "wb") as wf:
                voice.synthesize(clean, wf, speaker_id=speaker_id, length_scale=length_scale)

        wav_bytes = buf.getvalue()
        sample_rate = getattr(getattr(voice, "config", None), "sample_rate", 22050)
        duration = 0.0
        try:
            with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
                frames = wf.getnframes()
                rate = wf.getframerate() or sample_rate
                duration = frames / float(rate)
                sample_rate = rate
        except Exception:
            pass

        chosen_label = (voice_id or self._default_voice or _DEFAULT_SPEAKER).strip()
        return TTSResult(
            audio=wav_bytes,
            format="wav",
            duration_seconds=duration,
            voice_id=chosen_label,
            sample_rate=sample_rate,
            metadata={"model": self._model_path.stem, "speaker_id": speaker_id},
        )

    def available_voices(self) -> List[str]:
        smap = self._load_speaker_map()
        if smap:
            return sorted(smap.keys())
        return [_DEFAULT_SPEAKER]

    def health(self) -> bool:
        try:
            import importlib.util

            if importlib.util.find_spec("piper") is None:
                return False
            return self._model_path.is_file() and self._config_path.is_file()
        except Exception:
            return False


__all__ = ["PiperTTSBackend"]
