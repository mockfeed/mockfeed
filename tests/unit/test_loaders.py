from __future__ import annotations

from pathlib import Path

import pytest

from mockfeed.config.feed_config import AudioTrack, FeedConfig, OutputConfig, VideoConfig
from mockfeed.config.loaders import ConfigLoadError, load_config_from_file, merge_cli_overrides

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_VALID_UDP_YAML = """\
video:
  resolution: 720p30
  codec: h264
  bitrate_kbps: 2500

audio:
  - codec: aac
    channels: 2
    sample_rate: 48000
    bitrate_kbps: 128
    language: und

output:
  protocol: udp
  destination: udp://127.0.0.1:5000

duration_seconds: 30
"""

_VALID_RTMP_YAML = """\
video:
  resolution: 1080p30
  codec: h264
  bitrate_kbps: 5000

audio:
  - codec: aac
    channels: 2
    sample_rate: 48000
    bitrate_kbps: 128
    language: eng

output:
  protocol: rtmp
  destination: rtmp://placeholder.example.com/live/key
"""


def _write(tmp_path: Path, name: str, content: str) -> Path:
    p = tmp_path / name
    p.write_text(content)
    return p


@pytest.fixture
def udp_config_file(tmp_path: Path) -> Path:
    return _write(tmp_path, "udp.yaml", _VALID_UDP_YAML)


@pytest.fixture
def base_config() -> FeedConfig:
    return FeedConfig(
        video=VideoConfig(resolution="1080p30", codec="h264", bitrate_kbps=5000),
        audio=[AudioTrack()],
        output=OutputConfig(protocol="udp", destination="udp://127.0.0.1:5000"),
        duration_seconds=600,
    )


# ---------------------------------------------------------------------------
# load_config_from_file — valid inputs
# ---------------------------------------------------------------------------


class TestLoadConfigFromFileValid:
    def test_returns_feed_config(self, udp_config_file: Path) -> None:
        config = load_config_from_file(udp_config_file)
        assert isinstance(config, FeedConfig)

    def test_resolution(self, udp_config_file: Path) -> None:
        assert load_config_from_file(udp_config_file).video.resolution == "720p30"

    def test_codec(self, udp_config_file: Path) -> None:
        assert load_config_from_file(udp_config_file).video.codec == "h264"

    def test_bitrate(self, udp_config_file: Path) -> None:
        assert load_config_from_file(udp_config_file).video.bitrate_kbps == 2500

    def test_audio_count(self, udp_config_file: Path) -> None:
        assert len(load_config_from_file(udp_config_file).audio) == 1

    def test_audio_language(self, udp_config_file: Path) -> None:
        assert load_config_from_file(udp_config_file).audio[0].language == "und"

    def test_destination(self, udp_config_file: Path) -> None:
        assert load_config_from_file(udp_config_file).output.destination == "udp://127.0.0.1:5000"

    def test_protocol(self, udp_config_file: Path) -> None:
        assert load_config_from_file(udp_config_file).output.protocol == "udp"

    def test_container_derived(self, udp_config_file: Path) -> None:
        assert load_config_from_file(udp_config_file).output.container == "mpegts"

    def test_duration(self, udp_config_file: Path) -> None:
        assert load_config_from_file(udp_config_file).duration_seconds == 30

    def test_no_duration_is_none(self, tmp_path: Path) -> None:
        p = _write(tmp_path, "rtmp.yaml", _VALID_RTMP_YAML)
        assert load_config_from_file(p).duration_seconds is None

    def test_audio_defaults_filled_in(self, udp_config_file: Path) -> None:
        config = load_config_from_file(udp_config_file)
        assert config.audio[0].codec == "aac"
        assert config.audio[0].channels == 2


# ---------------------------------------------------------------------------
# load_config_from_file — error cases
# ---------------------------------------------------------------------------


