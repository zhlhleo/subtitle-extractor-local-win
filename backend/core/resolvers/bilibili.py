from __future__ import annotations

import json
import re

import requests

from backend.core.resolvers.base import ResolvedMedia
from backend.core.resolvers.base import ResolvedStream


class BilibiliResolver:
    def __init__(self, session: requests.Session | None = None):
        self.session = session or requests.Session()

    def resolve(self, url: str) -> ResolvedMedia:
        response = self.session.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
        response.raise_for_status()
        playinfo = self._extract_json(response.text, r'window\.__playinfo__=(\{.*?\})</script>')
        initial_state = self._extract_json(response.text, r'window\.__INITIAL_STATE__=(\{.*?\})(?:;|</script>)')
        dash = playinfo["data"]["dash"]
        audio_streams = [
            ResolvedStream(
                url=item["baseUrl"],
                kind="audio",
                container="m4a",
                bitrate=int(item.get("bandwidth") or 0),
                headers={"Referer": response.url, "User-Agent": "Mozilla/5.0"},
            )
            for item in dash.get("audio", [])
            if item.get("baseUrl")
        ]
        video_streams = [
            ResolvedStream(
                url=item["baseUrl"],
                kind="video",
                container="mp4",
                bitrate=int(item.get("bandwidth") or 0),
                headers={"Referer": response.url, "User-Agent": "Mozilla/5.0"},
            )
            for item in dash.get("video", [])
            if item.get("baseUrl")
        ]
        return ResolvedMedia(platform="bilibili", title=initial_state["videoData"]["title"], source_url=response.url, audio_streams=audio_streams, video_streams=video_streams)

    def _extract_json(self, html: str, pattern: str) -> dict:
        match = re.search(pattern, html)
        if not match:
            raise RuntimeError("Bilibili page structure changed and could not be resolved")
        return json.loads(match.group(1))
