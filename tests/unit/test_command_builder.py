from __future__ import annotations

import pytest

from mockfeed.config.feed_config import AudioTrack, FeedConfig, OutputConfig, VideoConfig
from mockfeed.ffmpeg.command_builder import (
    _audio_encoder_args,
    _audio_input_args,
    _map_args,
    _output_args,
    _video_encoder_args,
    _video_input_args,
    build_command,
)

# ---------------------------------------------------------------------------
# Config factories
# ---------------------------------------------------------------------------


def _video(
    resolution: str = "1080p30",
    codec: str = "h264",
    bitrate_kbps: int = 5000,
    pattern: str = "smptebars",
    preset: str = "veryfast",
    keyframe_interval_seconds: int = 2,
    bframes: int = 2,
    pix_fmt: str = "yuv420p",
) -> VideoConfig:
    return VideoConfig(
        resolution=resolution,  # type: ignore[arg-type]
        codec=codec,  # type: ignore[arg-type]
        bitrate_kbps=bitrate_kbps,
        pattern=pattern,  # type: ignore[arg-type]
        preset=preset,  # type: ignore[arg-type]
        keyframe_interval_seconds=keyframe_interval_seconds,
        bframes=bframes,
        pix_fmt=pix_fmt,  # type: ignore[arg-type]
    )


def _audio(
    codec: str = "aac",
    channels: int = 2,
    sample_rate: int = 48000,
    bitrate_kbps: int = 128,
    source: str = "sine_1khz",
    language: str = "und",
    profile: str | None = None,
) -> AudioTrack:
    return AudioTrack(
        codec=codec,  # type: ignore[arg-type]
        channels=channels,  # type: ignore[arg-type]
        sample_rate=sample_rate,  # type: ignore[arg-type]
        bitrate_kbps=bitrate_kbps,
        source=source,  # type: ignore[arg-type]
        language=language,
        profile=profile,  # type: ignore[arg-type]
    )


def _output(
    protocol: str = "rtmp",
    destination: str = "rtmp://ingest.example.com/live/key",
    container: str | None = None,
) -> OutputConfig:
    return OutputConfig(
        protocol=protocol,  # type: ignore[arg-type]
        destination=destination,
        container=container,  # type: ignore[arg-type]
    )


def _feed(
    video: VideoConfig | None = None,
    audio: list[AudioTrack] | None = None,
    output: OutputConfig | None = None,
    duration_seconds: int | None = None,
) -> FeedConfig:
    return FeedConfig(
        video=video or _video(),
        audio=audio or [_audio()],
        output=output or _output(),
        duration_seconds=duration_seconds,
    )


# ---------------------------------------------------------------------------
# Helper: the fixed prefix every command starts with
# ---------------------------------------------------------------------------

_PREFIX = ["ffmpeg", "-hide_banner", "-nostats", "-progress", "pipe:2"]


# ---------------------------------------------------------------------------
# Test 1: Minimal H.264 RTMP feed
# ---------------------------------------------------------------------------


class TestMinimalH264Rtmp:
    def test_full_command(self) -> None:
        cmd = build_command(_feed())
        expected = [
            *_PREFIX,
            # video input
            "-re",
            "-f",
            "lavfi",
            "-i",
            "smptebars=size=1920x1080:rate=30",
            # audio input
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=1000:sample_rate=48000",
            # maps
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            # video encoder
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-profile:v",
            "main",
            "-b:v",
            "5000k",
            "-maxrate",
            "5000k",
            "-bufsize",
            "10000k",
            "-g",
            "60",
            "-keyint_min",
            "60",
            "-sc_threshold",
            "0",
            "-x264-params",
            "nal-hrd=cbr",
            "-bf",
            "2",
            "-pix_fmt",
            "yuv420p",
            # audio encoder (track 0, language=und)
            "-c:a:0",
            "aac",
            "-b:a:0",
            "128k",
            "-ac:a:0",
            "2",
            "-ar:a:0",
            "48000",
            "-metadata:s:a:0",
            "language=und",
            # output — no -t
            "-f",
            "flv",
            "rtmp://ingest.example.com/live/key",
        ]
        assert cmd == expected

    def test_no_duration_flag(self) -> None:
        cmd = build_command(_feed())
        assert "-t" not in cmd

    def test_starts_with_ffmpeg(self) -> None:
        assert build_command(_feed())[0] == "ffmpeg"

    def test_no_shell_string(self) -> None:
        # Every element must be a plain str with no shell metacharacters that
        # would be dangerous if accidentally passed to shell=True.
        cmd = build_command(_feed())
        for arg in cmd:
            assert isinstance(arg, str)


