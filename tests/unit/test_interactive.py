from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mockfeed.config.loaders import load_config_from_file
from mockfeed.interactive import (
    _bitrate_validator,
    _dest_validator,
    _duration_validator,
    _language_validator,
    _path_validator,
    _track_count_validator,
    run_interactive_flow,
)

_EXAMPLES_DIR = Path(__file__).parent.parent.parent / "examples"
_UDP_YAML = _EXAMPLES_DIR / "udp_localhost.yaml"

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _q(value):
    """Return a mock questionary Question whose .ask() returns value."""
    m = MagicMock()
    m.ask.return_value = value
    return m


def _patch_prompts(*, selects, texts, confirms=None):
    """Context manager that patches questionary select/text/confirm in order."""
    return (
        patch("questionary.select", side_effect=[_q(v) for v in selects]),
        patch("questionary.text", side_effect=[_q(v) for v in texts]),
        patch("questionary.confirm", side_effect=[_q(v) for v in (confirms or [])]),
    )


# ---------------------------------------------------------------------------
# Happy path: custom feed, 1 audio track
# ---------------------------------------------------------------------------


class TestCustomFlowOnAudioTrack:
    # Call order for select:  mode, resolution, codec, audio-codec, channels, protocol, duration
    # Call order for text:    bitrate, track-count, language, destination
    # Call order for confirm: start?

    _SELECTS = ["custom", "720p30", "h264", "aac", 2, "rtmp", 600]
    _TEXTS = ["2500", "1", "und", "rtmp://127.0.0.1:1935/live/key"]
    _CONFIRMS = [True]

    def _run(self):
        s, t, c = _patch_prompts(selects=self._SELECTS, texts=self._TEXTS, confirms=self._CONFIRMS)
        with s, t, c:
            return run_interactive_flow()

    def test_returns_feed_config(self):
        assert self._run() is not None

    def test_resolution(self):
        assert self._run().video.resolution == "720p30"

    def test_codec(self):
        assert self._run().video.codec == "h264"

    def test_bitrate(self):
        assert self._run().video.bitrate_kbps == 2500

    def test_single_audio_track(self):
        assert len(self._run().audio) == 1

    def test_audio_codec(self):
        assert self._run().audio[0].codec == "aac"

    def test_audio_channels(self):
        assert self._run().audio[0].channels == 2

    def test_audio_language(self):
        assert self._run().audio[0].language == "und"

    def test_protocol(self):
        assert self._run().output.protocol == "rtmp"

    def test_destination(self):
        assert self._run().output.destination == "rtmp://127.0.0.1:1935/live/key"

    def test_duration(self):
        assert self._run().duration_seconds == 600


# ---------------------------------------------------------------------------
# Happy path: two audio tracks
# ---------------------------------------------------------------------------


class TestCustomFlowTwoAudioTracks:
    # selects: mode, res, codec, t1-codec, t1-ch, t2-codec, t2-ch, protocol, duration
    _SELECTS = ["custom", "1080p30", "h264", "aac", 2, "ac3", 6, "udp", 1800]
    # texts: bitrate, track-count, track1-lang, track2-lang, destination
    _TEXTS = ["5000", "2", "eng", "spa", "udp://127.0.0.1:5000"]
    _CONFIRMS = [True]

    def _run(self):
        s, t, c = _patch_prompts(selects=self._SELECTS, texts=self._TEXTS, confirms=self._CONFIRMS)
        with s, t, c:
            return run_interactive_flow()

    def test_two_tracks_returned(self):
        assert len(self._run().audio) == 2

    def test_track1_codec(self):
        assert self._run().audio[0].codec == "aac"

    def test_track2_codec(self):
        assert self._run().audio[1].codec == "ac3"

    def test_track2_channels(self):
        assert self._run().audio[1].channels == 6

    def test_track1_language(self):
        assert self._run().audio[0].language == "eng"

    def test_track2_language(self):
        assert self._run().audio[1].language == "spa"

    def test_rtmp_is_disabled_in_protocol_menu(self):
        s, t, c = _patch_prompts(selects=self._SELECTS, texts=self._TEXTS, confirms=self._CONFIRMS)
        with s as select, t, c:
            run_interactive_flow()
        menu = next(x for x in select.call_args_list if x.args[0] == "Output protocol:")
        disabled = {choice.value for choice in menu.kwargs["choices"] if choice.disabled}
        assert disabled == {"rtmp", "rtmps"}