class TestLoadConfigFromFileErrors:
    def test_missing_file(self, tmp_path: Path) -> None:
        with pytest.raises(ConfigLoadError, match="not found"):
            load_config_from_file(tmp_path / "nonexistent.yaml")

    def test_malformed_yaml(self, tmp_path: Path) -> None:
        p = _write(tmp_path, "bad.yaml", "video: [\n  unclosed:\n  bad")
        with pytest.raises(ConfigLoadError, match="YAML"):
            load_config_from_file(p)

    def test_non_mapping_yaml(self, tmp_path: Path) -> None:
        p = _write(tmp_path, "list.yaml", "- item1\n- item2\n")
        with pytest.raises(ConfigLoadError):
            load_config_from_file(p)

    def test_invalid_resolution(self, tmp_path: Path) -> None:
        bad = _VALID_UDP_YAML.replace("resolution: 720p30", "resolution: 4K")
        p = _write(tmp_path, "bad_res.yaml", bad)
        with pytest.raises(ConfigLoadError, match="resolution"):
            load_config_from_file(p)

    def test_invalid_protocol(self, tmp_path: Path) -> None:
        bad = _VALID_UDP_YAML.replace("protocol: udp", "protocol: ftp")
        p = _write(tmp_path, "bad_proto.yaml", bad)
        with pytest.raises(ConfigLoadError):
            load_config_from_file(p)

    def test_scheme_protocol_mismatch(self, tmp_path: Path) -> None:
        bad = _VALID_UDP_YAML.replace(
            "destination: udp://127.0.0.1:5000",
            "destination: rtmp://127.0.0.1:1935/live/key",
        )
        p = _write(tmp_path, "mismatch.yaml", bad)
        with pytest.raises(ConfigLoadError):
            load_config_from_file(p)

    def test_bitrate_out_of_range(self, tmp_path: Path) -> None:
        bad = _VALID_UDP_YAML.replace("bitrate_kbps: 2500", "bitrate_kbps: 100")
        p = _write(tmp_path, "bad_bitrate.yaml", bad)
        with pytest.raises(ConfigLoadError, match="bitrate"):
            load_config_from_file(p)

    def test_missing_required_field(self, tmp_path: Path) -> None:
        # No output section at all
        no_output = "video:\n  resolution: 720p30\n  codec: h264\n  bitrate_kbps: 2500\n"
        p = _write(tmp_path, "no_output.yaml", no_output)
        with pytest.raises(ConfigLoadError):
            load_config_from_file(p)

    def test_error_message_contains_field_name(self, tmp_path: Path) -> None:
        bad = _VALID_UDP_YAML.replace("resolution: 720p30", "resolution: BADVAL")
        p = _write(tmp_path, "bad.yaml", bad)
        with pytest.raises(ConfigLoadError, match="resolution"):
            load_config_from_file(p)


# ---------------------------------------------------------------------------
# merge_cli_overrides
# ---------------------------------------------------------------------------


class TestMergeCliOverridesNoOp:
    def test_empty_dict_returns_equivalent_config(self, base_config: FeedConfig) -> None:
        result = merge_cli_overrides(base_config, {})
        assert result.video.resolution == base_config.video.resolution
        assert result.output.destination == base_config.output.destination

    def test_no_overrides_preserves_all_fields(self, base_config: FeedConfig) -> None:
        result = merge_cli_overrides(base_config, {})
        assert result.video.resolution == base_config.video.resolution
        assert result.video.bitrate_kbps == base_config.video.bitrate_kbps
        assert result.duration_seconds == base_config.duration_seconds


class TestMergeCliOverridesVideo:
    def test_resolution_override(self, base_config: FeedConfig) -> None:
        result = merge_cli_overrides(base_config, {"resolution": "720p30"})
        assert result.video.resolution == "720p30"

    def test_resolution_leaves_codec_intact(self, base_config: FeedConfig) -> None:
        result = merge_cli_overrides(base_config, {"resolution": "720p30"})
        assert result.video.codec == base_config.video.codec

    def test_codec_override(self, base_config: FeedConfig) -> None:
        result = merge_cli_overrides(base_config, {"codec": "hevc"})
        assert result.video.codec == "hevc"

    def test_bitrate_override(self, base_config: FeedConfig) -> None:
        result = merge_cli_overrides(base_config, {"bitrate_kbps": 1000})
        assert result.video.bitrate_kbps == 1000

    def test_multiple_video_overrides(self, base_config: FeedConfig) -> None:
        result = merge_cli_overrides(base_config, {"resolution": "480p30", "bitrate_kbps": 1500})
        assert result.video.resolution == "480p30"
        assert result.video.bitrate_kbps == 1500


class TestMergeCliOverridesAudio:
    def test_audio_track_count_increases_list(self, base_config: FeedConfig) -> None:
        result = merge_cli_overrides(base_config, {"audio_track_count": 3})
        assert len(result.audio) == 3

    def test_audio_track_count_decreases_list(self, base_config: FeedConfig) -> None:
        multi = base_config.model_copy(update={"audio": [AudioTrack(), AudioTrack()]})
        result = merge_cli_overrides(multi, {"audio_track_count": 1})
        assert len(result.audio) == 1

    def test_audio_override_repeats_configured_track(self, base_config: FeedConfig) -> None:
        result = merge_cli_overrides(base_config, {"audio_track_count": 2})
        assert result.audio[0].codec == "aac"
        assert result.audio[1].channels == 2