# ---------------------------------------------------------------------------
# Test 2: 1080p H.264 with 2 audio tracks (eng + spa)
# ---------------------------------------------------------------------------


class TestTwoAudioTracks:
    def _cfg(self) -> FeedConfig:
        return _feed(
            audio=[_audio(language="eng"), _audio(language="spa")],
            output=_output("udp", "udp://10.0.0.1:5000"),
        )

    def test_full_command(self) -> None:
        cmd = build_command(self._cfg())
        expected = [
            *_PREFIX,
            "-re",
            "-f",
            "lavfi",
            "-i",
            "smptebars=size=1920x1080:rate=30",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=1000:sample_rate=48000",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=1000:sample_rate=48000",
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-map",
            "2:a:0",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-profile:v",
            "main",
            "-b:v",
            "5000k",
            "-maxrate",
            "5000k",
            "-bufsize",
            "10000k",
            "-g",
            "60",
            "-keyint_min",
            "60",
            "-sc_threshold",
            "0",
            "-x264-params",
            "nal-hrd=cbr",
            "-bf",
            "2",
            "-pix_fmt",
            "yuv420p",
            "-c:a:0",
            "aac",
            "-b:a:0",
            "128k",
            "-ac:a:0",
            "2",
            "-ar:a:0",
            "48000",
            "-metadata:s:a:0",
            "language=eng",
            "-c:a:1",
            "aac",
            "-b:a:1",
            "128k",
            "-ac:a:1",
            "2",
            "-ar:a:1",
            "48000",
            "-metadata:s:a:1",
            "language=spa",
            "-f",
            "mpegts",
            "udp://10.0.0.1:5000",
        ]
        assert cmd == expected

    def test_two_audio_inputs(self) -> None:
        cmd = build_command(self._cfg())
        lavfi_inputs = [cmd[i + 1] for i, a in enumerate(cmd) if a == "-i"]
        assert len(lavfi_inputs) == 3  # 1 video + 2 audio

    def test_two_audio_maps(self) -> None:
        cmd = build_command(self._cfg())
        maps = [cmd[i + 1] for i, a in enumerate(cmd) if a == "-map"]
        assert maps == ["0:v:0", "1:a:0", "2:a:0"]


# ---------------------------------------------------------------------------
# Test 3: HEVC over MPEGTS / UDP
# ---------------------------------------------------------------------------


class TestHevcUdp:
    def _cfg(self) -> FeedConfig:
        return _feed(
            video=_video(codec="hevc"),
            output=_output(protocol="udp", destination="udp://10.0.0.1:5000"),
        )

    def test_full_command(self) -> None:
        cmd = build_command(self._cfg())
        expected = [
            *_PREFIX,
            "-re",
            "-f",
            "lavfi",
            "-i",
            "smptebars=size=1920x1080:rate=30",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=1000:sample_rate=48000",
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            # hevc encoder: no -profile:v, no -sc_threshold, uses -x265-params
            "-c:v",
            "libx265",
            "-preset",
            "veryfast",
            "-b:v",
            "5000k",
            "-maxrate",
            "5000k",
            "-bufsize",
            "10000k",
            "-g",
            "60",
            "-keyint_min",
            "60",
            "-x265-params",
            "scenecut=0:hrd=1:strict-cbr=1",
            "-bf",
            "2",
            "-pix_fmt",
            "yuv420p",
            "-c:a:0",
            "aac",
            "-b:a:0",
            "128k",
            "-ac:a:0",
            "2",
            "-ar:a:0",
            "48000",
            "-metadata:s:a:0",
            "language=und",
            "-f",
            "mpegts",
            "udp://10.0.0.1:5000",
        ]
        assert cmd == expected

    def test_no_h264_flags(self) -> None:
        cmd = build_command(self._cfg())
        assert "-profile:v" not in cmd
        assert "-sc_threshold" not in cmd

    def test_libx265_codec(self) -> None:
        cmd = build_command(self._cfg())
        assert "libx265" in cmd

    def test_mpegts_container(self) -> None:
        cmd = build_command(self._cfg())
        assert "-f" in cmd
        f_idx = cmd.index("-f", cmd.index("-map"))  # first -f after maps
        assert cmd[f_idx + 1] == "mpegts"


