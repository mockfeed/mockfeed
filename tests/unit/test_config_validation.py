from __future__ import annotations

import pytest
from pydantic import ValidationError

from mockfeed.config.feed_config import (
    AudioTrack,
    FeedConfig,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def make_video(**kwargs: object) -> dict[str, object]:
    base: dict[str, object] = {
        "resolution": "1080p30",
        "codec": "h264",
        "bitrate_kbps": 5000,
    }
    base.update(kwargs)
    return base


def make_output(**kwargs: object) -> dict[str, object]:
    base: dict[str, object] = {
        "protocol": "rtmp",
        "destination": "rtmp://ingest.example.com/live/key",
    }
    base.update(kwargs)
    return base


def make_feed(**kwargs: object) -> dict[str, object]:
    base: dict[str, object] = {
        "video": make_video(),
        "output": make_output(),
    }
    base.update(kwargs)
    return base


# ---------------------------------------------------------------------------
# Valid configs
# ---------------------------------------------------------------------------


class TestValidConfigs:
    def test_minimal_valid_config(self) -> None:
        cfg = FeedConfig.model_validate(make_feed())
        assert cfg.video.resolution == "1080p30"
        assert cfg.video.codec == "h264"
        assert len(cfg.audio) == 1
        assert cfg.output.protocol == "rtmp"

    def test_container_auto_derived_rtmp(self) -> None:
        cfg = FeedConfig.model_validate(make_feed())
        assert cfg.output.container == "flv"

    def test_container_auto_derived_srt(self) -> None:
        cfg = FeedConfig.model_validate(
            make_feed(
                output=make_output(protocol="srt", destination="srt://ingest.example.com:9000")
            )
        )
        assert cfg.output.container == "mpegts"

    def test_container_auto_derived_udp(self) -> None:
        cfg = FeedConfig.model_validate(
            make_feed(output=make_output(protocol="udp", destination="udp://10.0.0.1:1234"))
        )
        assert cfg.output.container == "mpegts"

    def test_container_explicit_valid(self) -> None:
        cfg = FeedConfig.model_validate(make_feed(output=make_output(container="flv")))
        assert cfg.output.container == "flv"

    def test_all_video_resolutions(self) -> None:
        for res in ("480p30", "720p30", "720p60", "1080p30", "1080p60"):
            cfg = FeedConfig.model_validate(make_feed(video=make_video(resolution=res)))
            assert cfg.video.resolution == res

    def test_hevc_codec(self) -> None:
        cfg = FeedConfig.model_validate(make_feed(video=make_video(codec="hevc")))
        assert cfg.video.codec == "hevc"

    def test_all_video_patterns(self) -> None:
        for pattern in ("smptebars", "testsrc2", "mandelbrot", "color"):
            cfg = FeedConfig.model_validate(make_feed(video=make_video(pattern=pattern)))
            assert cfg.video.pattern == pattern

    def test_bitrate_at_minimum(self) -> None:
        cfg = FeedConfig.model_validate(make_feed(video=make_video(bitrate_kbps=500)))
        assert cfg.video.bitrate_kbps == 500

    def test_bitrate_at_maximum(self) -> None:
        cfg = FeedConfig.model_validate(make_feed(video=make_video(bitrate_kbps=20000)))
        assert cfg.video.bitrate_kbps == 20000

    def test_eight_audio_tracks(self) -> None:
        tracks = [{"codec": "aac", "language": "und"}] * 8
        output = {"protocol": "udp", "destination": "udp://127.0.0.1:5000"}
        cfg = FeedConfig.model_validate(make_feed(audio=tracks, output=output))
        assert len(cfg.audio) == 8

    def test_audio_all_sources(self) -> None:
        for source in ("sine_1khz", "silence", "pink_noise"):
            track = AudioTrack(source=source)
            assert track.source == source

    def test_audio_all_codecs(self) -> None:
        for codec in ("aac", "ac3", "mp2"):
            track = AudioTrack(codec=codec)
            assert track.codec == codec

    def test_audio_language_two_chars(self) -> None:
        track = AudioTrack(language="en")
        assert track.language == "en"

    def test_audio_language_three_chars(self) -> None:
        track = AudioTrack(language="eng")
        assert track.language == "eng"

    def test_duration_minimum(self) -> None:
        cfg = FeedConfig.model_validate(make_feed(duration_seconds=10))
        assert cfg.duration_seconds == 10

    def test_duration_maximum(self) -> None:
        cfg = FeedConfig.model_validate(make_feed(duration_seconds=86400))
        assert cfg.duration_seconds == 86400

    def test_duration_none(self) -> None:
        cfg = FeedConfig.model_validate(make_feed(duration_seconds=None))
        assert cfg.duration_seconds is None

    def test_overlay_timecode(self) -> None:
        cfg = FeedConfig.model_validate(make_feed(overlays={"timecode": True}))
        assert cfg.overlays.timecode is True

    def test_overlay_text(self) -> None:
        cfg = FeedConfig.model_validate(make_feed(overlays={"text": "QA Build 42"}))
        assert cfg.overlays.text == "QA Build 42"

    def test_rtmps_protocol(self) -> None:
        cfg = FeedConfig.model_validate(
            make_feed(
                output=make_output(
                    protocol="rtmps", destination="rtmps://ingest.example.com/live/key"
                )
            )
        )
        assert cfg.output.protocol == "rtmps"
        assert cfg.output.container == "flv"

    def test_rfc1918_192168_allowed(self) -> None:
        cfg = FeedConfig.model_validate(
            make_feed(output=make_output(protocol="udp", destination="udp://192.168.1.50:5000"))
        )
        assert cfg.output.destination == "udp://192.168.1.50:5000"

    def test_rfc1918_10_allowed(self) -> None:
        cfg = FeedConfig.model_validate(
            make_feed(output=make_output(protocol="udp", destination="udp://10.0.0.1:5000"))
        )
        assert cfg.output.destination == "udp://10.0.0.1:5000"

    def test_rfc1918_172_allowed(self) -> None:
        cfg = FeedConfig.model_validate(
            make_feed(output=make_output(protocol="udp", destination="udp://172.16.0.1:5000"))
        )
        assert cfg.output.destination == "udp://172.16.0.1:5000"

    def test_loopback_127_allowed(self) -> None:
        cfg = FeedConfig.model_validate(
            make_feed(output=make_output(destination="rtmp://127.0.0.1/live/key"))
        )
        assert cfg.output.destination == "rtmp://127.0.0.1/live/key"

    def test_destination_with_hostname(self) -> None:
        cfg = FeedConfig.model_validate(
            make_feed(output=make_output(destination="rtmp://live.twitch.tv/app/streamkey"))
        )
        assert "twitch.tv" in cfg.output.destination


# ---------------------------------------------------------------------------
# Invalid: video
# ---------------------------------------------------------------------------


class TestInvalidVideo:
    def test_invalid_resolution(self) -> None:
        with pytest.raises(ValidationError):
            FeedConfig.model_validate(make_feed(video=make_video(resolution="4K")))

    def test_invalid_codec(self) -> None:
        with pytest.raises(ValidationError):
            FeedConfig.model_validate(make_feed(video=make_video(codec="vp9")))

    def test_bitrate_too_low(self) -> None:
        with pytest.raises(ValidationError):
            FeedConfig.model_validate(make_feed(video=make_video(bitrate_kbps=499)))

    def test_bitrate_too_high(self) -> None:
        with pytest.raises(ValidationError):
            FeedConfig.model_validate(make_feed(video=make_video(bitrate_kbps=20001)))

    def test_invalid_pattern(self) -> None:
        with pytest.raises(ValidationError):
            FeedConfig.model_validate(make_feed(video=make_video(pattern="noise")))

    def test_invalid_encoder_preset(self) -> None:
        with pytest.raises(ValidationError):
            FeedConfig.model_validate(make_feed(video=make_video(preset="slow")))


# ---------------------------------------------------------------------------
# Invalid: audio
# ---------------------------------------------------------------------------


class TestInvalidAudio:
    def test_zero_audio_tracks(self) -> None:
        with pytest.raises(ValidationError):
            FeedConfig.model_validate(make_feed(audio=[]))

    def test_nine_audio_tracks(self) -> None:
        tracks = [{"codec": "aac"}] * 9
        with pytest.raises(ValidationError):
            FeedConfig.model_validate(make_feed(audio=tracks))

    def test_invalid_audio_codec(self) -> None:
        with pytest.raises(ValidationError):
            AudioTrack(codec="opus")

    def test_invalid_channels(self) -> None:
        with pytest.raises(ValidationError):
            AudioTrack(channels=4)

    def test_invalid_sample_rate(self) -> None:
        with pytest.raises(ValidationError):
            AudioTrack(sample_rate=22050)

    def test_invalid_language_too_long(self) -> None:
        with pytest.raises(ValidationError):
            AudioTrack(language="english")

    def test_invalid_language_digits(self) -> None:
        with pytest.raises(ValidationError):
            AudioTrack(language="e1g")


# ---------------------------------------------------------------------------
# Invalid: destination URL / protocol
# ---------------------------------------------------------------------------


class TestInvalidDestination:
    def test_http_scheme_rejected(self) -> None:
        with pytest.raises(ValidationError):
            FeedConfig.model_validate(
                make_feed(output=make_output(destination="http://ingest.example.com/live"))
            )

    def test_file_scheme_rejected(self) -> None:
        with pytest.raises(ValidationError):
            FeedConfig.model_validate(
                make_feed(output=make_output(destination="file:///tmp/output.ts"))
            )

    def test_pipe_scheme_rejected(self) -> None:
        with pytest.raises(ValidationError):
            FeedConfig.model_validate(make_feed(output=make_output(destination="pipe:1")))

    def test_loopback_address_allowed(self) -> None:
        # 127.x is a valid push destination for local testing (e.g. ffplay).
        cfg = FeedConfig.model_validate(
            make_feed(output=make_output(destination="rtmp://127.0.0.1/live/key"))
        )
        assert "127.0.0.1" in cfg.output.destination

    def test_loopback_non_standard_allowed(self) -> None:
        cfg = FeedConfig.model_validate(
            make_feed(output=make_output(destination="rtmp://127.0.0.2/live/key"))
        )
        assert "127.0.0.2" in cfg.output.destination

    def test_link_local_address_rejected(self) -> None:
        with pytest.raises(ValidationError):
            FeedConfig.model_validate(
                make_feed(output=make_output(protocol="udp", destination="udp://169.254.1.1:5000"))
            )

    def test_unspecified_address_rejected(self) -> None:
        with pytest.raises(ValidationError):
            FeedConfig.model_validate(
                make_feed(output=make_output(protocol="udp", destination="udp://0.0.0.0:5000"))
            )

    def test_scheme_protocol_mismatch(self) -> None:
        with pytest.raises(ValidationError):
            FeedConfig.model_validate(
                make_feed(
                    output={
                        "protocol": "rtmp",
                        "destination": "srt://ingest.example.com:9000",
                    }
                )
            )

    def test_container_protocol_mismatch_mpegts_with_rtmp(self) -> None:
        with pytest.raises(ValidationError):
            FeedConfig.model_validate(make_feed(output=make_output(container="mpegts")))

    def test_container_protocol_mismatch_flv_with_srt(self) -> None:
        with pytest.raises(ValidationError):
            FeedConfig.model_validate(
                make_feed(
                    output={
                        "protocol": "srt",
                        "destination": "srt://ingest.example.com:9000",
                        "container": "flv",
                    }
                )
            )


# ---------------------------------------------------------------------------
# Sentinel destination
# ---------------------------------------------------------------------------


class TestSentinelDestination:
    def test_replace_me_rtmp_rejected(self) -> None:
        with pytest.raises(ValidationError, match="sentinel"):
            FeedConfig.model_validate(
                make_feed(output=make_output(destination="rtmp://replace-me.example.com/live/key"))
            )

    def test_replace_me_srt_rejected(self) -> None:
        with pytest.raises(ValidationError, match="sentinel"):
            FeedConfig.model_validate(
                make_feed(
                    output=make_output(
                        protocol="srt", destination="srt://replace-me.example.com:9998"
                    )
                )
            )

    def test_replace_me_case_insensitive(self) -> None:
        with pytest.raises(ValidationError, match="sentinel"):
            FeedConfig.model_validate(
                make_feed(output=make_output(destination="rtmp://REPLACE-ME.example.com/live/key"))
            )

    def test_replace_me_subdomain_rejected(self) -> None:
        with pytest.raises(ValidationError, match="sentinel"):
            FeedConfig.model_validate(
                make_feed(
                    output=make_output(destination="rtmp://host.replace-me.example.com/live/key")
                )
            )

    def test_normal_hostname_not_affected(self) -> None:
        cfg = FeedConfig.model_validate(
            make_feed(output=make_output(destination="rtmp://ingest.example.com/live/key"))
        )
        assert cfg.output.protocol == "rtmp"


# ---------------------------------------------------------------------------
# Invalid: duration
# ---------------------------------------------------------------------------


class TestInvalidDuration:
    def test_duration_too_short(self) -> None:
        with pytest.raises(ValidationError):
            FeedConfig.model_validate(make_feed(duration_seconds=9))

    def test_duration_too_long(self) -> None:
        with pytest.raises(ValidationError):
            FeedConfig.model_validate(make_feed(duration_seconds=86401))


# ---------------------------------------------------------------------------
# Invalid: unknown fields
# ---------------------------------------------------------------------------


class TestUnknownFields:
    @pytest.mark.parametrize(
        "feed",
        [
            make_feed(duration_second=30),
            make_feed(video=make_video() | {"bframe": 0}),
            make_feed(audio=[{"lang": "eng"}]),
            make_feed(output=make_output() | {"url": "x"}),
            make_feed(overlays={"timecodes": True}),
        ],
    )
    def test_unknown_field_rejected(self, feed: dict[str, object]) -> None:
        with pytest.raises(ValidationError, match="extra_forbidden"):
            FeedConfig.model_validate(feed)


# ---------------------------------------------------------------------------
# Invalid: multiple audio tracks over FLV
# ---------------------------------------------------------------------------


class TestFlvAudioTracks:
    @pytest.mark.parametrize("protocol", ["rtmp", "rtmps"])
    def test_two_tracks_rejected(self, protocol: str) -> None:
        output = {"protocol": protocol, "destination": f"{protocol}://127.0.0.1/live/key"}
        with pytest.raises(ValidationError, match="only one audio track"):
            FeedConfig.model_validate(make_feed(audio=[{}, {}], output=output))

    @pytest.mark.parametrize("protocol", ["srt", "udp"])
    def test_two_tracks_allowed_over_mpegts(self, protocol: str) -> None:
        output = {"protocol": protocol, "destination": f"{protocol}://127.0.0.1:5000"}
        assert len(FeedConfig.model_validate(make_feed(audio=[{}, {}], output=output)).audio) == 2
