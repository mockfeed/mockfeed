from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass
class ProgressEvent:
    frame: int | None = None
    fps: float | None = None
    # Raw value from FFmpeg 'bitrate' key (e.g. '5002.8kbits/s' → 5002.8 kbits/s).
    bitrate_kbps: float | None = None
    # Raw value from FFmpeg 'out_time_ms' key — despite the name, FFmpeg
    # reports this in microseconds.
    out_time_ms: int | None = None
    dup_frames: int | None = None
    drop_frames: int | None = None
    speed: float | None = None
    is_final: bool = False


# Matches the leading numeric part of values like '5002.8kbits/s' or '1.02x'.
_LEADING_NUM = re.compile(r"^([\d.]+)")


def _float(s: str | None) -> float | None:
    if s is None:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _int(s: str | None) -> int | None:
    if s is None:
        return None
    try:
        return int(s)
    except ValueError:
        return None


def _parse_bitrate(s: str | None) -> float | None:
    """Parse '5002.8kbits/s' → 5002.8. Handles 'N/A'."""
    if not s or s == "N/A":
        return None
    m = _LEADING_NUM.match(s)
    return float(m.group(1)) if m else None


def _parse_speed(s: str | None) -> float | None:
    """Parse '1.02x' → 1.02. Handles 'N/A'."""
    if not s or s == "N/A":
        return None
    m = _LEADING_NUM.match(s)
    return float(m.group(1)) if m else None


class ProgressParser:
    """Stateful line-by-line parser for FFmpeg ``-progress pipe:2`` output.

    FFmpeg writes key=value lines to stderr, one block per progress tick,
    terminated by ``progress=continue`` or ``progress=end``.  Feed each
    stderr line in via :meth:`feed_line`; it returns a :class:`ProgressEvent`
    when a full block is complete, otherwise ``None``.

    Lines that don't contain ``=`` (ordinary log lines) are silently ignored,
    so the parser is robust to mixed log/progress output on the same stream.
    """

    def __init__(self) -> None:
        self._current: dict[str, str] = {}

    def feed_line(self, line: str) -> ProgressEvent | None:
        line = line.strip()
        if "=" not in line:
            return None

        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip()

        if key == "progress":
            event = self._build_event(is_final=(value == "end"))
            self._current = {}
            return event

        self._current[key] = value
        return None

    def _build_event(self, *, is_final: bool) -> ProgressEvent:
        c = self._current
        return ProgressEvent(
            frame=_int(c.get("frame")),
            fps=_float(c.get("fps")),
            bitrate_kbps=_parse_bitrate(c.get("bitrate")),
            out_time_ms=_int(c.get("out_time_ms")),
            dup_frames=_int(c.get("dup_frames")),
            drop_frames=_int(c.get("drop_frames")),
            speed=_parse_speed(c.get("speed")),
            is_final=is_final,
        )
