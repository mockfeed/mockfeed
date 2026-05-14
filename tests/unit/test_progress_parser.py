from __future__ import annotations

import pytest

from mockfeed.ffmpeg.progress_parser import (
    ProgressEvent,
    ProgressParser,
    _parse_bitrate,
    _parse_speed,
)

# ---------------------------------------------------------------------------
# Synthetic FFmpeg progress block (copy of real -progress pipe:2 output)
# ---------------------------------------------------------------------------

_BLOCK_1 = """\
fps=29.97
bitrate=5002.8kbits/s
total_size=1876032
out_time_ms=3000000
out_time_us=3000000
out_time=00:00:03.000000
dup_frames=0
drop_frames=0
speed=1.00x
progress=continue
""".strip().splitlines()

_BLOCK_2 = """\
fps=30.00
bitrate=4998.1kbits/s
total_size=3752064
out_time_ms=6000000
out_time_us=6000000
out_time=00:00:06.000000
dup_frames=0
drop_frames=2
speed=1.01x
progress=end
""".strip().splitlines()

# Block where many fields are N/A (e.g. very early in encoding)
_BLOCK_NA = """\
fps=0.00
bitrate=N/A
out_time_ms=0
out_time_us=0
out_time=00:00:00.000000
dup_frames=0
drop_frames=0
speed=N/A
progress=continue
""".strip().splitlines()


def _feed_block(parser: ProgressParser, block: list[str]) -> ProgressEvent | None:
    event: ProgressEvent | None = None
    for line in block:
        result = parser.feed_line(line)
        if result is not None:
            event = result
    return event


# ---------------------------------------------------------------------------
# ProgressParser — basic event emission
# ---------------------------------------------------------------------------


class TestProgressParserBasic:
    def test_no_event_before_progress_line(self) -> None:
        p = ProgressParser()
        for line in _BLOCK_1[:-1]:  # all lines except the progress=continue
            assert p.feed_line(line) is None

    def test_event_on_progress_continue(self) -> None:
        p = ProgressParser()
        event = _feed_block(p, _BLOCK_1)
        assert event is not None
        assert event.is_final is False

    def test_event_on_progress_end(self) -> None:
        p = ProgressParser()
        event = _feed_block(p, _BLOCK_2)
        assert event is not None
        assert event.is_final is True

    def test_ignores_non_kv_lines(self) -> None:
        p = ProgressParser()
        assert p.feed_line("") is None
        assert p.feed_line("  ") is None
        assert p.feed_line("frame=  120 fps= 30") is None  # no '=' so ignored
        assert p.feed_line("[libx264 @ 0x55a1b2c] some log output") is None

    def test_state_reset_after_event(self) -> None:
        p = ProgressParser()
        _feed_block(p, _BLOCK_1)
        # After emitting block 1, internal state should be cleared.
        # Feeding block 2 should produce a correct independent event.
        event2 = _feed_block(p, _BLOCK_2)
        assert event2 is not None
        assert event2.out_time_ms == 6000000
        assert event2.drop_frames == 2


# ---------------------------------------------------------------------------
# ProgressParser — field values
# ---------------------------------------------------------------------------


class TestProgressParserFields:
    def test_fps_parsed(self) -> None:
        p = ProgressParser()
        event = _feed_block(p, _BLOCK_1)
        assert event is not None
        assert event.fps == pytest.approx(29.97)

    def test_bitrate_parsed(self) -> None:
        p = ProgressParser()
        event = _feed_block(p, _BLOCK_1)
        assert event is not None
        assert event.bitrate_kbps == pytest.approx(5002.8)

    def test_out_time_ms_parsed(self) -> None:
        p = ProgressParser()
        event = _feed_block(p, _BLOCK_1)
        assert event is not None
        assert event.out_time_ms == 3000000

    def test_dup_frames_parsed(self) -> None:
        p = ProgressParser()
        event = _feed_block(p, _BLOCK_1)
        assert event is not None
        assert event.dup_frames == 0

    def test_drop_frames_parsed(self) -> None:
        p = ProgressParser()
        event = _feed_block(p, _BLOCK_2)
        assert event is not None
        assert event.drop_frames == 2

    def test_speed_parsed(self) -> None:
        p = ProgressParser()
        event = _feed_block(p, _BLOCK_2)
        assert event is not None
        assert event.speed == pytest.approx(1.01)

    def test_na_bitrate_is_none(self) -> None:
        p = ProgressParser()
        event = _feed_block(p, _BLOCK_NA)
        assert event is not None
        assert event.bitrate_kbps is None

    def test_na_speed_is_none(self) -> None:
        p = ProgressParser()
        event = _feed_block(p, _BLOCK_NA)
        assert event is not None
        assert event.speed is None

    def test_zero_fps(self) -> None:
        p = ProgressParser()
        event = _feed_block(p, _BLOCK_NA)
        assert event is not None
        assert event.fps == pytest.approx(0.0)


