from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from mockfeed.config.feed_config import FeedConfig
from mockfeed.ffmpeg.command_builder import build_command
from mockfeed.ffmpeg.runner import FeedRunner

pytestmark = pytest.mark.integration

_DURATION = 10


@pytest.mark.parametrize("codec", ["h264", "hevc"])
@pytest.mark.parametrize("destination", ["rtmp://127.0.0.1/live/key", "udp://127.0.0.1:5000"])
def test_colour_bars_reach_target_bitrate(tmp_path: Path, codec: str, destination: str) -> None:
    """Static bars compress to almost nothing unless the encoder pads to CBR."""
    if shutil.which("ffmpeg") is None:
        pytest.skip("ffmpeg not installed")

    config = FeedConfig.model_validate(
        {
            "video": {"resolution": "720p30", "codec": codec, "bitrate_kbps": 2500},
            "output": {"protocol": destination.split(":")[0], "destination": destination},
            "duration_seconds": _DURATION,
        }
    )
    output = tmp_path / "out"
    # Write to a file, and drop -re so encoding is not paced to real time.
    args = [a for a in build_command(config)[:-1] if a != "-re"] + [str(output)]

    result = FeedRunner(args=args).run()

    assert result.exit_code == 0, result.stderr_tail
    kbps = output.stat().st_size * 8 / 1000 / _DURATION
    # Video plus 128 kbps audio and container overhead.
    assert 2250 <= kbps <= 3000