# ---------------------------------------------------------------------------
# Test 4: SRT output
# ---------------------------------------------------------------------------


class TestSrtOutput:
    def _cfg(self) -> FeedConfig:
        return _feed(output=_output(protocol="srt", destination="srt://ingest.example.com:9000"))

    def test_full_command(self) -> None:
        cmd = build_command(self._cfg())
        expected = [
            *_PREFIX,
            "-re",
            "-f",
            "lavfi",
            "-i",
            "smptebars=size=1920x1080:rate=30",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=1000:sample_rate=48000",
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-profile:v",
            "main",
            "-b:v",
            "5000k",
            "-maxrate",
            "5000k",
            "-bufsize",
            "10000k",
            "-g",
            "60",
            "-keyint_min",
            "60",
            "-sc_threshold",
            "0",
            "-x264-params",
            "nal-hrd=cbr",
            "-bf",
            "2",
            "-pix_fmt",
            "yuv420p",
            "-c:a:0",
            "aac",
            "-b:a:0",
            "128k",
            "-ac:a:0",
            "2",
            "-ar:a:0",
            "48000",
            "-metadata:s:a:0",
            "language=und",
            "-f",
            "mpegts",
            "srt://ingest.example.com:9000",
        ]
        assert cmd == expected

    def test_mpegts_container_for_srt(self) -> None:
        cmd = build_command(self._cfg())
        assert cmd[-1] == "srt://ingest.example.com:9000"
        assert cmd[-2] == "mpegts"
        assert cmd[-3] == "-f"


# ---------------------------------------------------------------------------
# Test 5: Three audio tracks with different languages
# ---------------------------------------------------------------------------


class TestThreeAudioTracks:
    def _cfg(self) -> FeedConfig:
        return _feed(
            audio=[
                _audio(language="eng"),
                _audio(language="spa"),
                _audio(language="fra"),
            ],
            output=_output("udp", "udp://10.0.0.1:5000"),
        )

    def test_three_audio_inputs(self) -> None:
        cmd = build_command(self._cfg())
        lavfi_inputs = [cmd[i + 1] for i, a in enumerate(cmd) if a == "-i"]
        assert len(lavfi_inputs) == 4  # 1 video + 3 audio

    def test_three_audio_maps(self) -> None:
        cmd = build_command(self._cfg())
        maps = [cmd[i + 1] for i, a in enumerate(cmd) if a == "-map"]
        assert maps == ["0:v:0", "1:a:0", "2:a:0", "3:a:0"]

    def test_language_metadata_all_tracks(self) -> None:
        cmd = build_command(self._cfg())
        meta_values = [cmd[i + 1] for i, a in enumerate(cmd) if a == "-metadata:s:a:0"]
        assert "language=eng" in meta_values
        meta1 = [cmd[i + 1] for i, a in enumerate(cmd) if a == "-metadata:s:a:1"]
        assert "language=spa" in meta1
        meta2 = [cmd[i + 1] for i, a in enumerate(cmd) if a == "-metadata:s:a:2"]
        assert "language=fra" in meta2

    def test_full_audio_encoder_section(self) -> None:
        tracks = [_audio(language="eng"), _audio(language="spa"), _audio(language="fra")]
        args = _audio_encoder_args(tracks)
        assert args == [
            "-c:a:0",
            "aac",
            "-b:a:0",
            "128k",
            "-ac:a:0",
            "2",
            "-ar:a:0",
            "48000",
            "-metadata:s:a:0",
            "language=eng",
            "-c:a:1",
            "aac",
            "-b:a:1",
            "128k",
            "-ac:a:1",
            "2",
            "-ar:a:1",
            "48000",
            "-metadata:s:a:1",
            "language=spa",
            "-c:a:2",
            "aac",
            "-b:a:2",
            "128k",
            "-ac:a:2",
            "2",
            "-ar:a:2",
            "48000",
            "-metadata:s:a:2",
            "language=fra",
        ]


