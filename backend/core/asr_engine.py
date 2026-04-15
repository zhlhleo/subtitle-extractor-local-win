from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from faster_whisper import WhisperModel
from huggingface_hub import snapshot_download

from backend.core.config import Settings

MODEL_REPOS = {
    "small": "Systran/faster-whisper-small",
    "medium": "Systran/faster-whisper-medium",
    "large-v3": "Systran/faster-whisper-large-v3",
}


def _format_ms(seconds: float) -> str:
    milliseconds = max(0, int(round(seconds * 1000)))
    total_seconds, ms = divmod(milliseconds, 1000)
    hours, remainder = divmod(total_seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def format_segments(segments: Iterable[Any]) -> tuple[str, str]:
    text_lines: list[str] = []
    srt_lines: list[str] = []
    index = 1
    for segment in segments:
        text = str(getattr(segment, "text", "") or "").strip()
        if not text:
            continue
        start = float(getattr(segment, "start", 0.0) or 0.0)
        end = float(getattr(segment, "end", start) or start)
        text_lines.append(text)
        srt_lines.extend([str(index), f"{_format_ms(start)} --> {_format_ms(end)}", text, ""])
        index += 1
    return "\n".join(text_lines), "\n".join(srt_lines).strip()


def ensure_local_model(settings: Settings, downloader=snapshot_download) -> Path:
    model_dir = settings.local_asr_model_dir
    config_file = model_dir / "config.json"
    if config_file.exists():
        return model_dir

    repo_id = MODEL_REPOS[settings.local_asr_model_size]
    model_dir.mkdir(parents=True, exist_ok=True)
    downloader(repo_id=repo_id, local_dir=str(model_dir), local_dir_use_symlinks=False)
    return model_dir


@dataclass(slots=True)
class LocalASRClient:
    settings: Settings
    _model: WhisperModel | None = field(default=None, init=False, repr=False)

    def transcribe(self, audio_path: Path) -> tuple[str, str]:
        model = self._get_model()
        segments, _info = model.transcribe(
            str(audio_path),
            beam_size=self.settings.local_asr_beam_size,
            language=self.settings.local_asr_language,
            vad_filter=True,
        )
        return format_segments(segments)

    def _get_model(self) -> WhisperModel:
        if self._model is None:
            model_path = ensure_local_model(self.settings)
            self._model = WhisperModel(
                str(model_path),
                device=self.settings.local_asr_device,
                compute_type=self.settings.local_asr_compute_type,
            )
        return self._model
