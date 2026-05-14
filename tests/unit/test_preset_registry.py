from __future__ import annotations

import pytest

from mockfeed.config.feed_config import FeedConfig
from mockfeed.config.loaders import ConfigLoadError, load_preset_config
from mockfeed.presets.registry import PresetMetadata, preset_registry

# ---------------------------------------------------------------------------
# list_presets
# ---------------------------------------------------------------------------


class TestListPresets:
    def test_returns_list(self) -> None:
        assert isinstance(preset_registry.list_presets(), list)

    def test_ships_medialive_preset(self) -> None:
        names = [m.name for m in preset_registry.list_presets()]
        assert "aws-medialive-rtmp" in names

    def test_ships_mediaconnect_srt_listener(self) -> None:
        names = [m.name for m in preset_registry.list_presets()]
        assert "aws-mediaconnect-srt-listener" in names

    def test_returns_preset_metadata_instances(self) -> None:
        for m in preset_registry.list_presets():
            assert isinstance(m, PresetMetadata)

    def test_all_have_non_empty_description(self) -> None:
        for m in preset_registry.list_presets():
            assert m.description, f"Preset '{m.name}' has empty description"

    def test_list_is_sorted_alphabetically(self) -> None:
        names = [m.name for m in preset_registry.list_presets()]
        assert names == sorted(names)

    def test_list_returns_copy(self) -> None:
        first = preset_registry.list_presets()
        second = preset_registry.list_presets()
        assert first is not second

    def test_at_least_two_presets(self) -> None:
        assert len(preset_registry.list_presets()) >= 2


# ---------------------------------------------------------------------------
# get_preset
# ---------------------------------------------------------------------------


class TestGetPreset:
    def test_returns_dict(self) -> None:
        data = preset_registry.get_preset("aws-medialive-rtmp")
        assert isinstance(data, dict)

    def test_unknown_raises_key_error(self) -> None:
        with pytest.raises(KeyError):
            preset_registry.get_preset("nonexistent-preset")

    def test_error_lists_known_presets(self) -> None:
        with pytest.raises(KeyError, match="aws-medialive-rtmp"):
            preset_registry.get_preset("unknown-preset")

    def test_medialive_has_rtmp_protocol(self) -> None:
        data = preset_registry.get_preset("aws-medialive-rtmp")
        assert isinstance(data["output"], dict)
        assert data["output"]["protocol"] == "rtmp"

    def test_mediaconnect_has_srt_protocol(self) -> None:
        data = preset_registry.get_preset("aws-mediaconnect-srt-listener")
        assert isinstance(data["output"], dict)
        assert data["output"]["protocol"] == "srt"

    def test_medialive_has_name_field(self) -> None:
        data = preset_registry.get_preset("aws-medialive-rtmp")
        assert data.get("name") == "aws-medialive-rtmp"

    def test_medialive_has_description_field(self) -> None:
        data = preset_registry.get_preset("aws-medialive-rtmp")
        assert data.get("description")

    def test_medialive_validates_as_feed_config(self) -> None:
        data = preset_registry.get_preset("aws-medialive-rtmp")
        fd = {k: v for k, v in data.items() if k not in ("name", "description")}
        config = FeedConfig.model_validate(fd)
        assert config.video.resolution == "1080p30"
        assert config.video.codec == "h264"
        assert config.output.protocol == "rtmp"

    def test_mediaconnect_validates_as_feed_config(self) -> None:
        data = preset_registry.get_preset("aws-mediaconnect-srt-listener")
        fd = {k: v for k, v in data.items() if k not in ("name", "description")}
        config = FeedConfig.model_validate(fd)
        assert config.video.resolution == "1080p30"
        assert config.output.protocol == "srt"

    def test_medialive_gop_is_2_seconds(self) -> None:
        data = preset_registry.get_preset("aws-medialive-rtmp")
        fd = {k: v for k, v in data.items() if k not in ("name", "description")}
        config = FeedConfig.model_validate(fd)
        assert config.video.keyframe_interval_seconds == 2

    def test_medialive_audio_is_aac_stereo_48k(self) -> None:
        data = preset_registry.get_preset("aws-medialive-rtmp")
        fd = {k: v for k, v in data.items() if k not in ("name", "description")}
        config = FeedConfig.model_validate(fd)
        assert config.audio[0].codec == "aac"
        assert config.audio[0].channels == 2
        assert config.audio[0].sample_rate == 48000

    def test_mediaconnect_gop_is_2_seconds(self) -> None:
        data = preset_registry.get_preset("aws-mediaconnect-srt-listener")
        fd = {k: v for k, v in data.items() if k not in ("name", "description")}
        config = FeedConfig.model_validate(fd)
        assert config.video.keyframe_interval_seconds == 2

    def test_medialive_bframes_is_zero(self) -> None:
        data = preset_registry.get_preset("aws-medialive-rtmp")
        fd = {k: v for k, v in data.items() if k not in ("name", "description")}
        config = FeedConfig.model_validate(fd)
        assert config.video.bframes == 0

    def test_medialive_audio_profile_is_aac_low(self) -> None:
        data = preset_registry.get_preset("aws-medialive-rtmp")
        fd = {k: v for k, v in data.items() if k not in ("name", "description")}
        config = FeedConfig.model_validate(fd)
        assert config.audio[0].profile == "aac_low"


