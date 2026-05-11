from __future__ import annotations

from pathlib import Path
from urllib.parse import urlparse

import yaml
from pydantic import ValidationError

from mockfeed.config.feed_config import AudioTrack, FeedConfig, OutputConfig, VideoConfig


class ConfigLoadError(Exception):
    """Raised when a config file cannot be loaded or is schema-invalid."""


def load_config_from_file(path: Path) -> FeedConfig:
    """Read *path*, parse YAML, and validate against :class:`FeedConfig`.

    Raises :class:`ConfigLoadError` with a human-readable message on any
    failure — missing file, YAML syntax error, or schema violation.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise ConfigLoadError(f"Config file not found: {path}")
    except OSError as exc:
        raise ConfigLoadError(f"Cannot read {path}: {exc}")

    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise ConfigLoadError(f"Invalid YAML in {path}:\n  {exc}")

    if not isinstance(data, dict):
        raise ConfigLoadError(
            f"{path} must contain a YAML mapping at the top level, "
            f"got {type(data).__name__}"
        )

    try:
        return FeedConfig.model_validate(data)
    except ValidationError as exc:
        lines = [f"Schema errors in {path}:"]
        for error in exc.errors():
            loc = " → ".join(str(x) for x in error["loc"])
            lines.append(f"  • {loc}: {error['msg']}")
        raise ConfigLoadError("\n".join(lines))


def merge_cli_overrides(config: FeedConfig, overrides: dict) -> FeedConfig:
    """Return a new :class:`FeedConfig` with *overrides* applied on top of *config*.

    *overrides* should contain only the keys the user explicitly provided.
    Accepted keys:

    * ``resolution``, ``codec``, ``bitrate_kbps``  → update ``video``
    * ``audio_track_count``                         → rebuild audio list with defaults
    * ``destination``                               → update ``output`` (protocol derived from URL)
    * ``duration_seconds``                          → top-level field

    Uses :meth:`~pydantic.BaseModel.model_copy` for the top-level merge;
    nested sub-models are reconstructed and re-validated before being passed in.
    """
    if not overrides:
        return config

    top: dict = {}

    # ---- video sub-model ---------------------------------------------------
    video_changes = {
        k: overrides[k]
        for k in ("resolution", "codec", "bitrate_kbps")
        if k in overrides
    }
    if video_changes:
        try:
            top["video"] = VideoConfig.model_validate(
                config.video.model_dump() | video_changes
            )
        except ValidationError as exc:
            _raise_override_error(exc)

    # ---- audio list --------------------------------------------------------
    if "audio_track_count" in overrides:
        top["audio"] = [AudioTrack() for _ in range(overrides["audio_track_count"])]

    # ---- output / destination ----------------------------------------------
    if "destination" in overrides:
        new_dest: str = overrides["destination"]
        try:
            top["output"] = OutputConfig(
                protocol=urlparse(new_dest).scheme,  # type: ignore[arg-type]
                destination=new_dest,
            )
        except ValidationError as exc:
            _raise_override_error(exc)

    # ---- duration ----------------------------------------------------------
    if "duration_seconds" in overrides:
        top["duration_seconds"] = overrides["duration_seconds"]

    return config.model_copy(update=top)


def _raise_override_error(exc: ValidationError) -> None:
    lines = ["CLI override produced an invalid config:"]
    for error in exc.errors():
        loc = " → ".join(str(x) for x in error["loc"])
        lines.append(f"  • {loc}: {error['msg']}")
    raise ConfigLoadError("\n".join(lines))
