from __future__ import annotations

from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import yaml
from pydantic import ValidationError

from mockfeed.config.feed_config import FeedConfig


class ConfigLoadError(Exception):
    """Raised when a config file cannot be loaded or is schema-invalid."""


# Descriptive fields in preset YAMLs that are not part of FeedConfig.
_PRESET_METADATA = frozenset({"name", "description"})


def format_validation_errors(exc: ValidationError) -> list[str]:
    """Return one readable ``field: message`` line per validation error."""
    lines: list[str] = []
    for error in exc.errors():
        loc = " → ".join(str(x) for x in error["loc"])
        msg = "Unknown field" if error["type"] == "extra_forbidden" else error["msg"]
        lines.append(f"{loc}: {msg}" if loc else msg)
    return lines


def load_config_from_file(path: Path) -> FeedConfig:
    """Read *path*, parse YAML, and validate against :class:`FeedConfig`.

    Raises :class:`ConfigLoadError` with a human-readable message on any
    failure — missing file, YAML syntax error, or schema violation.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise ConfigLoadError(f"Config file not found: {path}") from exc
    except OSError as exc:
        raise ConfigLoadError(f"Cannot read {path}: {exc}") from exc

    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise ConfigLoadError(f"Invalid YAML in {path}:\n  {exc}") from exc

    if not isinstance(data, dict):
        raise ConfigLoadError(
            f"{path} must contain a YAML mapping at the top level, got {type(data).__name__}"
        )

    # A preset YAML copied to a local file is a documented way to customise it.
    fields = {k: v for k, v in data.items() if k not in _PRESET_METADATA}  # type: ignore[misc]

    try:
        return FeedConfig.model_validate(fields)
    except ValidationError as exc:
        lines = [f"Schema errors in {path}:"]
        lines += [f"  • {line}" for line in format_validation_errors(exc)]
        raise ConfigLoadError("\n".join(lines)) from exc


def merge_cli_overrides(config: FeedConfig, overrides: dict[str, Any]) -> FeedConfig:
    """Return a new :class:`FeedConfig` with *overrides* applied on top of *config*.

    *overrides* should contain only the keys the user explicitly provided.
    Accepted keys:

    * ``resolution``, ``codec``, ``bitrate_kbps``  → update ``video``
    * ``audio_track_count``                         → truncate, or repeat the last track
    * ``destination``                               → update ``output`` (protocol derived from URL)
    * ``duration_seconds``                          → top-level field

    The merged result is validated as a whole, so overrides obey the same
    constraints as a config file.  Raises :class:`ConfigLoadError` on violation.
    """
    if not overrides:
        return config

    data = config.model_dump()

    for key in ("resolution", "codec", "bitrate_kbps"):
        if key in overrides:
            data["video"][key] = overrides[key]

    if "audio_track_count" in overrides:
        # Keep the configured tracks (codec, profile, language, ...) rather than
        # falling back to defaults, which would drop preset requirements.
        tracks = data["audio"]
        data["audio"] = [
            tracks[min(i, len(tracks) - 1)] for i in range(overrides["audio_track_count"])
        ]

    if "destination" in overrides:
        destination: str = overrides["destination"]
        # container is omitted so it is re-derived from the new protocol.
        data["output"] = {
            "protocol": urlparse(destination).scheme,
            "destination": destination,
        }

    if "duration_seconds" in overrides:
        data["duration_seconds"] = overrides["duration_seconds"]

    try:
        return FeedConfig.model_validate(data)
    except ValidationError as exc:
        lines = ["CLI override produced an invalid config:"]
        lines += [f"  • {line}" for line in format_validation_errors(exc)]
        raise ConfigLoadError("\n".join(lines)) from exc


def load_preset_config(preset_data: dict[str, Any], destination: str) -> FeedConfig:
    """Build a :class:`FeedConfig` from a preset dict, injecting *destination*.

    *preset_data* is the raw dict returned by
    :meth:`~mockfeed.presets.registry._PresetRegistry.get_preset`.  The
    ``name`` and ``description`` fields (present in preset YAMLs but not part
    of :class:`FeedConfig`) are stripped automatically.

    The protocol is always derived from *destination*'s URL scheme so that the
    user can redirect a preset to any supported transport (e.g. UDP for local
    smoke-testing an RTMP preset).  The :class:`OutputConfig` validator still
    rejects disallowed schemes and blocked IP ranges.

    Raises :class:`ConfigLoadError` on any schema violation.
    """
    data: dict[str, Any] = {k: v for k, v in preset_data.items() if k not in _PRESET_METADATA}
    protocol = urlparse(destination).scheme
    data["output"] = {"protocol": protocol, "destination": destination}

    try:
        return FeedConfig.model_validate(data)
    except ValidationError as exc:
        lines = ["Preset config is invalid:"]
        lines += [f"  • {line}" for line in format_validation_errors(exc)]
        raise ConfigLoadError("\n".join(lines)) from exc