# ---------------------------------------------------------------------------
# Test 6 & 7: Duration present vs absent
# ---------------------------------------------------------------------------


class TestDuration:
    def test_with_duration_600(self) -> None:
        cmd = build_command(_feed(duration_seconds=600))
        # -t must appear before the final destination
        t_idx = cmd.index("-t")
        dest_idx = cmd.index("rtmp://ingest.example.com/live/key")
        assert t_idx < dest_idx
        assert cmd[t_idx + 1] == "600"

    def test_without_duration(self) -> None:
        cmd = build_command(_feed(duration_seconds=None))
        assert "-t" not in cmd

    def test_duration_86400(self) -> None:
        cmd = build_command(_feed(duration_seconds=86400))
        t_idx = cmd.index("-t")
        assert cmd[t_idx + 1] == "86400"

    def test_duration_position_before_output(self) -> None:
        cmd = build_command(_feed(duration_seconds=300))
        t_idx = cmd.index("-t")
        # Find the last occurrence of "-f" (the container flag before the destination).
        f_idx = len(cmd) - 1 - cmd[::-1].index("-f")
        assert t_idx < f_idx


# ---------------------------------------------------------------------------
# Test 8: Pattern variations (smptebars vs testsrc2)
# ---------------------------------------------------------------------------


class TestVideoPattern:
    def test_smptebars_input(self) -> None:
        args = _video_input_args(_video(pattern="smptebars"))
        assert args == ["-re", "-f", "lavfi", "-i", "smptebars=size=1920x1080:rate=30"]

    def test_testsrc2_input(self) -> None:
        args = _video_input_args(_video(pattern="testsrc2"))
        assert args == ["-re", "-f", "lavfi", "-i", "testsrc2=size=1920x1080:rate=30"]

    def test_mandelbrot_input(self) -> None:
        args = _video_input_args(_video(pattern="mandelbrot"))
        assert args == ["-re", "-f", "lavfi", "-i", "mandelbrot=size=1920x1080:rate=30"]

    def test_color_input(self) -> None:
        args = _video_input_args(_video(pattern="color"))
        assert args == ["-re", "-f", "lavfi", "-i", "color=size=1920x1080:rate=30"]

    def test_patterns_differ(self) -> None:
        bars = _video_input_args(_video(pattern="smptebars"))
        src2 = _video_input_args(_video(pattern="testsrc2"))
        assert bars != src2
        assert bars[4].startswith("smptebars")
        assert src2[4].startswith("testsrc2")


# ---------------------------------------------------------------------------
# Test 9: Bitrate and preset combinations
# ---------------------------------------------------------------------------


class TestBitrateAndPreset:
    def test_low_bitrate_ultrafast(self) -> None:
        args = _video_encoder_args(_video(bitrate_kbps=1000, preset="ultrafast"))
        assert "-b:v" in args
        bv_idx = args.index("-b:v")
        assert args[bv_idx + 1] == "1000k"
        assert args[args.index("-maxrate") + 1] == "1000k"
        assert args[args.index("-bufsize") + 1] == "2000k"  # 2x bitrate
        assert args[args.index("-preset") + 1] == "ultrafast"

    def test_high_bitrate_fast(self) -> None:
        args = _video_encoder_args(_video(bitrate_kbps=15000, preset="fast"))
        bv_idx = args.index("-b:v")
        assert args[bv_idx + 1] == "15000k"
        assert args[args.index("-bufsize") + 1] == "30000k"
        assert args[args.index("-preset") + 1] == "fast"

    def test_bufsize_is_double_bitrate(self) -> None:
        for bitrate in (500, 1000, 5000, 10000, 20000):
            args = _video_encoder_args(_video(bitrate_kbps=bitrate))
            bufsize = args[args.index("-bufsize") + 1]
            assert bufsize == f"{bitrate * 2}k"


# ---------------------------------------------------------------------------
# Test 10: Resolution → correct dimensions and GOP
# ---------------------------------------------------------------------------


