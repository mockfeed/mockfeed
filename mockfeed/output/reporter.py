from __future__ import annotations

import threading
import time
from typing import TYPE_CHECKING

from rich.panel import Panel
from rich.table import Table

from mockfeed.ffmpeg.progress_parser import ProgressEvent

if TYPE_CHECKING:
    from mockfeed.config.feed_config import FeedConfig


class FeedDisplay:
    """Rich-renderable live display for an active feed.

    Pass an instance directly to ``rich.live.Live``; it calls ``__rich__``
    on each refresh.  Call ``update()`` from the progress callback thread
    to feed new data.
    """

    def __init__(self, *, destination: str, duration_seconds: int | None) -> None:
        self._destination = destination
        self._duration = duration_seconds
        self._start = time.monotonic()
        self._event: ProgressEvent | None = None
        self._lock = threading.Lock()

    def update(self, event: ProgressEvent) -> None:
        with self._lock:
            self._event = event

    def __rich__(self) -> Panel:
        with self._lock:
            event = self._event
        elapsed = time.monotonic() - self._start
        return _render_panel(event, elapsed, self._destination, self._duration)


_CHANNEL_LABELS: dict[int, str] = {1: "mono", 2: "stereo", 6: "5.1"}


def render_config(config: FeedConfig) -> Panel:
    """One-shot panel summarising a resolved :class:`FeedConfig`."""
    grid = Table.grid(padding=(0, 2))
    grid.add_column(style="dim", width=20)
    grid.add_column()

    v = config.video
    grid.add_row("Resolution", v.resolution)
    grid.add_row("Codec", v.codec.upper())
    grid.add_row("Bitrate", f"{v.bitrate_kbps} kbps")

    for i, track in enumerate(config.audio):
        label = "Audio" if len(config.audio) == 1 else f"Audio track {i + 1}"
        ch = _CHANNEL_LABELS.get(track.channels, str(track.channels))
        audio_info = (
            f"{track.codec.upper()}, {ch}, lang={track.language}, {track.bitrate_kbps} kbps"
        )
        grid.add_row(label, audio_info)

    grid.add_row("Protocol", config.output.protocol.upper())
    grid.add_row("Destination", config.output.destination)

    dur = f"{config.duration_seconds}s" if config.duration_seconds else "until stopped (Ctrl-C)"
    grid.add_row("Duration", dur)

    return Panel(grid, title="[bold cyan]Feed configuration[/bold cyan]", border_style="cyan")


def render_summary(result_event: ProgressEvent | None, elapsed: float) -> Panel:
    """Produce a one-shot summary panel shown after the feed ends."""
    grid = Table.grid(padding=(0, 2))
    grid.add_column(style="dim", width=18)
    grid.add_column()

    grid.add_row("Total time", _fmt_dur(elapsed))

    if result_event is not None:
        if result_event.out_time_ms is not None:
            grid.add_row("Encoded", _fmt_dur(result_event.out_time_ms / 1_000_000))
        if result_event.frame is not None:
            grid.add_row("Frames", str(result_event.frame))
        if result_event.bitrate_kbps is not None:
            grid.add_row("Final bitrate", f"{result_event.bitrate_kbps:.1f} kbps")
        drop = result_event.drop_frames or 0
        dup = result_event.dup_frames or 0
        grid.add_row("Dropped / Dup", f"{drop} / {dup}")

    return Panel(grid, title="[bold green]Feed summary[/bold green]", border_style="green")


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _fmt_dur(seconds: float) -> str:
    s = int(seconds)
    h, s = divmod(s, 3600)
    m, s = divmod(s, 60)
    return f"{h:02d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def _render_panel(
    event: ProgressEvent | None,
    elapsed: float,
    destination: str,
    duration: int | None,
) -> Panel:
    grid = Table.grid(padding=(0, 2))
    grid.add_column(style="dim", width=18)
    grid.add_column()

    target = _fmt_dur(duration) if duration else "until stopped"
    grid.add_row("Elapsed", f"[bold]{_fmt_dur(elapsed)}[/bold]  /  {target}")
    grid.add_row("Destination", destination)

    if event is not None:
        grid.add_row("", "")
        out_time = _fmt_dur(event.out_time_ms / 1_000_000) if event.out_time_ms else "—"
        fps = f"{event.fps:.2f}" if event.fps is not None else "—"
        bitrate = f"{event.bitrate_kbps:.1f} kbps" if event.bitrate_kbps is not None else "—"
        speed = f"{event.speed:.2f}x" if event.speed is not None else "—"
        dropped = str(event.drop_frames) if event.drop_frames is not None else "—"
        dup = str(event.dup_frames) if event.dup_frames is not None else "—"

        grid.add_row("Output time", out_time)
        grid.add_row("FPS", fps)
        grid.add_row("Bitrate", bitrate)
        grid.add_row("Speed", speed)
        grid.add_row("Dropped / Dup", f"{dropped} / {dup}")

    return Panel(
        grid,
        title="[bold cyan]mockfeed[/bold cyan]  [green]●[/green] Running",
        border_style="cyan",
    )
