from __future__ import annotations

import signal
import subprocess
import threading
from collections.abc import Callable
from dataclasses import dataclass, field

from mockfeed.config.feed_config import FeedConfig
from mockfeed.ffmpeg.command_builder import build_command
from mockfeed.ffmpeg.progress_parser import ProgressEvent, ProgressParser

_SIGTERM_WAIT_SECONDS = 5.0
_STDERR_TAIL_LINES = 50


@dataclass
class RunResult:
    exit_code: int
    last_progress: ProgressEvent | None
    stderr_tail: list[str]
    completed_normally: bool
    was_interrupted: bool = False


class FeedRunner:
    """Runs an FFmpeg process, supervises it, and parses progress from stderr.

    Args:
        args: Either a :class:`~mockfeed.config.feed_config.FeedConfig` (the
            command is built automatically) or a pre-built ``list[str]``
            (must start with ``'ffmpeg'``).
        on_progress: Optional callback invoked from the stderr-reader thread
            each time a progress block is parsed.  Must be thread-safe.
    """

    def __init__(
        self,
        args: FeedConfig | list[str],
        on_progress: Callable[[ProgressEvent], None] | None = None,
    ) -> None:
        self._args = build_command(args) if isinstance(args, FeedConfig) else args
        self._on_progress = on_progress
        self._process: subprocess.Popen[bytes] | None = None
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def run(self) -> RunResult:
        """Start FFmpeg and block until it exits (or is stopped/interrupted).

        Returns a :class:`RunResult` with the exit code, last progress event,
        and the tail of stderr output for diagnostics.

        Handles ``KeyboardInterrupt`` (Ctrl-C) by sending SIGTERM and waiting
        up to 5 seconds before falling back to SIGKILL.
        """
        process = subprocess.Popen(
            self._args,
            stderr=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            shell=False,
        )
        with self._lock:
            self._process = process

        stderr_lines: list[str] = []
        progress_events: list[ProgressEvent] = []

        def _read_stderr() -> None:
            parser = ProgressParser()
            assert process.stderr is not None
            for raw in process.stderr:
                line = raw.decode("utf-8", errors="replace").rstrip()
                stderr_lines.append(line)
                event = parser.feed_line(line)
                if event is not None:
                    progress_events.append(event)
                    if self._on_progress is not None:
                        self._on_progress(event)

        reader = threading.Thread(
            target=_read_stderr,
            daemon=True,
            name="mockfeed-stderr-reader",
        )
        reader.start()

        was_interrupted = False
        try:
            process.wait()
        except KeyboardInterrupt:
            was_interrupted = True
            _terminate_process(process)
        finally:
            reader.join(timeout=2.0)
            with self._lock:
                self._process = None

        exit_code = process.returncode if process.returncode is not None else -1
        return RunResult(
            exit_code=exit_code,
            last_progress=progress_events[-1] if progress_events else None,
            stderr_tail=stderr_lines[-_STDERR_TAIL_LINES:],
            completed_normally=(exit_code == 0),
            was_interrupted=was_interrupted,
        )

    def stop(self) -> None:
        """Request graceful termination (SIGTERM → SIGKILL after 5 s).

        Safe to call from any thread, including while ``run()`` is blocking.
        No-op if the process is not running.
        """
        with self._lock:
            process = self._process
        if process is not None:
            _terminate_process(process)


# ------------------------------------------------------------------
# Internal helpers
# ------------------------------------------------------------------

def _terminate_process(process: subprocess.Popen[bytes]) -> None:
    try:
        process.send_signal(signal.SIGTERM)
        try:
            process.wait(timeout=_SIGTERM_WAIT_SECONDS)
        except KeyboardInterrupt:
            # Second Ctrl-C during graceful shutdown → kill immediately.
            process.kill()
            process.wait()
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()
    except ProcessLookupError:
        pass  # already gone