# ---------------------------------------------------------------------------
# "Until stopped" duration → duration_seconds is None
# ---------------------------------------------------------------------------


class TestUntilStoppedDuration:
    _SELECTS = ["custom", "720p30", "h264", "aac", 2, "udp", "until_stopped"]
    _TEXTS = ["2500", "1", "und", "udp://127.0.0.1:5000"]
    _CONFIRMS = [True]

    def test_duration_seconds_is_none(self):
        s, t, c = _patch_prompts(selects=self._SELECTS, texts=self._TEXTS, confirms=self._CONFIRMS)
        with s, t, c:
            config = run_interactive_flow()
        assert config is not None
        assert config.duration_seconds is None


# ---------------------------------------------------------------------------
# Cancellation paths
# ---------------------------------------------------------------------------


class TestCancellation:
    def test_cancel_at_mode_returns_none(self):
        s, t, c = _patch_prompts(selects=[None], texts=[], confirms=[])
        with s, t, c:
            assert run_interactive_flow() is None

    def test_cancel_at_resolution_returns_none(self):
        s, t, c = _patch_prompts(selects=["custom", None], texts=[], confirms=[])
        with s, t, c:
            assert run_interactive_flow() is None

    def test_cancel_at_destination_returns_none(self):
        s, t, c = _patch_prompts(
            selects=["custom", "720p30", "h264", "aac", 2, "rtmp"],
            texts=["2500", "1", "und", None],
            confirms=[],
        )
        with s, t, c:
            assert run_interactive_flow() is None

    def test_confirm_no_returns_none(self):
        s, t, c = _patch_prompts(
            selects=["custom", "720p30", "h264", "aac", 2, "rtmp", 600],
            texts=["2500", "1", "und", "rtmp://127.0.0.1:1935/live/key"],
            confirms=[False],
        )
        with s, t, c:
            assert run_interactive_flow() is None

    def test_cancel_at_confirm_returns_none(self):
        s, t, c = _patch_prompts(
            selects=["custom", "720p30", "h264", "aac", 2, "rtmp", 600],
            texts=["2500", "1", "und", "rtmp://127.0.0.1:1935/live/key"],
            confirms=[None],
        )
        with s, t, c:
            assert run_interactive_flow() is None


# ---------------------------------------------------------------------------
# Validator unit tests
# ---------------------------------------------------------------------------


class TestBitrateValidator:
    @pytest.mark.parametrize("value", ["500", "2500", "20000"])
    def test_valid(self, value):
        assert _bitrate_validator(value) is True

    @pytest.mark.parametrize("value", ["499", "20001", "0", "-1"])
    def test_out_of_range(self, value):
        assert _bitrate_validator(value) is not True

    @pytest.mark.parametrize("value", ["abc", "12.5", ""])
    def test_non_integer(self, value):
        assert _bitrate_validator(value) is not True


class TestTrackCountValidator:
    @pytest.mark.parametrize("value", ["1", "4", "8"])
    def test_valid(self, value):
        assert _track_count_validator(value) is True

    @pytest.mark.parametrize("value", ["0", "9", "-1"])
    def test_out_of_range(self, value):
        assert _track_count_validator(value) is not True


class TestDurationValidator:
    @pytest.mark.parametrize("value", ["10", "600", "86400"])
    def test_valid(self, value):
        assert _duration_validator(value) is True

    @pytest.mark.parametrize("value", ["9", "86401"])
    def test_out_of_range(self, value):
        assert _duration_validator(value) is not True


