from __future__ import annotations

from typer.testing import CliRunner

from mockfeed.cli import app
from mockfeed import __version__

runner = CliRunner()


def test_help_exits_zero() -> None:
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "mockfeed" in result.output


def test_version_output() -> None:
    result = runner.invoke(app, ["version"])
    assert result.exit_code == 0
    assert __version__ in result.output


def test_no_args_does_not_crash() -> None:
    result = runner.invoke(app, [])
    assert result.exit_code == 0
