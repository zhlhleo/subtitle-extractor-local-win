from __future__ import annotations

import os
import time
from html import escape
from pathlib import Path

import gradio as gr
import requests
from dotenv import load_dotenv


load_dotenv()

APP_CSS = """
body, .gradio-container { font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; background: #f4fbfa; }
.workbench-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 14px; }
.workbench-card { min-height: 88px; border-radius: 18px; border: 1px solid #cbeee8; background: #ffffff; }
.workbench-card button { min-height: 88px; border-radius: 18px; font-size: 18px; font-weight: 700; color: #134e4a; }
.section-shell { border: 1px solid #d7f1ed; border-radius: 20px; background: #ffffff; padding: 18px; }
.result-copy-row { align-items: center; gap: 10px; margin-bottom: 8px; }
.result-copy-label { margin: 0; font-size: 14px; font-weight: 700; color: #134e4a; }
.result-copy-status { margin: 0; font-size: 13px; color: #0f766e; min-height: 20px; }
.history-header { display: flex; align-items: center; justify-content: space-between; gap: 16px; margin-bottom: 12px; }
.history-actions { display: flex; gap: 10px; }
#history-cards .wrap, #batch-cards .wrap { display: flex; flex-direction: column; gap: 12px; }
#history-cards label, #batch-cards label { margin: 0; border: 1px solid #cfe8e3; border-radius: 16px; padding: 14px 16px; background: #ffffff; transition: background-color 0.2s ease, border-color 0.2s ease; cursor: pointer; }
#history-cards label:hover, #batch-cards label:hover { background: #f0fdfa; border-color: #14b8a6; }
#history-cards label:has(input:checked), #batch-cards label:has(input:checked) { background: #ecfeff; border-color: #0d9488; }
#history-cards label span, #batch-cards label span { display: block; width: 100%; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; font-size: 14px; color: #134e4a; }
.detail-meta { margin-bottom: 14px; color: #0f766e; font-size: 14px; }
@media (max-width: 768px) {
  .workbench-grid { grid-template-columns: 1fr; }
}
"""


def normalize_backend_url(url: str) -> str:
    return url.rstrip("/")


def get_default_backend_url() -> str:
    return normalize_backend_url(os.getenv("FRONTEND_BACKEND_URL", "http://127.0.0.1:8000"))


def get_default_frontend_host() -> str:
    return os.getenv("FRONTEND_HOST", "127.0.0.1")


def get_default_frontend_port() -> int:
    return int(os.getenv("FRONTEND_PORT", "7860"))


def get_default_frontend_inbrowser() -> bool:
    return os.getenv("FRONTEND_INBROWSER", "false").strip().lower() == "true"


def build_copy_status_message(value: str) -> str:
    return "Copied" if value.strip() else "Nothing to copy"


def detect_history_source_label(source_type: str, source_label: str) -> str:
    if source_type == "file":
        return "Local upload"
    lowered = source_label.lower()
    if "douyin.com" in lowered or "iesdouyin.com" in lowered:
        return "Douyin"
    if "xiaohongshu.com" in lowered or "xhslink.com" in lowered:
        return "Xiaohongshu"
    if "bilibili.com" in lowered or "b23.tv" in lowered:
        return "Bilibili"
    if "youtube.com" in lowered or "youtu.be" in lowered:
        return "YouTube"
    return "Other"


def format_history_timestamp(created_at: str) -> str:
    return created_at.replace("T", " ")[:16]


def build_history_choice_label(record: dict) -> str:
    return f"{detect_history_source_label(record['source_type'], record['source_label'])}  |  {record['source_label']}  |  {format_history_timestamp(record['created_at'])}"


def build_history_detail_meta(source_label: str, created_at: str) -> str:
    return f"<div class='detail-meta'>{escape(source_label)} | {escape(format_history_timestamp(created_at))}</div>"


def parse_url_input(value: str) -> list[str]:
    return [line.strip() for line in value.splitlines() if line.strip()]


def build_batch_choice_label(job: dict) -> str:
    source = detect_history_source_label(job.get("source_type", "url"), job["source_label"])
    return f"{source}  |  {job['message']}  |  {job['source_label']}"


