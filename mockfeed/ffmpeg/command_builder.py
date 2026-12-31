from __future__ import annotations

from mockfeed.config.feed_config import AudioTrack, FeedConfig, OutputConfig, VideoConfig

# (width, height, fps)
_RESOLUTION_SPECS: dict[str, tuple[int, int, int]] = {
    "480p30": (854, 480, 30),
    "720p30": (1280, 720, 30),
    "720p60": (1280, 720, 60),
    "1080p30": (1920, 1080, 30),
    "1080p60": (1920, 1080, 60),
}

_VIDEO_CODEC: dict[str, str] = {
    "h264": "libx264",
    "hevc": "libx265",
}

_AUDIO_CODEC: dict[str, str] = {
    "aac": "aac",
    "ac3": "ac3",
    "mp2": "mp2",
}

# Maps AudioTrack.channels → lavfi channel_layout name (used by anullsrc).
_CHANNEL_LAYOUT: dict[int, str] = {
    1: "mono",
    2: "stereo",
    6: "5.1",
}


def build_command(config: FeedConfig) -> list[str]:
    args: list[str] = ["ffmpeg"]
    args += _global_args()
    args += _video_input_args(config.video)
    for track in config.audio:
        args += _audio_input_args(track)
    args += _map_args(len(config.audio))
    args += _video_encoder_args(config.video)
    args += _audio_encoder_args(config.audio)
    if config.duration_seconds is not None:
        args += ["-t", str(config.duration_seconds)]
    args += _output_args(config.output)
    return args


def _global_args() -> list[str]:
    return ["-hide_banner", "-nostats", "-progress", "pipe:2"]


def _video_input_args(video: VideoConfig) -> list[str]:
    width, height, fps = _RESOLUTION_SPECS[video.resolution]
    filter_str = f"{video.pattern}=size={width}x{height}:rate={fps}"
    # -re paces the lavfi source to real-time so the push doesn't burst ahead of the live clock.
    return ["-re", "-f", "lavfi", "-i", filter_str]


def _audio_input_args(track: AudioTrack) -> list[str]:
    if track.source == "sine_1khz":
        src = f"sine=frequency=1000:sample_rate={track.sample_rate}"
    elif track.source == "silence":
        layout = _CHANNEL_LAYOUT[track.channels]
        src = f"anullsrc=sample_rate={track.sample_rate}:channel_layout={layout}"
    else:  # pink_noise
        src = f"anoisesrc=color=pink:sample_rate={track.sample_rate}:amplitude=0.1"
    return ["-f", "lavfi", "-i", src]


def _map_args(audio_count: int) -> list[str]:
    # Input 0 is always video; inputs 1..N are audio tracks in order.
    args = ["-map", "0:v:0"]
    for i in range(audio_count):
        args += ["-map", f"{i + 1}:a:0"]
    return args


def _video_encoder_args(video: VideoConfig) -> list[str]:
    _, _, fps = _RESOLUTION_SPECS[video.resolution]
    gop = fps * video.keyframe_interval_seconds
    bufsize_kbps = video.bitrate_kbps * 2
    codec = _VIDEO_CODEC[video.codec]

    if video.codec == "h264":
        # -profile:v main keeps compatibility with MediaLive/IVS decode requirements.
        # -sc_threshold 0 disables scene-cut keyframes so GOP boundaries stay aligned
        # for ABR repackaging.
        # nal-hrd=cbr pads with filler data; without it, static patterns such as
        # smptebars compress to a small fraction of the requested bitrate.
        return [
            "-c:v",
            codec,
            "-preset",
            video.preset,
            "-profile:v",
            "main",
            "-b:v",
            f"{video.bitrate_kbps}k",
            "-maxrate",
            f"{video.bitrate_kbps}k",
            "-bufsize",
            f"{bufsize_kbps}k",
            "-g",
            str(gop),
            "-keyint_min",
            str(gop),
            "-sc_threshold",
            "0",
            "-x264-params",
            "nal-hrd=cbr",
            "-bf",
            str(video.bframes),
            "-pix_fmt",
            video.pix_fmt,
        ]
    else:  # hevc / libx265
        # strict-cbr is the x265 equivalent of nal-hrd=cbr above.
        return [
            "-c:v",
            codec,
            "-preset",
            video.preset,
            "-b:v",
            f"{video.bitrate_kbps}k",
            "-maxrate",
            f"{video.bitrate_kbps}k",
            "-bufsize",
            f"{bufsize_kbps}k",
            "-g",
            str(gop),
            "-keyint_min",
            str(gop),
            "-x265-params",
            "scenecut=0:hrd=1:strict-cbr=1",
            "-bf",
            str(video.bframes),
            "-pix_fmt",
            video.pix_fmt,
        ]


def _audio_encoder_args(tracks: list[AudioTrack]) -> list[str]:
    args: list[str] = []
    for i, track in enumerate(tracks):
        codec = _AUDIO_CODEC[track.codec]
        # Use a:N stream specifiers so each flag targets the correct output audio stream
        # rather than the Nth output stream overall (which would be video for N=0).
        args += [f"-c:a:{i}", codec]
        if track.profile is not None:
            args += [f"-profile:a:{i}", track.profile]
        args += [
            f"-b:a:{i}",
            f"{track.bitrate_kbps}k",
            f"-ac:a:{i}",
            str(track.channels),
            f"-ar:a:{i}",
            str(track.sample_rate),
            f"-metadata:s:a:{i}",
            f"language={track.language}",
        ]
    return args


def _output_args(output: OutputConfig) -> list[str]:
    assert output.container is not None  # always set by OutputConfig validator
    return ["-f", output.container, output.destination]
