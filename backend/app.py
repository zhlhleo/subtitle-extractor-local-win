from __future__ import annotations

from fastapi import FastAPI, File, HTTPException, UploadFile
from pydantic import BaseModel

from backend.core.config import Settings, get_settings
from backend.core.history_store import HistoryStore
from backend.core.jobs import JobProcessor, JobStore


class UrlRequest(BaseModel):
    url: str


class UrlBatchRequest(BaseModel):
    urls: list[str]


def create_app(
    settings: Settings | None = None,
    store: JobStore | None = None,
    processor: JobProcessor | None = None,
    history_store: HistoryStore | None = None,
) -> FastAPI:
    app_settings = settings or get_settings()
    app_store = store or JobStore()
    app_history_store = history_store or HistoryStore(app_settings.history_db_path)
    app_processor = processor or JobProcessor(settings=app_settings, store=app_store, history_store=app_history_store)

    app = FastAPI(title="Subtitle Extractor Backend")

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/jobs/from-url")
    def create_job_from_url(payload: UrlRequest) -> dict[str, str]:
        job_id = app_processor.start_url_job(payload.url)
        return {"job_id": job_id, "status": "queued"}

    @app.post("/jobs/from-urls")
    def create_jobs_from_urls(payload: UrlBatchRequest) -> dict[str, str | list[str]]:
        urls = [url.strip() for url in payload.urls if url.strip()]
        if not urls:
            raise HTTPException(status_code=400, detail="At least one URL is required")
        batch_id, job_ids = app_processor.start_url_jobs(urls)
        return {"batch_id": batch_id, "job_ids": job_ids, "status": "queued"}

    @app.post("/jobs/from-file")
    async def create_job_from_file(file: UploadFile = File(...)) -> dict[str, str]:
        content = await file.read()
        job_id = app_processor.start_file_job(file.filename or "upload.bin", content)
        return {"job_id": job_id, "status": "queued"}

    @app.get("/jobs/{job_id}")
    def get_job(job_id: str) -> dict[str, str | None]:
        try:
            job = app_store.get(job_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Job not found") from exc

        return {
            "job_id": job.job_id,
            "status": job.status,
            "message": job.message,
            "error": job.error,
        }

    @app.get("/jobs/{job_id}/result")
    def get_job_result(job_id: str) -> dict[str, str]:
        try:
            job = app_store.get(job_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Job not found") from exc

        if job.status != "succeeded":
            raise HTTPException(status_code=409, detail=job.error or f"Job status is {job.status}")

        return {"job_id": job.job_id, "text": job.text, "srt": job.srt}

    @app.get("/batches/{batch_id}")
    def get_batch_status(batch_id: str) -> dict[str, object]:
        try:
            return app_processor.get_batch_status(batch_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Batch not found") from exc

    @app.get("/history")
    def list_history() -> list[dict[str, str | int]]:
        records = app_history_store.list_records()
        return [
            {
                "id": record.id,
                "job_id": record.job_id,
                "source_type": record.source_type,
                "source_label": record.source_label,
                "created_at": record.created_at,
            }
            for record in records
        ]

    @app.get("/history/trash")
    def list_history_trash() -> list[dict[str, str | int]]:
        records = app_history_store.list_trash_records()
        return [
            {
                "id": record.id,
                "job_id": record.job_id,
                "source_type": record.source_type,
                "source_label": record.source_label,
                "created_at": record.created_at,
            }
            for record in records
        ]

    @app.get("/history/{record_id}")
    def get_history_detail(record_id: int) -> dict[str, str | int]:
        try:
            record = app_history_store.get(record_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="History record not found") from exc

        return {
            "id": record.id,
            "job_id": record.job_id,
            "source_type": record.source_type,
            "source_label": record.source_label,
            "text": record.text,
            "srt": record.srt,
            "created_at": record.created_at,
        }

    @app.post("/history/{record_id}/delete")
    def delete_history(record_id: int) -> dict[str, str | int]:
        try:
            app_history_store.soft_delete(record_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="History record not found") from exc
        return {"id": record_id, "status": "deleted"}

    @app.post("/history/{record_id}/restore")
    def restore_history(record_id: int) -> dict[str, str | int]:
        try:
            app_history_store.restore(record_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="History record not found") from exc
        return {"id": record_id, "status": "restored"}

    return app


app = create_app()
