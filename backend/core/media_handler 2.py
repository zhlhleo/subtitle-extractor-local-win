from __future__ import annotations

import shutil
from pathlib import Path
from urllib.parse import urlparse

import ffmpeg
import yt_dlp
from yt_dlp.utils import DownloadError

from backend.core.config import Settings


def build_standard_output_path(input_path: Path) -> Path:
    return input_path.with_name(f"{input_path.stem}.standard.wav")


class MediaHandler:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.settings.ensure_directories()

    def create_job_dir(self, job_id: str) -> Path:
        job_dir = self.settings.temp_dir / job_id
        job_dir.mkdir(parents=True, exist_ok=True)
        return job_dir

    def download_from_url(self, url: str, job_dir: Path) -> Path:
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"}:
            raise ValueError("URL must start with http:// or https://")

        before = set(job_dir.iterdir()) if job_dir.exists() else set()
        try:
            with yt_dlp.YoutubeDL(self._build_download_options(job_dir)) as downloader:
                info = downloader.extract_info(url, download=True)
                downloads = info.get("requested_downloads") or []
                if downloads and downloads[0].get("filepath"):
                    return Path(downloads[0]["filepath"])

                prepared = downloader.prepare_filename(info)
                prepared_path = Path(prepared)
                if prepared_path.exists():
                    return prepared_path
        except DownloadError as exc:
            raise RuntimeError(self._normalize_download_error(exc)) from exc

        created = sorted(set(job_dir.iterdir()) - before, key=lambda item: item.stat().st_mtime)
        if not created:
            raise RuntimeError("yt-dlp did not produce an audio file")
        return created[-1]

    def save_upload(self, filename: str, content: bytes, job_dir: Path) -> Path:
        safe_name = Path(filename or "upload.bin").name
        target = job_dir / safe_name
        target.write_bytes(content)
        return target

    def convert_to_standard_wav(self, input_path: Path) -> Path:
        output_path = build_standard_output_path(input_path)
        stream = ffmpeg.input(str(input_path))
        stream = ffmpeg.output(stream, str(output_path), ar=16000, ac=1, acodec="pcm_s16le")
        ffmpeg.run(stream.overwrite_output(), capture_stdout=True, capture_stderr=True)
        return output_path

    def cleanup_job_dir(self, job_dir: Path) -> None:
        shutil.rmtree(job_dir, ignore_errors=True)

    def _build_download_options(self, job_dir: Path) -> dict:
        options = {
            "format": "bestaudio/best",
            "outtmpl": str(job_dir / "%(title).200s.%(ext)s"),
            "quiet": True,
            "no_warnings": True,
            "noprogress": True,
            "restrictfilenames": True,
        }
        if self.settings.yt_dlp_cookies_from_browser:
            options["cookiesfrombrowser"] = (self.settings.yt_dlp_cookies_from_browser, None, None, None)
        return options

    def _normalize_download_error(self, error: DownloadError) -> str:
        message = str(error)
        if "Fresh cookies" in message or "cookies" in message.lower():
            browser = self.settings.yt_dlp_cookies_from_browser.capitalize() or "Chrome"
            return f"Failed to download the platform video: valid {browser} cookies are required. Sign in to Douyin again in {browser} and retry."
        return message