def build_batch_summary_text(batch_payload: dict) -> str:
    summary = batch_payload["summary"]
    return (
        "## Current Batch Jobs\n"
        f"Total {summary['total']}, queued {summary['queued']}, running {summary['running']}, "
        f"succeeded {summary['succeeded']}, failed {summary['failed']}"
    )


def get_batch_job_output(jobs: list[dict], selected_job_id: str | None) -> tuple[str, str, str]:
    if not jobs or not selected_job_id:
        return "Select a job card to view the current result", "", ""

    selected_job = next((job for job in jobs if job["job_id"] == selected_job_id), None)
    if selected_job is None:
        return "Select a job card to view the current result", "", ""
    if selected_job["status"] == "failed":
        error = selected_job.get("error") or selected_job["message"]
        return f"Job failed: {error}", "", ""
    if selected_job["status"] != "succeeded":
        return selected_job["message"], "", ""
    return selected_job["message"], selected_job.get("text", ""), selected_job.get("srt", "")


def _poll_job(backend_url: str, job_id: str):
    base_url = normalize_backend_url(backend_url)
    timeout_seconds = int(os.getenv("JOB_TIMEOUT_SECONDS", "900"))
    interval_seconds = float(os.getenv("JOB_POLL_INTERVAL_SECONDS", "3"))
    deadline = time.monotonic() + timeout_seconds

    while time.monotonic() < deadline:
        status_response = requests.get(f"{base_url}/jobs/{job_id}", timeout=30)
        status_response.raise_for_status()
        payload = status_response.json()
        status = payload["status"]
        message = payload.get("message") or status

        if status == "succeeded":
            result_response = requests.get(f"{base_url}/jobs/{job_id}/result", timeout=30)
            result_response.raise_for_status()
            result = result_response.json()
            yield message, result["text"], result["srt"]
            return

        if status == "failed":
            raise RuntimeError(payload.get("error") or "Subtitle extraction failed")

        yield message, "", ""
        time.sleep(interval_seconds)

    raise TimeoutError("Timed out while waiting for transcription result")


def _poll_batch(backend_url: str, batch_id: str):
    base_url = normalize_backend_url(backend_url)
    timeout_seconds = int(os.getenv("JOB_TIMEOUT_SECONDS", "900"))
    interval_seconds = float(os.getenv("JOB_POLL_INTERVAL_SECONDS", "3"))
    deadline = time.monotonic() + timeout_seconds

    while time.monotonic() < deadline:
        response = requests.get(f"{base_url}/batches/{batch_id}", timeout=30)
        response.raise_for_status()
        payload = response.json()
        yield payload
        if payload["status"] in {"succeeded", "failed", "partial_failed"}:
            return
        time.sleep(interval_seconds)

    raise TimeoutError("Timed out while waiting for batch transcription results")


def fetch_history_list(backend_url: str):
    response = requests.get(f"{normalize_backend_url(backend_url)}/history", timeout=30)
    response.raise_for_status()
    records = sorted(response.json(), key=lambda item: item["created_at"], reverse=True)
    labels = [build_history_choice_label(record) for record in records]
    if not labels:
        return gr.update(choices=["No history yet"], value=None), records
    return gr.update(choices=labels, value=None), records


def fetch_trash_list(backend_url: str):
    response = requests.get(f"{normalize_backend_url(backend_url)}/history/trash", timeout=30)
    response.raise_for_status()
    records = sorted(response.json(), key=lambda item: item["created_at"], reverse=True)
    labels = [build_history_choice_label(record) for record in records]
    if not labels:
        return gr.update(choices=["No history yet"], value=None), records
    return gr.update(choices=labels, value=None), records


def _match_record(records: list[dict], selected_label: str | None):
    if not records or not selected_label or selected_label == "No history yet":
        return None
    return next((record for record in records if build_history_choice_label(record) == selected_label), None)


def delete_history_record(backend_url: str, records: list[dict], selected_label: str | None):
    record = _match_record(records, selected_label)
    if record is None:
        return gr.update(choices=[build_history_choice_label(item) for item in records] or ["No history yet"], value=None), records
    response = requests.post(f"{normalize_backend_url(backend_url)}/history/{record['id']}/delete", timeout=30)
    response.raise_for_status()
    return fetch_history_list(backend_url)


