from __future__ import annotations

from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from mockfeed import __version__
from mockfeed.cli import app

runner = CliRunner()


def test_help_exits_zero() -> None:
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "mockfeed" in result.output


def test_version_output() -> None:
    result = runner.invoke(app, ["version"])
    assert result.exit_code == 0
    assert __version__ in result.output


def test_no_args_invokes_interactive_flow() -> None:
    with patch("mockfeed.interactive.run_interactive_flow", return_value=None):
        result = runner.invoke(app, [])
    assert result.exit_code == 0
    assert "Cancelled" in result.output


def test_no_args_runs_feed_when_flow_returns_config() -> None:
    from mockfeed.config.feed_config import AudioTrack, FeedConfig, OutputConfig, VideoConfig

    cfg = FeedConfig(
        video=VideoConfig(resolution="720p30", codec="h264", bitrate_kbps=2500),
        audio=[AudioTrack()],
        output=OutputConfig(protocol="udp", destination="udp://127.0.0.1:5000"),
        duration_seconds=None,
    )
    with (
        patch("mockfeed.interactive.run_interactive_flow", return_value=cfg),
        patch("mockfeed.cli._run_feed") as mock_run,
    ):
        result = runner.invoke(app, [])
    mock_run.assert_called_once_with(cfg)
    assert result.exit_code == 0


@pytest.mark.parametrize("base", [[], ["--preset", "aws-medialive-rtmp"]])
@pytest.mark.parametrize(
    "flags",
    [["--duration", "-5"], ["--audio-tracks", "0"], ["--audio-tracks", "2"], ["--bitrate", "0"]],
)
def test_push_rejects_invalid_flags(base: list[str], flags: list[str]) -> None:
    with patch("mockfeed.cli._run_feed") as mock_run:
        result = runner.invoke(app, ["push", *base, "-d", "rtmp://127.0.0.1/live/key", *flags])
    assert result.exit_code == 1
    mock_run.assert_not_called()


def test_push_audio_tracks_keeps_preset_audio_settings() -> None:
    args = ["push", "-p", "aws-medialive-rtmp", "-d", "rtmp://127.0.0.1/live/key"]
    with patch("mockfeed.cli._run_feed") as mock_run:
        result = runner.invoke(app, [*args, "--audio-tracks", "1"])
    assert result.exit_code == 0
    track = mock_run.call_args.args[0].audio[0]
    assert (track.profile, track.language) == ("aac_low", "eng")
