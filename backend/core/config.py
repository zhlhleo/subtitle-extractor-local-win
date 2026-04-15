from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv


load_dotenv()


def _env_path(name: str, default: str) -> Path:
    return Path(os.getenv(name, default)).resolve()


def _env_float(name: str, default: float) -> float:
    return float(os.getenv(name, str(default)))


def _env_int(name: str, default: int) -> int:
    return int(os.getenv(name, str(default)))


@dataclass(slots=True)
class Settings:
    volc_access_key: str = field(default_factory=lambda: os.getenv("VOLC_ACCESS_TOKEN", os.getenv("VOLC_ACCESS_KEY", "")))
    volc_secret_key: str = field(default_factory=lambda: os.getenv("VOLC_SECRET_KEY", ""))
    volc_app_id: str = field(default_factory=lambda: os.getenv("VOLC_APP_ID", ""))
    volc_asr_host: str = field(default_factory=lambda: os.getenv("VOLC_ASR_HOST", "open.volcengineapi.com"))
    volc_asr_region: str = field(default_factory=lambda: os.getenv("VOLC_ASR_REGION", "cn-north-1"))
    volc_asr_submit_action: str = field(default_factory=lambda: os.getenv("VOLC_ASR_SUBMIT_ACTION", "SubmitTask"))
    volc_asr_query_action: str = field(default_factory=lambda: os.getenv("VOLC_ASR_QUERY_ACTION", "QueryTask"))
    volc_asr_version: str = field(default_factory=lambda: os.getenv("VOLC_ASR_VERSION", "2020-08-01"))
    volc_asr_service: str = field(default_factory=lambda: os.getenv("VOLC_ASR_SERVICE", "speech_saas_prod"))
    volc_asr_submit_uri: str = field(default_factory=lambda: os.getenv("VOLC_ASR_SUBMIT_URI", "/"))
    volc_asr_query_uri: str = field(default_factory=lambda: os.getenv("VOLC_ASR_QUERY_URI", "/"))
    tos_access_key: str = field(default_factory=lambda: os.getenv("TOS_ACCESS_KEY", os.getenv("VOLC_ACCESS_KEY", "")))
    tos_secret_key: str = field(default_factory=lambda: os.getenv("TOS_SECRET_KEY", os.getenv("VOLC_SECRET_KEY", "")))
    tos_endpoint: str = field(default_factory=lambda: os.getenv("TOS_ENDPOINT", ""))
    tos_region: str = field(default_factory=lambda: os.getenv("TOS_REGION", ""))
    tos_bucket: str = field(default_factory=lambda: os.getenv("TOS_BUCKET", ""))
    tos_public_base_url: str = field(default_factory=lambda: os.getenv("TOS_PUBLIC_BASE_URL", ""))
    cookie_browser: str = field(default_factory=lambda: os.getenv("COOKIE_BROWSER", os.getenv("YTDLP_COOKIES_FROM_BROWSER", "chrome")))
    temp_dir: Path = field(default_factory=lambda: _env_path("TEMP_DIR", "temp_files"))
    history_db_path: Path = field(default_factory=lambda: _env_path("HISTORY_DB_PATH", "history/history.db"))
    backend_host: str = field(default_factory=lambda: os.getenv("BACKEND_HOST", "127.0.0.1"))
    backend_port: int = field(default_factory=lambda: _env_int("BACKEND_PORT", 8000))
    frontend_backend_url: str = field(default_factory=lambda: os.getenv("FRONTEND_BACKEND_URL", "http://127.0.0.1:8000"))
    job_poll_interval_seconds: float = field(default_factory=lambda: _env_float("JOB_POLL_INTERVAL_SECONDS", 3.0))
    job_timeout_seconds: int = field(default_factory=lambda: _env_int("JOB_TIMEOUT_SECONDS", 900))
    batch_url_job_concurrency: int = field(default_factory=lambda: _env_int("BATCH_URL_JOB_CONCURRENCY", 5))
    local_asr_model_size: str = field(default_factory=lambda: os.getenv("LOCAL_ASR_MODEL_SIZE", "small"))
    local_asr_model_dir: Path = field(default_factory=lambda: _env_path("LOCAL_ASR_MODEL_DIR", "models/faster-whisper-small"))
    local_asr_device: str = field(default_factory=lambda: os.getenv("LOCAL_ASR_DEVICE", "auto"))
    local_asr_compute_type: str = field(default_factory=lambda: os.getenv("LOCAL_ASR_COMPUTE_TYPE", "default"))
    local_asr_beam_size: int = field(default_factory=lambda: _env_int("LOCAL_ASR_BEAM_SIZE", 5))
    local_asr_language: str = field(default_factory=lambda: os.getenv("LOCAL_ASR_LANGUAGE", "zh"))

    def ensure_directories(self) -> None:
        self.temp_dir.mkdir(parents=True, exist_ok=True)
        self.history_db_path.parent.mkdir(parents=True, exist_ok=True)
        self.local_asr_model_dir.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_directories()
    return settings
