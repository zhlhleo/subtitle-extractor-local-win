from __future__ import annotations

import re
import shutil
from pathlib import Path
from urllib.parse import urlparse

import ffmpeg
import requests

from backend.core.config import Settings
from backend.core.cookies import CookieLoader
from backend.core.resolvers.bilibili import BilibiliResolver
from backend.core.resolvers.douyin import DouyinResolver
from backend.core.resolvers.router import ResolverRouter
from backend.core.resolvers.xiaohongshu import XiaohongshuResolver
from backend.core.resolvers.youtube import YouTubeResolver


def build_standard_output_path(input_path: Path) -> Path:
    return input_path.with_name(f"{input_path.stem}.standard.wav")


class MediaHandler:
    def __init__(
        self,
        settings: Settings,
        resolver_router: ResolverRouter | None = None,
        download_session: requests.Session | None = None,
    ):
        self.settings = settings
        self.settings.ensure_directories()
        self.download_session = download_session or requests.Session()
        self.resolver_router = resolver_router or self._build_resolver_router()

    def create_job_dir(self, job_id: str) -> Path:
        job_dir = self.settings.temp_dir / job_id
        job_dir.mkdir(parents=True, exist_ok=True)
        return job_dir

    def download_from_url(self, url: str, job_dir: Path) -> Path:
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"}:
            raise ValueError("URL must start with http:// or https://")

        resolved = self.resolver_router.resolve(url)
        stream = resolved.best_stream()
        suffix = stream.container or ("mp4" if stream.kind == "video" else "bin")
        target = job_dir / f"{self._sanitize_filename(resolved.title)}.{suffix}"

        response = self.download_session.get(
            stream.url,
            headers=stream.headers,
            stream=True,
            timeout=120,
        )
        response.raise_for_status()
        with target.open("wb") as handle:
            for chunk in response.iter_content(chunk_size=1024 * 64):
                if chunk:
                    handle.write(chunk)
        return target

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

    def _build_resolver_router(self) -> ResolverRouter:
        douyin_session = self._build_platform_session(["douyin.com", "iesdouyin.com"])
        xhs_session = self._build_platform_session(["xiaohongshu.com"])
        bilibili_session = self._build_platform_session(["bilibili.com"])
        return ResolverRouter(
            [
                (lambda url: any(host in url for host in ("douyin.com", "iesdouyin.com")), DouyinResolver(session=douyin_session)),
                (lambda url: any(host in url for host in ("xiaohongshu.com", "xhslink.com")), XiaohongshuResolver(session=xhs_session)),
                (lambda url: any(host in url for host in ("bilibili.com", "b23.tv")), BilibiliResolver(session=bilibili_session)),
                (lambda url: any(host in url for host in ("youtube.com", "youtu.be")), YouTubeResolver()),
            ]
        )

    def _build_platform_session(self, domains: list[str]) -> requests.Session:
        session = requests.Session()
        cookie_loader = CookieLoader(browser_name=self.settings.cookie_browser)
        try:
            session.cookies.update(cookie_loader.load(domains))
        except Exception:
            pass
        session.headers.update({"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/146.0.0.0 Safari/537.36"})
        return session

    def _sanitize_filename(self, value: str) -> str:
        sanitized = re.sub(r"[^A-Za-z0-9._-]+", "_", value).strip("_")
        return sanitized[:80] or "download"
