from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class ResolvedStream:
    url: str
    kind: str
    container: str
    bitrate: int = 0
    headers: dict[str, str] = field(default_factory=dict)


@dataclass(slots=True)
class ResolvedMedia:
    platform: str
    title: str
    source_url: str
    audio_streams: list[ResolvedStream]
    video_streams: list[ResolvedStream]

    def best_stream(self) -> ResolvedStream:
        if self.audio_streams:
            return max(self.audio_streams, key=lambda stream: stream.bitrate)
        if self.video_streams:
            return max(self.video_streams, key=lambda stream: stream.bitrate)
        raise RuntimeError("No downloadable streams found")