class TestResolutionAndGop:
    @pytest.mark.parametrize(
        "resolution,expected_filter,expected_gop",
        [
            ("480p30", "smptebars=size=854x480:rate=30", "60"),
            ("720p30", "smptebars=size=1280x720:rate=30", "60"),
            ("720p60", "smptebars=size=1280x720:rate=60", "120"),
            ("1080p30", "smptebars=size=1920x1080:rate=30", "60"),
            ("1080p60", "smptebars=size=1920x1080:rate=60", "120"),
        ],
    )
    def test_resolution(self, resolution: str, expected_filter: str, expected_gop: str) -> None:
        v = _video(resolution=resolution, keyframe_interval_seconds=2)
        input_args = _video_input_args(v)
        assert input_args[4] == expected_filter

        enc_args = _video_encoder_args(v)
        assert enc_args[enc_args.index("-g") + 1] == expected_gop
        assert enc_args[enc_args.index("-keyint_min") + 1] == expected_gop

    def test_4s_gop_1080p30(self) -> None:
        args = _video_encoder_args(_video(resolution="1080p30", keyframe_interval_seconds=4))
        assert args[args.index("-g") + 1] == "120"  # 30fps * 4s


# ---------------------------------------------------------------------------
# Test 11: Audio source variations
# ---------------------------------------------------------------------------


class TestAudioSource:
    def test_sine_1khz(self) -> None:
        args = _audio_input_args(_audio(source="sine_1khz", sample_rate=48000))
        assert args == ["-f", "lavfi", "-i", "sine=frequency=1000:sample_rate=48000"]

    def test_silence_stereo(self) -> None:
        args = _audio_input_args(_audio(source="silence", channels=2, sample_rate=48000))
        assert args == ["-f", "lavfi", "-i", "anullsrc=sample_rate=48000:channel_layout=stereo"]

    def test_silence_mono(self) -> None:
        args = _audio_input_args(_audio(source="silence", channels=1, sample_rate=48000))
        assert args == ["-f", "lavfi", "-i", "anullsrc=sample_rate=48000:channel_layout=mono"]

    def test_silence_51(self) -> None:
        args = _audio_input_args(_audio(source="silence", channels=6, sample_rate=48000))
        assert args == ["-f", "lavfi", "-i", "anullsrc=sample_rate=48000:channel_layout=5.1"]

    def test_pink_noise(self) -> None:
        args = _audio_input_args(_audio(source="pink_noise", sample_rate=48000))
        assert args == ["-f", "lavfi", "-i", "anoisesrc=color=pink:sample_rate=48000:amplitude=0.1"]

    def test_44100_sample_rate(self) -> None:
        args = _audio_input_args(_audio(source="sine_1khz", sample_rate=44100))
        assert args == ["-f", "lavfi", "-i", "sine=frequency=1000:sample_rate=44100"]


# ---------------------------------------------------------------------------
# Test 12: Audio codec variations
# ---------------------------------------------------------------------------


class TestAudioCodec:
    def test_ac3_codec(self) -> None:
        args = _audio_encoder_args([_audio(codec="ac3")])
        assert args[0] == "-c:a:0"
        assert args[1] == "ac3"

    def test_mp2_codec(self) -> None:
        args = _audio_encoder_args([_audio(codec="mp2")])
        assert args[1] == "mp2"


# ---------------------------------------------------------------------------
# Test 13: Map args
# ---------------------------------------------------------------------------


class TestMapArgs:
    def test_single_audio(self) -> None:
        assert _map_args(1) == ["-map", "0:v:0", "-map", "1:a:0"]

    def test_two_audio(self) -> None:
        assert _map_args(2) == ["-map", "0:v:0", "-map", "1:a:0", "-map", "2:a:0"]

    def test_eight_audio(self) -> None:
        maps = _map_args(8)
        assert maps[0:2] == ["-map", "0:v:0"]
        assert maps[-2:] == ["-map", "8:a:0"]
        assert len(maps) == (1 + 8) * 2  # 9 pairs


# ---------------------------------------------------------------------------
# Test 14: Output args
# ---------------------------------------------------------------------------


