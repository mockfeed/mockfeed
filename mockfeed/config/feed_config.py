from __future__ import annotations

import re
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from mockfeed.config.validators import validate_destination_url

# Maps protocol → required container format.
_PROTOCOL_CONTAINER: dict[str, Literal["flv", "mpegts"]] = {
    "rtmp": "flv",
    "rtmps": "flv",
    "srt": "mpegts",
    "udp": "mpegts",
}

_LANGUAGE_RE = re.compile(r"^[a-z]{2,3}$")


class _StrictModel(BaseModel):
    """Rejects unknown fields so a typo in a config file is an error, not a silent default."""

    model_config = ConfigDict(extra="forbid")


class VideoConfig(_StrictModel):
    resolution: Literal["480p30", "720p30", "720p60", "1080p30", "1080p60"]
    codec: Literal["h264", "hevc"]
    bitrate_kbps: Annotated[int, Field(ge=500, le=20000)]
    pattern: Literal["smptebars", "testsrc2", "mandelbrot", "color"] = "smptebars"
    preset: Literal["ultrafast", "veryfast", "fast", "medium"] = "veryfast"
    keyframe_interval_seconds: Annotated[int, Field(ge=1, le=10)] = 2
    bframes: Annotated[int, Field(ge=0, le=16)] = 2
    pix_fmt: Literal["yuv420p", "yuv422p", "yuv444p"] = "yuv420p"


class AudioTrack(_StrictModel):
    codec: Literal["aac", "ac3", "mp2"] = "aac"
    channels: Literal[1, 2, 6] = 2
    sample_rate: Literal[44100, 48000] = 48000
    bitrate_kbps: Annotated[int, Field(ge=32, le=640)] = 128
    source: Literal["sine_1khz", "silence", "pink_noise"] = "sine_1khz"
    language: str = "und"
    profile: Literal["aac_low", "aac_he", "aac_he_v2"] | None = None

    @field_validator("language")
    @classmethod
    def validate_language(cls, v: str) -> str:
        if not _LANGUAGE_RE.match(v):
            raise ValueError(
                f"Language '{v}' must be a 2- or 3-letter ISO 639 code (e.g. 'eng', 'und')."
            )
        return v


class OverlayConfig(_StrictModel):
    timecode: bool = False
    text: str | None = None


class OutputConfig(_StrictModel):
    protocol: Literal["rtmp", "rtmps", "srt", "udp"]
    destination: str
    container: Literal["flv", "mpegts"] | None = None

    @model_validator(mode="after")
    def validate_output(self) -> Self:
        # 1. Validate destination URL (scheme whitelist + blocked IPs).
        validate_destination_url(self.destination)

        # 2. Destination URL scheme must match the declared protocol.
        from urllib.parse import urlparse

        scheme = urlparse(self.destination).scheme
        if scheme != self.protocol:
            raise ValueError(
                f"Destination URL scheme '{scheme}' does not match protocol '{self.protocol}'."
            )

        # 3. Auto-derive container from protocol, or validate explicit value.
        expected = _PROTOCOL_CONTAINER[self.protocol]
        if self.container is None:
            self.container = expected
        elif self.container != expected:
            raise ValueError(
                f"Container '{self.container}' is incompatible with protocol "
                f"'{self.protocol}' (expected '{expected}')."
            )

        return self


class FeedConfig(_StrictModel):
    video: VideoConfig
    audio: Annotated[
        list[AudioTrack],
        Field(min_length=1, max_length=8),
    ] = Field(default_factory=lambda: [AudioTrack()])
    overlays: OverlayConfig = Field(default_factory=OverlayConfig)
    output: OutputConfig
    duration_seconds: Annotated[int, Field(ge=10, le=86400)] | None = None

    @model_validator(mode="after")
    def validate_flv_audio(self) -> Self:
        if self.output.container == "flv" and len(self.audio) > 1:
            raise ValueError(
                f"{self.output.protocol.upper()} (FLV) supports only one audio track, "
                f"got {len(self.audio)}. Use SRT or UDP for multiple tracks."
            )
        return self
