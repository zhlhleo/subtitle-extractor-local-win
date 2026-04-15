from __future__ import annotations

import json
import re

import requests

from backend.core.resolvers.base import ResolvedMedia
from backend.core.resolvers.base import ResolvedStream


class XiaohongshuResolver:
    def __init__(self, session: requests.Session | None = None):
        self.session = session or requests.Session()

    def resolve(self, url: str) -> ResolvedMedia:
        response = self.session.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
        response.raise_for_status()
        state = self._extract_initial_state(response.text)
        note_map = state["note"]["noteDetailMap"]
        note = next(iter(note_map.values()))["note"]
        streams = [
            ResolvedStream(
                url=stream["masterUrl"].replace("\\/", "/").replace("http://", "https://"),
                kind="video",
                container="mp4",
                bitrate=int(stream.get("avgBitrate") or 0),
                headers={"User-Agent": "Mozilla/5.0", "Referer": response.url},
            )
            for stream in note.get("video", {}).get("media", {}).get("stream", {}).get("h264", [])
            if stream.get("masterUrl")
        ]
        if not streams:
            og_match = re.search(r'<meta name="og:video" content="([^"]+)"', response.text)
            if og_match:
                streams.append(
                    ResolvedStream(
                        url=og_match.group(1),
                        kind="video",
                        container="mp4",
                        bitrate=0,
                        headers={"User-Agent": "Mozilla/5.0", "Referer": response.url},
                    )
                )
        if not streams:
            raise RuntimeError("Xiaohongshu page structure changed and could not be resolved")
        return ResolvedMedia(platform="xiaohongshu", title=note.get("title") or note.get("desc") or "xiaohongshu", source_url=response.url, audio_streams=[], video_streams=streams)

    def _extract_initial_state(self, html: str) -> dict:
        match = re.search(r'window\.__INITIAL_STATE__\s*=\s*(\{.*?\})</script>', html)
        if not match:
            raise RuntimeError("Xiaohongshu page structure changed and could not be resolved")
        raw = re.sub(r'\bundefined\b', 'null', match.group(1))
        return json.loads(raw)
