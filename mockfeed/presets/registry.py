from __future__ import annotations

from dataclasses import dataclass
from importlib.resources import files
from typing import Any, cast

import yaml


@dataclass(frozen=True)
class PresetMetadata:
    name: str
    description: str


class PresetRegistry:
    """Lazy-loading registry of bundled preset YAML files.

    Scans the ``mockfeed.presets`` package directory once on first access
    and caches results.  Callers use the module-level ``preset_registry``
    singleton.
    """

    def __init__(self) -> None:
        self._data: dict[str, dict[str, Any]] = {}
        self._raw: dict[str, str] = {}
        self._metadata: list[PresetMetadata] = []
        self._loaded = False

    def _load(self) -> None:
        if self._loaded:
            return
        preset_pkg = files("mockfeed.presets")
        for resource in sorted(preset_pkg.iterdir(), key=lambda r: r.name):
            if not resource.name.endswith(".yaml"):
                continue
            text = resource.read_text(encoding="utf-8")
            raw = yaml.safe_load(text)
            if not isinstance(raw, dict):
                continue
            data = cast(dict[str, Any], raw)
            name: str = str(data.get("name") or resource.name.removesuffix(".yaml"))
            raw_desc = str(data.get("description", ""))
            short_desc = raw_desc.strip().split("\n")[0]
            self._data[name] = data
            self._raw[name] = text
            self._metadata.append(PresetMetadata(name=name, description=short_desc))
        self._loaded = True

    def list_presets(self) -> list[PresetMetadata]:
        """Return a sorted list of all available preset metadata."""
        self._load()
        return list(self._metadata)

    def get_preset(self, name: str) -> dict[str, Any]:
        """Return the raw parsed dict for *name*.

        Raises :class:`KeyError` with a helpful message if *name* is not found.
        """
        self._load()
        if name not in self._data:
            available = ", ".join(sorted(self._data))
            raise KeyError(f"Unknown preset '{name}'. Available: {available}")
        return self._data[name]

    def get_preset_raw(self, name: str) -> str:
        """Return the raw YAML text for *name* (preserves comments).

        Raises :class:`KeyError` if *name* is not found.
        """
        self._load()
        if name not in self._raw:
            available = ", ".join(sorted(self._raw))
            raise KeyError(f"Unknown preset '{name}'. Available: {available}")
        return self._raw[name]


preset_registry = PresetRegistry()