class TestLanguageValidator:
    @pytest.mark.parametrize("value", ["und", "eng", "spa", "fr"])
    def test_valid(self, value):
        assert _language_validator(value) is True

    @pytest.mark.parametrize("value", ["ENG", "e", "english", "en1"])
    def test_invalid(self, value):
        assert _language_validator(value) is not True


class TestDestValidator:
    def test_valid_rtmp(self):
        assert _dest_validator("rtmp")("rtmp://server.example.com/live/key") is True

    def test_valid_udp_loopback(self):
        assert _dest_validator("udp")("udp://127.0.0.1:5000") is True

    def test_scheme_mismatch(self):
        result = _dest_validator("rtmp")("srt://server.example.com:9001")
        assert result is not True
        assert "srt" in result

    def test_blocked_link_local(self):
        result = _dest_validator("rtmp")("rtmp://169.254.1.1/live/key")
        assert result is not True

    def test_unknown_scheme(self):
        result = _dest_validator("rtmp")("http://server.example.com/live")
        assert result is not True


# ---------------------------------------------------------------------------
# File config flow
# ---------------------------------------------------------------------------


class TestFileConfigFlow:
    def test_valid_path_returns_feed_config(self):
        s, t, c = _patch_prompts(
            selects=["file"],
            texts=[str(_UDP_YAML)],
            confirms=[True],
        )
        with s, t, c:
            config = run_interactive_flow()
        assert config is not None

    def test_valid_path_config_matches_direct_load(self):
        s, t, c = _patch_prompts(
            selects=["file"],
            texts=[str(_UDP_YAML)],
            confirms=[True],
        )
        with s, t, c:
            config = run_interactive_flow()
        assert config == load_config_from_file(_UDP_YAML)

    def test_nonexistent_path_returns_none(self):
        s, t, c = _patch_prompts(
            selects=["file"],
            texts=["/tmp/mockfeed_does_not_exist_xyz.yaml"],
            confirms=[False],  # "Try a different path?" → No
        )
        with s, t, c:
            config = run_interactive_flow()
        assert config is None

    def test_nonexistent_path_does_not_raise(self):
        s, t, c = _patch_prompts(
            selects=["file"],
            texts=["/tmp/mockfeed_does_not_exist_xyz.yaml"],
            confirms=[False],
        )
        with s, t, c:
            # Must not propagate any exception
            result = run_interactive_flow()
        assert result is None

    def test_cancel_at_path_prompt_returns_none(self):
        s, t, c = _patch_prompts(selects=["file"], texts=[None], confirms=[])
        with s, t, c:
            assert run_interactive_flow() is None

    def test_decline_start_returns_none(self):
        s, t, c = _patch_prompts(
            selects=["file"],
            texts=[str(_UDP_YAML)],
            confirms=[False],  # Start feed? → No
        )
        with s, t, c:
            assert run_interactive_flow() is None

    def test_cancel_at_retry_confirm_returns_none(self):
        s, t, c = _patch_prompts(
            selects=["file"],
            texts=["/tmp/mockfeed_does_not_exist_xyz.yaml"],
            confirms=[None],  # Ctrl-C at "Try a different path?"
        )
        with s, t, c:
            assert run_interactive_flow() is None


# ---------------------------------------------------------------------------
# Path validator
# ---------------------------------------------------------------------------


class TestPathValidator:
    def test_valid_file(self, tmp_path: Path) -> None:
        f = tmp_path / "feed.yaml"
        f.write_text("content")
        assert _path_validator(str(f)) is True

    def test_nonexistent_returns_error_string(self, tmp_path: Path) -> None:
        result = _path_validator(str(tmp_path / "missing.yaml"))
        assert result is not True
        assert isinstance(result, str)

    def test_directory_returns_error_string(self, tmp_path: Path) -> None:
        result = _path_validator(str(tmp_path))
        assert result is not True
        assert isinstance(result, str)
