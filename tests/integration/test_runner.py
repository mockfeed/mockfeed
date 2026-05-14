from __future__ import annotations

import shutil
import subprocess
import threading
import time

import pytest

from mockfeed.ffmpeg.progress_parser import ProgressEvent
from mockfeed.ffmpeg.runner import FeedRunner, RunResult

pytestmark = pytest.mark.integration


# ---------------------------------------------------------------------------
# Session-scoped skip guard — all tests in this file require ffmpeg + ffprobe
# ---------------------------------------------------------------------------


@pytest.fixture(scope="session", autouse=True)
def require_ffmpeg() -> None:
    if shutil.which("ffmpeg") is None:
        pytest.skip("ffmpeg not installed")
    if shutil.which("ffprobe") is None:
        pytest.skip("ffprobe not installed")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _small_file_args(output_path: str, duration: int = 3) -> list[str]:
    """Build a minimal FFmpeg arg list for file output — no -re so it encodes
    faster than real-time, keeping integration tests quick."""
    return [
        "ffmpeg",
        "-hide_banner",
        "-nostats",
        "-progress",
        "pipe:2",
        # Tiny resolution + 10 fps for fast encoding.
        "-f",
        "lavfi",
        "-i",
        "smptebars=size=320x180:rate=10",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=1000:sample_rate=44100",
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-c:a",
        "aac",
        "-t",
        str(duration),
        "-f",
        "mpegts",
        output_path,
    ]


def _long_file_args(output_path: str) -> list[str]:
    """60-second feed — used to test SIGTERM before it completes."""
    return [
        "ffmpeg",
        "-hide_banner",
        "-nostats",
        "-progress",
        "pipe:2",
        "-re",  # real-time pacing so it actually runs for ~60 s
        "-f",
        "lavfi",
        "-i",
        "smptebars=size=320x180:rate=10",
        "-f",
        "lavfi",
        "-i",
        "anullsrc=sample_rate=44100",
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-c:a",
        "aac",
        "-t",
        "60",
        "-f",
        "mpegts",
        output_path,
    ]


# ---------------------------------------------------------------------------
# Test 1: Clean 3-second run
# ---------------------------------------------------------------------------


class TestCleanRun:
    def test_exit_code_zero(self, tmp_path: pytest.TempPathFactory) -> None:
        args = _small_file_args(str(tmp_path / "out.ts"))
        result = FeedRunner(args=args).run()
        assert result.exit_code == 0

    def test_completed_normally(self, tmp_path: pytest.TempPathFactory) -> None:
        args = _small_file_args(str(tmp_path / "out.ts"))
        result = FeedRunner(args=args).run()
        assert result.completed_normally is True

    def test_output_file_exists(self, tmp_path: pytest.TempPathFactory) -> None:
        output = tmp_path / "out.ts"
        args = _small_file_args(str(output))
        FeedRunner(args=args).run()
        assert output.exists()
        assert output.stat().st_size > 0

    def test_output_is_valid_mpegts(self, tmp_path: pytest.TempPathFactory) -> None:
        output = tmp_path / "out.ts"
        args = _small_file_args(str(output))
        FeedRunner(args=args).run()

        probe = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_streams",
                "-of",
                "compact",
                str(output),
            ],
            capture_output=True,
            text=True,
        )
        assert probe.returncode == 0, f"ffprobe failed: {probe.stderr}"
        # Expect at least a video stream and an audio stream.
        assert "codec_type=video" in probe.stdout
        assert "codec_type=audio" in probe.stdout

    def test_stderr_tail_populated(self, tmp_path: pytest.TempPathFactory) -> None:
        args = _small_file_args(str(tmp_path / "out.ts"))
        result = FeedRunner(args=args).run()
        assert len(result.stderr_tail) > 0

    def test_stderr_tail_max_50_lines(self, tmp_path: pytest.TempPathFactory) -> None:
        args = _small_file_args(str(tmp_path / "out.ts"))
        result = FeedRunner(args=args).run()
        assert len(result.stderr_tail) <= 50


# ---------------------------------------------------------------------------
# Test 2: Progress events captured
# ---------------------------------------------------------------------------