def restore_history_record(backend_url: str, records: list[dict], selected_label: str | None):
    record = _match_record(records, selected_label)
    if record is None:
        return gr.update(choices=[build_history_choice_label(item) for item in records] or ["No history yet"], value=None), records
    response = requests.post(f"{normalize_backend_url(backend_url)}/history/{record['id']}/restore", timeout=30)
    response.raise_for_status()
    return fetch_trash_list(backend_url)


def open_history_detail(backend_url: str, records: list[dict], selected_label: str | None):
    if not records or not selected_label or selected_label == "No history yet":
        return "", "", "", "", gr.update(visible=True), gr.update(visible=False), gr.update(visible=False), gr.update(visible=False)

    selected_record = next((record for record in records if build_history_choice_label(record) == selected_label), None)
    if selected_record is None:
        return "", "", "", "", gr.update(visible=True), gr.update(visible=False), gr.update(visible=False), gr.update(visible=False)

    response = requests.get(f"{normalize_backend_url(backend_url)}/history/{selected_record['id']}", timeout=30)
    response.raise_for_status()
    payload = response.json()
    source = detect_history_source_label(payload["source_type"], payload["source_label"])
    meta = build_history_detail_meta(payload["source_label"], payload["created_at"])
    return source, meta, payload["text"], payload["srt"], gr.update(visible=False), gr.update(visible=True), gr.update(visible=False), gr.update(visible=False)


def show_history_list_view():
    return gr.update(visible=True), gr.update(visible=False), gr.update(visible=False)


def show_trash_view():
    return gr.update(visible=False), gr.update(visible=False), gr.update(visible=False), gr.update(visible=True), gr.update(visible=False), gr.update(visible=False)


def show_content_layout(view: str):
    url_update, file_update, history_update, detail_update, result_update = show_content_view(view)
    return url_update, file_update, history_update, detail_update, result_update, gr.update(visible=False)


def show_history_list_layout():
    history_update, detail_update, result_update = show_history_list_view()
    return gr.update(visible=False), gr.update(visible=False), history_update, detail_update, result_update, gr.update(visible=False)


def show_content_view(view: str):
    return (
        gr.update(visible=view == "url"),
        gr.update(visible=view == "file"),
        gr.update(visible=view == "history_list"),
        gr.update(visible=view == "history_detail"),
        gr.update(visible=view in {"url", "file"}),
    )


def run_url_workflow(url: str, backend_url: str):
    if not url.strip():
        yield "Enter at least one platform URL", "", ""
        return

    response = requests.post(
        f"{normalize_backend_url(backend_url)}/jobs/from-url",
        json={"url": url.strip()},
        timeout=30,
    )
    response.raise_for_status()
    job_id = response.json()["job_id"]
    yield from _poll_job(backend_url, job_id)


def run_url_submission(url_input: str, backend_url: str):
    urls = parse_url_input(url_input)
    empty_batch = {"jobs": [], "summary": {"total": 0, "queued": 0, "running": 0, "succeeded": 0, "failed": 0}}
    hidden_summary = gr.update(value="", visible=False)
    hidden_list = gr.update(choices=[], value=None, visible=False)

    if not urls:
        yield hidden_summary, hidden_list, empty_batch, "Enter at least one platform URL", "", "", "", ""
        return

    if len(urls) == 1:
        for status, text, srt in run_url_workflow(urls[0], backend_url):
            yield hidden_summary, hidden_list, empty_batch, status, text, srt, "", ""
        return

    response = requests.post(
        f"{normalize_backend_url(backend_url)}/jobs/from-urls",
        json={"urls": urls},
        timeout=30,
    )
    response.raise_for_status()
    batch_id = response.json()["batch_id"]

    for batch_payload in _poll_batch(backend_url, batch_id):
        choices = [(build_batch_choice_label(job), job["job_id"]) for job in batch_payload["jobs"]]
        yield (
            gr.update(value=build_batch_summary_text(batch_payload), visible=True),
            gr.update(choices=choices, value=None, visible=True),
            batch_payload,
            f"Batch status: {batch_payload['status']}. Select a job card to view the current result.",
            "",
            "",
            "",
            "",
        )


