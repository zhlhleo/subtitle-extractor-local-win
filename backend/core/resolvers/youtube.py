from __future__ import annotations

import re

from pytubefix import YouTube

from backend.core.resolvers.base import ResolvedMedia
from backend.core.resolvers.base import ResolvedStream


class YouTubeResolver:
    def __init__(self, youtube_cls=YouTube):
        self.youtube_cls = youtube_cls

    def resolve(self, url: str) -> ResolvedMedia:
        video = self.youtube_cls(url)
        audio_streams = []
        for stream in video.streams.filter(only_audio=True):
            audio_streams.append(
                ResolvedStream(
                    url=stream.url,
                    kind="audio",
                    container=self._container_from_mime(stream.mime_type),
                    bitrate=self._abr_to_int(stream.abr),
                )
            )
        video_streams = []
        return ResolvedMedia(platform="youtube", title=video.title, source_url=video.watch_url, audio_streams=audio_streams, video_streams=video_streams)

    def _abr_to_int(self, value: str | None) -> int:
        if not value:
            return 0
        match = re.search(r'(\d+)', value)
        return int(match.group(1)) * 1000 if match else 0

    def _container_from_mime(self, mime_type: str) -> str:
        return mime_type.split("/", 1)[1].split(";", 1)[0]