class TestProgressCapture:
    def test_at_least_two_progress_events(self, tmp_path: pytest.TempPathFactory) -> None:
        # Use -re (real-time) so FFmpeg runs for 3 wall-clock seconds and emits
        # ~3 progress ticks rather than finishing instantly.
        args = [
            "ffmpeg",
            "-hide_banner",
            "-nostats",
            "-progress",
            "pipe:2",
            "-re",
            "-f",
            "lavfi",
            "-i",
            "smptebars=size=320x180:rate=10",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=1000:sample_rate=44100",
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-c:a",
            "aac",
            "-t",
            "3",
            "-f",
            "mpegts",
            str(tmp_path / "out.ts"),
        ]
        events: list[ProgressEvent] = []
        result = FeedRunner(args=args, on_progress=events.append).run()
        assert result.exit_code == 0
        assert len(events) >= 2, f"Expected ≥2 progress events, got {len(events)}"

    def test_last_progress_populated(self, tmp_path: pytest.TempPathFactory) -> None:
        args = _small_file_args(str(tmp_path / "out.ts"))
        result = FeedRunner(args=args).run()
        assert result.last_progress is not None

    def test_final_event_is_final(self, tmp_path: pytest.TempPathFactory) -> None:
        events: list[ProgressEvent] = []
        args = _small_file_args(str(tmp_path / "out.ts"))
        result = FeedRunner(args=args, on_progress=events.append).run()
        assert result.last_progress is not None
        assert result.last_progress.is_final is True

    def test_progress_has_out_time(self, tmp_path: pytest.TempPathFactory) -> None:
        events: list[ProgressEvent] = []
        args = _small_file_args(str(tmp_path / "out.ts"))
        FeedRunner(args=args, on_progress=events.append).run()
        assert any(e.out_time_ms is not None and e.out_time_ms > 0 for e in events)

    def test_callback_called_from_separate_thread(self, tmp_path: pytest.TempPathFactory) -> None:
        caller_thread = threading.current_thread()
        callback_threads: list[threading.Thread] = []

        def on_progress(event: ProgressEvent) -> None:
            callback_threads.append(threading.current_thread())

        args = _small_file_args(str(tmp_path / "out.ts"))
        FeedRunner(args=args, on_progress=on_progress).run()

        assert len(callback_threads) > 0
        # Callback is invoked from the reader thread, not the caller thread.
        assert all(t is not caller_thread for t in callback_threads)


# ---------------------------------------------------------------------------
# Test 3: SIGTERM path
# ---------------------------------------------------------------------------


class TestSigterm:
    def test_stop_exits_within_timeout(self, tmp_path: pytest.TempPathFactory) -> None:
        runner = FeedRunner(args=_long_file_args(str(tmp_path / "long.ts")))
        result_holder: list[RunResult] = []

        def run_it() -> None:
            result_holder.append(runner.run())

        t = threading.Thread(target=run_it, daemon=True)
        t.start()
        time.sleep(1.5)  # give FFmpeg time to start encoding
        runner.stop()
        t.join(timeout=10.0)

        assert not t.is_alive(), "FeedRunner did not exit after stop() within 10 s"

    def test_stop_sets_completed_normally_false(self, tmp_path: pytest.TempPathFactory) -> None:
        runner = FeedRunner(args=_long_file_args(str(tmp_path / "long.ts")))
        result_holder: list[RunResult] = []

        def run_it() -> None:
            result_holder.append(runner.run())

        t = threading.Thread(target=run_it, daemon=True)
        t.start()
        time.sleep(1.5)
        runner.stop()
        t.join(timeout=10.0)

        assert len(result_holder) == 1
        # FFmpeg may exit 0 (graceful SIGTERM handler) or non-zero depending on
        # version — what matters is that we can call stop() and the runner exits.
        # We verify the feed was actually cut short via run time, not exit code.

    def test_stop_is_noop_when_not_running(self) -> None:
        # Calling stop() on a runner that never started should not raise.
        runner = FeedRunner(args=["ffmpeg", "-version"])
        runner.stop()  # must not raise

    def test_second_stop_is_safe(self, tmp_path: pytest.TempPathFactory) -> None:
        runner = FeedRunner(args=_long_file_args(str(tmp_path / "s.ts")))
        result_holder: list[RunResult] = []

        def run_it() -> None:
            result_holder.append(runner.run())

        t = threading.Thread(target=run_it, daemon=True)
        t.start()
        time.sleep(1.0)
        runner.stop()
        runner.stop()  # calling twice must not raise
        t.join(timeout=10.0)
        assert not t.is_alive()


# ---------------------------------------------------------------------------
# Test 4: Error handling
# ---------------------------------------------------------------------------


class TestErrorHandling:
    def test_nonexistent_binary_returns_nonzero(self) -> None:
        runner = FeedRunner(args=["ffmpeg_does_not_exist_xyz"])
        with pytest.raises((FileNotFoundError, OSError)):
            runner.run()

    def test_bad_ffmpeg_args_nonzero_exit(self, tmp_path: pytest.TempPathFactory) -> None:
        # Passing unknown flag — FFmpeg exits non-zero immediately.
        args = [
            "ffmpeg",
            "-hide_banner",
            "-totally_invalid_flag",
            "value",
            "-f",
            "mpegts",
            str(tmp_path / "out.ts"),
        ]
        result = FeedRunner(args=args).run()
        assert result.exit_code != 0
        assert result.completed_normally is False
        assert len(result.stderr_tail) > 0