# ---------------------------------------------------------------------------
# get_preset_raw
# ---------------------------------------------------------------------------


class TestGetPresetRaw:
    def test_returns_string(self) -> None:
        raw = preset_registry.get_preset_raw("aws-medialive-rtmp")
        assert isinstance(raw, str)

    def test_contains_yaml_keys(self) -> None:
        raw = preset_registry.get_preset_raw("aws-medialive-rtmp")
        assert "video:" in raw
        assert "audio:" in raw
        assert "output:" in raw

    def test_contains_aws_docs_url(self) -> None:
        raw = preset_registry.get_preset_raw("aws-medialive-rtmp")
        assert "docs.aws.amazon.com" in raw

    def test_mediaconnect_contains_aws_docs_url(self) -> None:
        raw = preset_registry.get_preset_raw("aws-mediaconnect-srt-listener")
        assert "docs.aws.amazon.com" in raw

    def test_unknown_raises_key_error(self) -> None:
        with pytest.raises(KeyError):
            preset_registry.get_preset_raw("nonexistent")


# ---------------------------------------------------------------------------
# load_preset_config
# ---------------------------------------------------------------------------


class TestLoadPresetConfig:
    def test_loads_medialive_with_rtmp_destination(self) -> None:
        data = preset_registry.get_preset("aws-medialive-rtmp")
        config = load_preset_config(data, "rtmp://live.example.com/app/key")
        assert config.output.destination == "rtmp://live.example.com/app/key"
        assert config.output.protocol == "rtmp"

    def test_loads_mediaconnect_with_srt_destination(self) -> None:
        data = preset_registry.get_preset("aws-mediaconnect-srt-listener")
        config = load_preset_config(data, "srt://192.168.1.100:9998")
        assert config.output.destination == "srt://192.168.1.100:9998"
        assert config.output.protocol == "srt"

    def test_strips_name_and_description(self) -> None:
        data = preset_registry.get_preset("aws-medialive-rtmp")
        config = load_preset_config(data, "rtmp://live.example.com/app/key")
        assert isinstance(config, FeedConfig)

    def test_preserves_video_settings(self) -> None:
        data = preset_registry.get_preset("aws-medialive-rtmp")
        config = load_preset_config(data, "rtmp://live.example.com/app/key")
        assert config.video.resolution == "1080p30"
        assert config.video.keyframe_interval_seconds == 2
        assert config.video.bitrate_kbps == 5000

    def test_preserves_audio_settings(self) -> None:
        data = preset_registry.get_preset("aws-medialive-rtmp")
        config = load_preset_config(data, "rtmp://live.example.com/app/key")
        assert config.audio[0].codec == "aac"
        assert config.audio[0].language == "eng"

    def test_disallowed_scheme_raises(self) -> None:
        data = preset_registry.get_preset("aws-medialive-rtmp")
        with pytest.raises(ConfigLoadError):
            load_preset_config(data, "http://example.com/live/key")

    def test_container_derived_from_protocol(self) -> None:
        data = preset_registry.get_preset("aws-medialive-rtmp")
        config = load_preset_config(data, "rtmp://live.example.com/app/key")
        assert config.output.container == "flv"

    def test_srt_container_is_mpegts(self) -> None:
        data = preset_registry.get_preset("aws-mediaconnect-srt-listener")
        config = load_preset_config(data, "srt://192.168.1.100:9998")
        assert config.output.container == "mpegts"
