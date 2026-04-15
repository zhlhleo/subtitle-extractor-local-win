from __future__ import annotations

import json
import re
import urllib.parse

import requests

from backend.core.resolvers.base import ResolvedMedia
from backend.core.resolvers.base import ResolvedStream

MOBILE_UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"


class DouyinResolver:
    def __init__(self, session: requests.Session | None = None):
        self.session = session or requests.Session()

    def resolve(self, url: str) -> ResolvedMedia:
        share_response = self.session.get(url, headers={"User-Agent": MOBILE_UA}, timeout=30)
        page_url = share_response.url
        page_response = self.session.get(page_url, headers={"User-Agent": MOBILE_UA}, timeout=30)
        page_response.raise_for_status()
        payload = self._extract_payload(page_response.text)
        item = payload["videoInfoRes"]["item_list"][0]
        video = item["video"]

        streams = []
        for bit_rate in video.get("bit_rate") or []:
            play_addr = bit_rate.get("play_addr") or {}
            url_list = play_addr.get("url_list") or []
            if url_list:
                streams.append(
                    ResolvedStream(
                        url=url_list[0],
                        kind="video",
                        container="mp4",
                        bitrate=int(bit_rate.get("bit_rate") or 0),
                        headers={"User-Agent": MOBILE_UA, "Referer": page_url, "Accept": "*/*"},
                    )
                )

        if not streams:
            url_list = (video.get("play_addr") or {}).get("url_list") or []
            if url_list:
                streams.append(
                    ResolvedStream(
                        url=url_list[0],
                        kind="video",
                        container="mp4",
                        bitrate=0,
                        headers={"User-Agent": MOBILE_UA, "Referer": page_url, "Accept": "*/*"},
                    )
                )

        if not streams:
            raise RuntimeError("Douyin page structure changed and could not be resolved")

        return ResolvedMedia(platform="douyin", title=item.get("desc") or item.get("aweme_id", "douyin"), source_url=page_url, audio_streams=[], video_streams=streams)

    def _extract_payload(self, html: str) -> dict:
        match = re.search(r'<script id="RENDER_DATA" type="application/json">(.*?)</script>', html)
        if match:
            return json.loads(urllib.parse.unquote(match.group(1)))

        inline_match = re.search(r'"videoInfoRes":(\{.*?\}),"itemId"', html)
        if inline_match:
            return {"videoInfoRes": json.loads(inline_match.group(1))}

        raise RuntimeError("Douyin page structure changed and could not be resolved")
