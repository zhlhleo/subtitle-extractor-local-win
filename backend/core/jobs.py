from __future__ import annotations

import threading
import uuid
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

from backend.core.asr_engine import LocalASRClient
from backend.core.config import Settings
from backend.core.history_store import HistoryStore
from backend.core.media_handler import MediaHandler


@dataclass(slots=True)
class JobRecord:
    job_id: str
    source_type: str
    source_value: str
    status: str
    message: str
    error: str | None = None
    text: str = ""
    srt: str = ""
    remote_job_id: str | None = None


@dataclass(slots=True)
class BatchRecord:
    batch_id: str
    job_ids: list[str]
    created_at: str


class JobStore:
    def __init__(self) -> None:
        self._jobs: dict[str, JobRecord] = {}
        self._lock = threading.Lock()

    def create_job(self, source_type: str, source_value: str) -> str:
        job_id = str(uuid.uuid4())
        with self._lock:
            self._jobs[job_id] = JobRecord(
                job_id=job_id,
                source_type=source_type,
                source_value=source_value,
                status="queued",
                message="Waiting in queue",
            )
        return job_id

    def update(self, job_id: str, **changes: str | None) -> None:
        with self._lock:
            job = self._jobs[job_id]
            for key, value in changes.items():
                setattr(job, key, value)

    def get(self, job_id: str) -> JobRecord:
        with self._lock:
            return JobRecord(**asdict(self._jobs[job_id]))


class BatchStore:
    def __init__(self) -> None:
        self._batches: dict[str, BatchRecord] = {}
        self._lock = threading.Lock()

    def create_batch(self, job_ids: list[str]) -> str:
        batch_id = str(uuid.uuid4())
        created_at = datetime.now(UTC).isoformat().replace("+00:00", "Z")
        with self._lock:
            self._batches[batch_id] = BatchRecord(batch_id=batch_id, job_ids=list(job_ids), created_at=created_at)
        return batch_id

    def get(self, batch_id: str) -> BatchRecord:
        with self._lock:
            batch = self._batches[batch_id]
            return BatchRecord(batch_id=batch.batch_id, job_ids=list(batch.job_ids), created_at=batch.created_at)


class JobProcessor:
    def __init__(
        self,
        settings: Settings,
        store: JobStore,
        media_handler: MediaHandler | None = None,
        uploader: object | None = None,
        asr_client: LocalASRClient | None = None,
        history_store: HistoryStore | None = None,
        batch_store: BatchStore | None = None,
    ) -> None:
        self.settings = settings
        self.store = store
        self.media_handler = media_handler or MediaHandler(settings)
        self.uploader = uploader
        self.asr_client = asr_client or LocalASRClient(settings)
        self.history_store = history_store or HistoryStore(settings.history_db_path)
        self.batch_store = batch_store or BatchStore()
        self._url_job_semaphore = threading.BoundedSemaphore(max(1, settings.batch_url_job_concurrency))

    def start_url_job(self, url: str) -> str:
        job_id = self.store.create_job(source_type="url", source_value=url)
        threading.Thread(target=self._process_url_job_with_limit, args=(job_id, url), daemon=True).start()
        return job_id

    def start_url_jobs(self, urls: list[str]) -> tuple[str, list[str]]:
        if not urls:
            raise ValueError("At least one URL is required")

        job_ids = [self.store.create_job(source_type="url", source_value=url) for url in urls]
        batch_id = self.batch_store.create_batch(job_ids)
        for job_id, url in zip(job_ids, urls, strict=True):
            threading.Thread(target=self._process_url_job_with_limit, args=(job_id, url), daemon=True).start()
        return batch_id, job_ids

    def start_file_job(self, filename: str, content: bytes) -> str:
        job_id = self.store.create_job(source_type="file", source_value=filename)
        threading.Thread(target=self.process_file_job, args=(job_id, filename, content), daemon=True).start()
        return job_id

    def get_batch_status(self, batch_id: str) -> dict[str, object]:
        batch = self.batch_store.get(batch_id)
        jobs = [self.store.get(job_id) for job_id in batch.job_ids]
        summary = self._build_batch_summary(jobs)
        return {
            "batch_id": batch.batch_id,
            "created_at": batch.created_at,
            "status": self._aggregate_batch_status(summary),
            "summary": summary,
            "jobs": [
                {
                    "job_id": job.job_id,
                    "source_type": job.source_type,
                    "source_label": job.source_value,
                    "status": job.status,
                    "message": job.message,
                    "error": job.error,
                    "text": job.text,
                    "srt": job.srt,
                }
                for job in jobs
            ],
        }

    def _process_url_job_with_limit(self, job_id: str, url: str) -> None:
        with self._url_job_semaphore:
            self.process_url_job(job_id, url)

    def process_url_job(self, job_id: str, url: str) -> None:
        job_dir = self.media_handler.create_job_dir(job_id)
        try:
            self.store.update(job_id, status="downloading", message="Downloading audio")
            source_path = self.media_handler.download_from_url(url, job_dir)
            self._process_media(job_id, job_dir, source_path)
        except Exception as exc:
            self.store.update(job_id, status="failed", message="Job failed", error=str(exc))
        finally:
            self.media_handler.cleanup_job_dir(job_dir)

    def process_file_job(self, job_id: str, filename: str, content: bytes) -> None:
        job_dir = self.media_handler.create_job_dir(job_id)
        try:
            self.store.update(job_id, status="queued", message="Saving uploaded file")
            source_path = self.media_handler.save_upload(filename, content, job_dir)
            self._process_media(job_id, job_dir, source_path)
        except Exception as exc:
            self.store.update(job_id, status="failed", message="Job failed", error=str(exc))
        finally:
            self.media_handler.cleanup_job_dir(job_dir)

    def _process_media(self, job_id: str, job_dir: Path, source_path: Path) -> None:
        del job_dir
        self.store.update(job_id, status="transcoding", message="Transcoding audio")
        standard_audio_path = self.media_handler.convert_to_standard_wav(source_path)
        self.store.update(job_id, status="recognizing", message="Running local transcription")
        text, srt = self.asr_client.transcribe(standard_audio_path)
        job = self.store.get(job_id)
        self.history_store.save(
            job_id=job_id,
            source_type=job.source_type,
            source_label=job.source_value,
            text=text,
            srt=srt,
        )
        self.store.update(job_id, status="succeeded", message="Transcription complete", text=text, srt=srt, error=None)

    def _build_batch_summary(self, jobs: list[JobRecord]) -> dict[str, int]:
        summary = {"total": len(jobs), "queued": 0, "running": 0, "succeeded": 0, "failed": 0}
        for job in jobs:
            if job.status == "queued":
                summary["queued"] += 1
            elif job.status == "succeeded":
                summary["succeeded"] += 1
            elif job.status == "failed":
                summary["failed"] += 1
            else:
                summary["running"] += 1
        return summary

    def _aggregate_batch_status(self, summary: dict[str, int]) -> str:
        if summary["running"] > 0:
            return "running"
        if summary["queued"] == summary["total"]:
            return "queued"
        if summary["succeeded"] == summary["total"]:
            return "succeeded"
        if summary["failed"] == summary["total"]:
            return "failed"
        if summary["failed"] > 0:
            return "partial_failed"
        return "running"