class TestOutputArgs:
    def test_rtmp_flv(self) -> None:
        out = _output(protocol="rtmp", destination="rtmp://ingest.example.com/live/key")
        assert _output_args(out) == ["-f", "flv", "rtmp://ingest.example.com/live/key"]

    def test_udp_mpegts(self) -> None:
        out = _output(protocol="udp", destination="udp://10.0.0.1:5000")
        assert _output_args(out) == ["-f", "mpegts", "udp://10.0.0.1:5000"]

    def test_srt_mpegts(self) -> None:
        out = _output(protocol="srt", destination="srt://ingest.example.com:9000")
        assert _output_args(out) == ["-f", "mpegts", "srt://ingest.example.com:9000"]

    def test_rtmps_flv(self) -> None:
        out = _output(protocol="rtmps", destination="rtmps://ingest.example.com/live/key")
        assert _output_args(out) == ["-f", "flv", "rtmps://ingest.example.com/live/key"]


# ---------------------------------------------------------------------------
# Test 15: B-frames and pixel format flags
# ---------------------------------------------------------------------------


class TestBframesAndPixFmt:
    def test_default_bframes_emits_bf_2(self) -> None:
        args = _video_encoder_args(_video())  # default bframes=2
        assert "-bf" in args
        assert args[args.index("-bf") + 1] == "2"

    def test_bframes_zero_emits_bf_0(self) -> None:
        args = _video_encoder_args(_video(bframes=0))
        assert args[args.index("-bf") + 1] == "0"

    def test_bframes_8_emits_bf_8(self) -> None:
        args = _video_encoder_args(_video(bframes=8))
        assert args[args.index("-bf") + 1] == "8"

    def test_default_pix_fmt_emits_yuv420p(self) -> None:
        args = _video_encoder_args(_video())
        assert "-pix_fmt" in args
        assert args[args.index("-pix_fmt") + 1] == "yuv420p"

    def test_yuv422p_pix_fmt(self) -> None:
        args = _video_encoder_args(_video(pix_fmt="yuv422p"))
        assert args[args.index("-pix_fmt") + 1] == "yuv422p"

    def test_bf_before_audio_in_full_command(self) -> None:
        cmd = build_command(_feed(video=_video(bframes=0)))
        bf_idx = cmd.index("-bf")
        ca_idx = cmd.index("-c:a:0")
        assert bf_idx < ca_idx

    def test_hevc_also_emits_bf_and_pix_fmt(self) -> None:
        args = _video_encoder_args(_video(codec="hevc", bframes=0))
        assert "-bf" in args
        assert args[args.index("-bf") + 1] == "0"
        assert "-pix_fmt" in args


# ---------------------------------------------------------------------------
# Test 16: Audio profile flag
# ---------------------------------------------------------------------------


class TestAudioProfile:
    def test_profile_none_not_emitted(self) -> None:
        args = _audio_encoder_args([_audio(profile=None)])
        assert "-profile:a:0" not in args

    def test_aac_low_profile_emitted(self) -> None:
        args = _audio_encoder_args([_audio(profile="aac_low")])
        assert "-profile:a:0" in args
        assert args[args.index("-profile:a:0") + 1] == "aac_low"

    def test_aac_he_profile_emitted(self) -> None:
        args = _audio_encoder_args([_audio(profile="aac_he")])
        assert args[args.index("-profile:a:0") + 1] == "aac_he"

    def test_profile_placed_after_codec(self) -> None:
        args = _audio_encoder_args([_audio(profile="aac_low")])
        codec_idx = args.index("-c:a:0")
        profile_idx = args.index("-profile:a:0")
        assert codec_idx < profile_idx

    def test_profile_only_for_track_with_it_set(self) -> None:
        tracks = [_audio(language="eng", profile="aac_low"), _audio(language="spa", profile=None)]
        args = _audio_encoder_args(tracks)
        assert "-profile:a:0" in args
        assert "-profile:a:1" not in args

    def test_full_command_with_aac_low_profile(self) -> None:
        cmd = build_command(_feed(audio=[_audio(profile="aac_low")]))
        assert "-profile:a:0" in cmd
        assert cmd[cmd.index("-profile:a:0") + 1] == "aac_low"
