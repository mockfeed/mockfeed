from __future__ import annotations

from unittest.mock import patch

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
