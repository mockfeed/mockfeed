from __future__ import annotations

import re
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import questionary
from pydantic import ValidationError
from rich.console import Console

from mockfeed.config.feed_config import AudioTrack, FeedConfig, OutputConfig, VideoConfig
from mockfeed.config.loaders import ConfigLoadError, load_config_from_file, load_preset_config
from mockfeed.config.validators import validate_destination_url
from mockfeed.output.reporter import render_config
from mockfeed.presets.registry import preset_registry

console = Console()

_DEFAULT_BITRATE: dict[str, int] = {
    "480p30": 1500,
    "720p30": 2500,
    "720p60": 4000,
    "1080p30": 5000,
    "1080p60": 8000,
}


def run_interactive_flow() -> FeedConfig | None:
    """Walk the user through interactive prompts and return a ready FeedConfig.

    Returns ``None`` if the user cancels at any point (Ctrl-C or "No" at confirm).
    """
    console.print()

    mode = questionary.select(
        "How do you want to configure this feed?",
        choices=[
            questionary.Choice("Build a custom feed", value="custom"),
            questionary.Choice("Use a preset", value="preset"),
            questionary.Choice("Load from config file", value="file"),
        ],
    ).ask()

    if mode is None:
        return None

    if mode == "preset":
        return _ask_preset_config()

    if mode == "file":
        return _ask_file_config()

    return _ask_custom_config()


# ---------------------------------------------------------------------------
# Preset config flow
# ---------------------------------------------------------------------------


def _ask_preset_config() -> FeedConfig | None:
    presets = preset_registry.list_presets()
    if not presets:
        console.print("[yellow]No presets available.[/yellow]")
        return None

    choices = [questionary.Choice(f"{m.name}  —  {m.description}", value=m.name) for m in presets]

    name = questionary.select("Choose a preset:", choices=choices).ask()
    if name is None:
        return None

    preset_data = preset_registry.get_preset(name)
    _output: Any = preset_data.get("output")
    _proto: Any = _output.get("protocol", "rtmp") if _output else "rtmp"
    protocol: str = _proto if isinstance(_proto, str) else "rtmp"

    console.print()
    destination = questionary.text(
        "Destination URL:",
        validate=_dest_validator(protocol),
    ).ask()
    if destination is None:
        return None

    duration = _ask_duration()
    if duration is _CANCELLED:
        return None

    try:
        config = load_preset_config(preset_data, destination)
    except ConfigLoadError as exc:
        console.print(f"\n[bold red]Preset config error:[/bold red] {exc}")
        return None

    # Apply user's duration choice on top of the preset default.
    config = config.model_copy(update={"duration_seconds": duration})

    console.print()
    console.print(render_config(config))

    confirmed = questionary.confirm("Start feed?", default=True).ask()
    if not confirmed:
        return None

    return config


# ---------------------------------------------------------------------------
# File config flow
# ---------------------------------------------------------------------------


def _ask_file_config() -> FeedConfig | None:
    while True:
        path_str = questionary.text(
            "Config file path:",
            default="./feed.yaml",
            validate=_path_validator,
        ).ask()
        if path_str is None:
            return None

        try:
            config = load_config_from_file(Path(path_str))
        except ConfigLoadError as exc:
            console.print(f"\n[bold red]Error loading config:[/bold red]\n{exc}\n")
            retry = questionary.confirm("Try a different path?", default=True).ask()
            if not retry:
                return None
            continue

        console.print()
        console.print(render_config(config))

        confirmed = questionary.confirm("Start feed?", default=True).ask()
        if not confirmed:
            return None

        return config


# ---------------------------------------------------------------------------
# Custom config flow
# ---------------------------------------------------------------------------


def _ask_custom_config() -> FeedConfig | None:
    console.print()

    # Resolution
    resolution = questionary.select(
        "Resolution:",
        choices=["480p30", "720p30", "720p60", "1080p30", "1080p60"],
        default="1080p30",
    ).ask()
    if resolution is None:
        return None

    # Codec
    codec = questionary.select(
        "Video codec:",
        choices=[
            questionary.Choice("H.264 (h264) — most compatible", value="h264"),
            questionary.Choice("H.265 / HEVC (hevc) — better compression", value="hevc"),
        ],
    ).ask()
    if codec is None:
        return None

    # Bitrate
    default_bitrate = str(_DEFAULT_BITRATE.get(resolution, 5000))
    raw_bitrate = questionary.text(
        "Video bitrate (kbps):",
        default=default_bitrate,
        validate=_bitrate_validator,
    ).ask()
    if raw_bitrate is None:
        return None
    bitrate = int(raw_bitrate)

    # Audio track count
    raw_count = questionary.text(
        "Number of audio tracks:",
        default="1",
        validate=_track_count_validator,
    ).ask()
    if raw_count is None:
        return None
    track_count = int(raw_count)

    # Per-track prompts
    audio_tracks: list[AudioTrack] = []
    for i in range(track_count):
        track = _ask_audio_track(i, track_count)
        if track is None:
            return None
        audio_tracks.append(track)

    console.print()

    # Protocol (RTMP's FLV container carries a single audio track)
    rtmp_disabled = "one audio track only" if track_count > 1 else None
    protocol = questionary.select(
        "Output protocol:",
        choices=[
            questionary.Choice(
                "RTMP  — live streaming, most cloud services",
                value="rtmp",
                disabled=rtmp_disabled,
            ),
            questionary.Choice("RTMPS — RTMP over TLS", value="rtmps", disabled=rtmp_disabled),
            questionary.Choice("SRT   — Secure Reliable Transport", value="srt"),
            questionary.Choice("UDP   — raw UDP (local / LAN testing)", value="udp"),
        ],
    ).ask()
    if protocol is None:
        return None

    # Destination URL
    destination = questionary.text(
        "Destination URL:",
        validate=_dest_validator(protocol),
    ).ask()
    if destination is None:
        return None

    # Duration
    duration = _ask_duration()
    if duration is _CANCELLED:
        return None

    # Build + validate config
    try:
        config = FeedConfig(
            video=VideoConfig(
                resolution=resolution,  # type: ignore[arg-type]
                codec=codec,  # type: ignore[arg-type]
                bitrate_kbps=bitrate,
            ),
            audio=audio_tracks,
            output=OutputConfig(
                protocol=protocol,  # type: ignore[arg-type]
                destination=destination,
            ),
            duration_seconds=duration,  # type: ignore[arg-type]
        )
    except ValidationError as exc:
        console.print(f"\n[bold red]Configuration error:[/bold red] {exc}")
        return None

    # Summary + confirm
    console.print()
    console.print(render_config(config))

    confirmed = questionary.confirm("Start feed?", default=True).ask()
    if not confirmed:
        return None

    return config