# ---------------------------------------------------------------------------
# ProgressParser — multiple consecutive blocks
# ---------------------------------------------------------------------------


class TestProgressParserMultipleBlocks:
    def test_two_blocks_independent(self) -> None:
        p = ProgressParser()
        e1 = _feed_block(p, _BLOCK_1)
        e2 = _feed_block(p, _BLOCK_2)
        assert e1 is not None and e2 is not None
        assert e1.out_time_ms == 3000000
        assert e2.out_time_ms == 6000000
        assert e1.is_final is False
        assert e2.is_final is True

    def test_second_block_drop_frames_independent(self) -> None:
        p = ProgressParser()
        e1 = _feed_block(p, _BLOCK_1)
        e2 = _feed_block(p, _BLOCK_2)
        # Block 1 had drop_frames=0, block 2 had drop_frames=2.
        assert e1 is not None
        assert e1.drop_frames == 0
        assert e2 is not None
        assert e2.drop_frames == 2

    def test_log_lines_between_blocks_ignored(self) -> None:
        p = ProgressParser()
        e1 = _feed_block(p, _BLOCK_1)
        # Simulate FFmpeg log lines appearing between blocks
        p.feed_line("[libx264 @ 0x55a] profile High, level 4.0")
        p.feed_line("Output #0, mpegts, to '/tmp/test.ts':")
        e2 = _feed_block(p, _BLOCK_2)
        assert e1 is not None
        assert e2 is not None
        assert e2.fps == pytest.approx(30.0)


# ---------------------------------------------------------------------------
# ProgressParser — empty / degenerate blocks
# ---------------------------------------------------------------------------


class TestProgressParserEdgeCases:
    def test_empty_block_returns_event_with_none_fields(self) -> None:
        p = ProgressParser()
        event = p.feed_line("progress=continue")
        assert event is not None
        assert event.fps is None
        assert event.bitrate_kbps is None
        assert event.out_time_ms is None

    def test_unknown_keys_ignored(self) -> None:
        p = ProgressParser()
        p.feed_line("total_size=1876032")
        p.feed_line("out_time=00:00:01.000000")
        event = p.feed_line("progress=continue")
        assert event is not None
        # Fields we don't surface should not crash the parser
        assert event.fps is None

    def test_value_with_equals_sign(self) -> None:
        # A value that itself contains '=' should not confuse partition().
        p = ProgressParser()
        p.feed_line("fps=30")
        p.feed_line("some_complex_key=value=with=equals")
        event = p.feed_line("progress=continue")
        assert event is not None
        assert event.fps == pytest.approx(30.0)


# ---------------------------------------------------------------------------
# Helper function unit tests
# ---------------------------------------------------------------------------


class TestParseHelpers:
    @pytest.mark.parametrize(
        "raw,expected",
        [
            ("5002.8kbits/s", 5002.8),
            ("128.0kbits/s", 128.0),
            ("0.0kbits/s", 0.0),
            ("N/A", None),
            (None, None),
            ("", None),
        ],
    )
    def test_parse_bitrate(self, raw: str | None, expected: float | None) -> None:
        result = _parse_bitrate(raw)
        if expected is None:
            assert result is None
        else:
            assert result == pytest.approx(expected)

    @pytest.mark.parametrize(
        "raw,expected",
        [
            ("1.02x", 1.02),
            ("0.50x", 0.50),
            ("10.0x", 10.0),
            ("N/A", None),
            (None, None),
            ("", None),
        ],
    )
    def test_parse_speed(self, raw: str | None, expected: float | None) -> None:
        result = _parse_speed(raw)
        if expected is None:
            assert result is None
        else:
            assert result == pytest.approx(expected)