class TestMergeCliOverridesDestination:
    def test_destination_override(self, base_config: FeedConfig) -> None:
        new_dest = "udp://192.168.1.100:5000"
        result = merge_cli_overrides(base_config, {"destination": new_dest})
        assert result.output.destination == new_dest

    def test_destination_updates_protocol(self, base_config: FeedConfig) -> None:
        result = merge_cli_overrides(
            base_config, {"destination": "rtmp://server.example.com/live/key"}
        )
        assert result.output.protocol == "rtmp"

    def test_destination_updates_container(self, base_config: FeedConfig) -> None:
        # Base is UDP (mpegts); override to RTMP should yield flv
        result = merge_cli_overrides(
            base_config, {"destination": "rtmp://server.example.com/live/key"}
        )
        assert result.output.container == "flv"

    def test_other_fields_unchanged_on_destination_override(self, base_config: FeedConfig) -> None:
        result = merge_cli_overrides(base_config, {"destination": "udp://10.0.0.1:5000"})
        assert result.video.resolution == base_config.video.resolution
        assert result.video.bitrate_kbps == base_config.video.bitrate_kbps


class TestMergeCliOverridesDuration:
    def test_duration_override(self, base_config: FeedConfig) -> None:
        result = merge_cli_overrides(base_config, {"duration_seconds": 3600})
        assert result.duration_seconds == 3600

    def test_duration_zero_means_none(self, base_config: FeedConfig) -> None:
        # Callers pass duration_seconds=None to mean "until stopped"
        result = merge_cli_overrides(base_config, {"duration_seconds": None})
        assert result.duration_seconds is None


class TestMergeCliOverridesPartial:
    def test_partial_override_leaves_rest_intact(self, base_config: FeedConfig) -> None:
        result = merge_cli_overrides(base_config, {"bitrate_kbps": 1000})
        assert result.video.resolution == base_config.video.resolution
        assert result.video.codec == base_config.video.codec
        assert result.output.destination == base_config.output.destination
        assert result.duration_seconds == base_config.duration_seconds
        assert len(result.audio) == len(base_config.audio)


# ---------------------------------------------------------------------------
# Regressions
# ---------------------------------------------------------------------------


class TestMergeCliOverridesValidation:
    @pytest.mark.parametrize(
        "overrides",
        [
            {"duration_seconds": -5},
            {"duration_seconds": 9},
            {"duration_seconds": 86401},
            {"audio_track_count": -1},
            {"audio_track_count": 0},
            {"audio_track_count": 9},
            {"bitrate_kbps": 0},
        ],
    )
    def test_out_of_range_override_rejected(
        self, base_config: FeedConfig, overrides: dict[str, int]
    ) -> None:
        with pytest.raises(ConfigLoadError):
            merge_cli_overrides(base_config, overrides)

    def test_multiple_tracks_redirected_to_rtmp_rejected(self, base_config: FeedConfig) -> None:
        with pytest.raises(ConfigLoadError, match="only one audio track"):
            merge_cli_overrides(
                base_config, {"audio_track_count": 2, "destination": "rtmp://127.0.0.1/live/key"}
            )


class TestAudioOverrideKeepsTrackSettings:
    def test_settings_kept_and_last_track_repeated(self, base_config: FeedConfig) -> None:
        eng = AudioTrack(language="eng", profile="aac_low")
        spa = AudioTrack(language="spa", codec="ac3")
        config = base_config.model_copy(update={"audio": [eng, spa]})
        assert merge_cli_overrides(config, {"audio_track_count": 1}).audio == [eng]
        assert merge_cli_overrides(config, {"audio_track_count": 3}).audio == [eng, spa, spa]


class TestUnknownFieldsInFile:
    def test_typo_is_named_in_error(self, tmp_path: Path) -> None:
        p = _write(tmp_path, "typo.yaml", _VALID_RTMP_YAML + "duration_second: 30\n")
        with pytest.raises(ConfigLoadError, match="duration_second: Unknown field"):
            load_config_from_file(p)

    def test_copied_preset_metadata_is_accepted(self, tmp_path: Path) -> None:
        p = _write(tmp_path, "copy.yaml", "name: mine\ndescription: x\n" + _VALID_RTMP_YAML)
        assert load_config_from_file(p).video.codec == "h264"