def _ask_audio_track(index: int, total: int) -> AudioTrack | None:
    label = f"Audio track {index + 1}" + (f" of {total}" if total > 1 else "")
    console.print(f"\n  [dim]{label}[/dim]")

    codec = questionary.select(
        "  Codec:",
        choices=[
            questionary.Choice("AAC (most compatible)", value="aac"),
            questionary.Choice("AC-3 (Dolby Digital)", value="ac3"),
            questionary.Choice("MP2", value="mp2"),
        ],
    ).ask()
    if codec is None:
        return None

    channels = questionary.select(
        "  Channels:",
        choices=[
            questionary.Choice("2  (stereo)", value=2),
            questionary.Choice("1  (mono)", value=1),
            questionary.Choice("6  (5.1 surround)", value=6),
        ],
    ).ask()
    if channels is None:
        return None

    language = questionary.text(
        "  Language code (ISO 639-2):",
        default="und",
        validate=_language_validator,
    ).ask()
    if language is None:
        return None

    return AudioTrack(codec=codec, channels=channels, language=language)  # type: ignore[arg-type]


# Sentinel so _ask_duration can return None (until stopped) without being
# confused with a cancellation.
_CANCELLED = object()


def _ask_duration() -> int | None | object:
    """Return seconds (int), None for "until stopped", or _CANCELLED."""
    raw = questionary.select(
        "Feed duration:",
        choices=[
            questionary.Choice("10 minutes", value=600),
            questionary.Choice("1 minute", value=60),
            questionary.Choice("30 minutes", value=1800),
            questionary.Choice("1 hour", value=3600),
            questionary.Choice("Until stopped (Ctrl-C)", value="until_stopped"),
            questionary.Choice("Custom...", value="custom"),
        ],
    ).ask()

    if raw is None:
        return _CANCELLED

    if raw == "until_stopped":
        return None

    if raw == "custom":
        raw_custom = questionary.text(
            "Duration in seconds (10–86400):",
            validate=_duration_validator,
        ).ask()
        if raw_custom is None:
            return _CANCELLED
        return int(raw_custom)

    return raw  # int from the preset choices


# ---------------------------------------------------------------------------
# Validators  (module-level so tests can import and unit-test them directly)
# ---------------------------------------------------------------------------


def _path_validator(value: str) -> bool | str:
    p = Path(value)
    if not p.exists():
        return f"File not found: {value}"
    if not p.is_file():
        return f"Not a file: {value}"
    return True


def _bitrate_validator(value: str) -> bool | str:
    try:
        n = int(value)
    except ValueError:
        return "Please enter a whole number"
    if 500 <= n <= 20000:
        return True
    return "Must be between 500 and 20 000 kbps"


def _track_count_validator(value: str) -> bool | str:
    try:
        n = int(value)
    except ValueError:
        return "Please enter a whole number"
    if 1 <= n <= 8:
        return True
    return "Must be between 1 and 8"


def _duration_validator(value: str) -> bool | str:
    try:
        n = int(value)
    except ValueError:
        return "Please enter a whole number"
    if 10 <= n <= 86400:
        return True
    return "Must be between 10 and 86 400 seconds"


def _language_validator(value: str) -> bool | str:
    if re.match(r"^[a-z]{2,3}$", value):
        return True
    return "Must be a 2- or 3-letter lowercase ISO 639 code (e.g. 'eng', 'und')"


def _dest_validator(protocol: str):
    def validate(value: str) -> bool | str:
        try:
            validate_destination_url(value)
        except ValueError as exc:
            return str(exc)
        scheme = urlparse(value).scheme
        if scheme != protocol:
            return (
                f"URL scheme '{scheme}' must match the selected protocol "
                f"'{protocol}' — try {protocol}://..."
            )
        return True

    return validate