def run_file_workflow(file_path: str | None, backend_url: str):
    if not file_path:
        yield "Upload a file first", "", ""
        return

    path = Path(file_path)
    with path.open("rb") as handle:
        response = requests.post(
            f"{normalize_backend_url(backend_url)}/jobs/from-file",
            files={"file": (path.name, handle, "application/octet-stream")},
            timeout=60,
        )
    response.raise_for_status()
    job_id = response.json()["job_id"]
    yield from _poll_job(backend_url, job_id)


def run_file_submission(file_path: str | None, backend_url: str):
    for status, text, srt in run_file_workflow(file_path, backend_url):
        yield status, text, srt, "", ""


def open_batch_job_result(batch_payload: dict, selected_job_id: str | None):
    jobs = batch_payload.get("jobs", []) if batch_payload else []
    status, text, srt = get_batch_job_output(jobs, selected_job_id)
    return status, text, srt, "", ""


def build_app() -> gr.Blocks:
    default_backend_url = get_default_backend_url()

    with gr.Blocks(title="Subtitle Extractor", css=APP_CSS) as demo:
        backend_url = gr.State(default_backend_url)
        history_state = gr.State([])
        batch_state = gr.State({"jobs": [], "summary": {"total": 0, "queued": 0, "running": 0, "succeeded": 0, "failed": 0}})

        gr.Markdown("# Multi-Platform Subtitle Extraction Workbench")
        gr.Markdown("Switch between URL, file, and history workflows above. Review the current status, transcript, and SRT output below.")

        with gr.Row(elem_classes="workbench-grid"):
            url_nav = gr.Button("Extract from URL", variant="secondary", elem_classes="workbench-card")
            file_nav = gr.Button("Upload File", variant="secondary", elem_classes="workbench-card")
            history_nav = gr.Button("History", variant="secondary", elem_classes="workbench-card")

        with gr.Column(elem_classes="section-shell"):
            with gr.Column(visible=True) as url_column:
                gr.Markdown("## Extract from URL")
                url_input = gr.Textbox(label="Platform URLs", lines=5, placeholder="One URL per line. Batch paste Douyin, Xiaohongshu, Bilibili, or YouTube links.")
                url_button = gr.Button("Start Extraction", variant="primary")
                batch_summary = gr.Markdown(visible=False)
                batch_list = gr.Radio(label="Current Job Cards", choices=[], elem_id="batch-cards", visible=False)

            with gr.Column(visible=False) as file_column:
                gr.Markdown("## Upload File")
                file_input = gr.File(label="Upload audio or video file", type="filepath")
                file_button = gr.Button("Upload and Transcribe", variant="primary")

            with gr.Column(visible=False) as history_list_column:
                with gr.Row(elem_classes="history-header"):
                    gr.Markdown("## History")
                    with gr.Row(elem_classes="history-actions"):
                        trash_button = gr.Button("Trash")
                        refresh_button = gr.Button("Refresh History")
                history_list = gr.Radio(label="History Cards", choices=[], elem_id="history-cards")
                with gr.Row():
                    history_open_button = gr.Button("Open Details")
                    delete_button = gr.Button("Delete")

            with gr.Column(visible=False) as trash_list_column:
                with gr.Row(elem_classes="history-header"):
                    gr.Markdown("## Trash")
                    with gr.Row(elem_classes="history-actions"):
                        history_back_button = gr.Button("Back to History")
                        refresh_trash_button = gr.Button("Refresh Trash")
                trash_list = gr.Radio(label="Trash Cards", choices=[], elem_id="history-cards")
                restore_button = gr.Button("Restore")

            with gr.Column(visible=False) as history_detail_column:
                back_button = gr.Button("Back to History List")
                detail_source = gr.Markdown("## History Details")
                detail_meta = gr.HTML()
                detail_text = gr.TextArea(label="Transcript", interactive=False, lines=12)
                detail_srt = gr.TextArea(label="SRT Subtitles", interactive=False, lines=12)

        with gr.Column(elem_classes="section-shell", visible=True) as result_column:
            gr.Markdown("## Current Result")
            status_box = gr.Textbox(label="Current Status", interactive=False)
            with gr.Row(elem_classes="result-copy-row"):
                gr.Markdown("Transcript", elem_classes="result-copy-label")
                text_copy_button = gr.Button("Copy", size="sm")
                text_copy_status = gr.Markdown("", elem_classes="result-copy-status")
            text_box = gr.TextArea(label="", interactive=False, lines=12)
            with gr.Row(elem_classes="result-copy-row"):
                gr.Markdown("SRT Subtitles", elem_classes="result-copy-label")
                srt_copy_button = gr.Button("Copy", size="sm")
                srt_copy_status = gr.Markdown("", elem_classes="result-copy-status")
            srt_box = gr.TextArea(label="", interactive=False, lines=12)

        url_nav.click(lambda: show_content_layout("url"), outputs=[url_column, file_column, history_list_column, history_detail_column, result_column, trash_list_column])
        file_nav.click(lambda: show_content_layout("file"), outputs=[url_column, file_column, history_list_column, history_detail_column, result_column, trash_list_column])
        history_nav.click(lambda: show_content_layout("history_list"), outputs=[url_column, file_column, history_list_column, history_detail_column, result_column, trash_list_column])

        url_button.click(
            fn=run_url_submission,
            inputs=[url_input, backend_url],
            outputs=[batch_summary, batch_list, batch_state, status_box, text_box, srt_box, text_copy_status, srt_copy_status],
        )
        batch_list.change(fn=open_batch_job_result, inputs=[batch_state, batch_list], outputs=[status_box, text_box, srt_box, text_copy_status, srt_copy_status])
        file_button.click(fn=run_file_submission, inputs=[file_input, backend_url], outputs=[status_box, text_box, srt_box, text_copy_status, srt_copy_status])
        text_copy_button.click(
            fn=build_copy_status_message,
            inputs=[text_box],
            outputs=[text_copy_status],
            js="""
            async (value) => {
                if (value && value.trim()) {
                    await navigator.clipboard.writeText(value);
                }
                return [value];
            }
            """,
        )
        srt_copy_button.click(
            fn=build_copy_status_message,
            inputs=[srt_box],
            outputs=[srt_copy_status],
            js="""
            async (value) => {
                if (value && value.trim()) {
                    await navigator.clipboard.writeText(value);
                }
                return [value];
            }
            """,
        )

        refresh_button.click(fn=fetch_history_list, inputs=[backend_url], outputs=[history_list, history_state])
        history_open_button.click(
            fn=open_history_detail,
            inputs=[backend_url, history_state, history_list],
            outputs=[detail_source, detail_meta, detail_text, detail_srt, history_list_column, history_detail_column, result_column, trash_list_column],
        )
        delete_button.click(fn=delete_history_record, inputs=[backend_url, history_state, history_list], outputs=[history_list, history_state])
        trash_button.click(fn=show_trash_view, outputs=[url_column, file_column, history_list_column, trash_list_column, result_column, history_detail_column])
        trash_button.click(fn=fetch_trash_list, inputs=[backend_url], outputs=[trash_list, history_state])
        refresh_trash_button.click(fn=fetch_trash_list, inputs=[backend_url], outputs=[trash_list, history_state])
        restore_button.click(fn=restore_history_record, inputs=[backend_url, history_state, trash_list], outputs=[trash_list, history_state])
        history_back_button.click(fn=show_history_list_layout, outputs=[url_column, file_column, history_list_column, history_detail_column, result_column, trash_list_column])
        history_back_button.click(fn=fetch_history_list, inputs=[backend_url], outputs=[history_list, history_state])
        back_button.click(fn=show_history_list_layout, outputs=[url_column, file_column, history_list_column, history_detail_column, result_column, trash_list_column])

    return demo


def launch_app(demo: gr.Blocks | None = None, **kwargs):
    blocks = demo or build_app()
    launch_kwargs = {
        "pwa": True,
        "server_name": get_default_frontend_host(),
        "server_port": get_default_frontend_port(),
        "inbrowser": get_default_frontend_inbrowser(),
    }
    launch_kwargs.update(kwargs)
    return blocks.launch(**launch_kwargs)


if __name__ == "__main__":
    launch_app()
