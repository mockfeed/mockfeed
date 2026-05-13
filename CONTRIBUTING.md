# Contributing to mockfeed

This document describes the project's structure, conventions, and security policies. It serves both human contributors and AI assistants (Claude Code, Cursor, etc.) working on the codebase.

---

## What this is

mockfeed is a CLI tool that generates configurable synthetic test video feeds and pushes them to network ingest endpoints (RTMP, SRT, UDP). It targets software engineers integrating with cloud video services such as AWS Elemental MediaLive, MediaConnect, and IVS, who need a working test feed without writing FFmpeg commands from scratch or standing up separate infrastructure.

## Getting started for contributors

**Prerequisites:** Python 3.13+, FFmpeg 6.0+, and [uv](https://docs.astral.sh/uv/).

```bash
# Install FFmpeg
brew install ffmpeg          # macOS
sudo apt install ffmpeg      # Ubuntu / Debian

# Clone and set up
git clone https://github.com/IsrajurRahman/mockfeed.git
cd mockfeed
make install         # set up dev environment (venv + dependencies)
uv tool install -e . # install mockfeed CLI globally (editable)
mockfeed --help      # verify
```

**Running tests:**

```bash
make test                    # unit tests
uv run pytest -m integration # integration tests (runs real FFmpeg, slower)
```

**Lint and format:**

```bash
make lint                    # ruff check + pyright strict
make format                  # ruff format + autofix
```

Bug reports and pull requests are welcome via [GitHub Issues](https://github.com/IsrajurRahman/mockfeed/issues).

---

## Core principle

**The CLI must be more pleasant than writing FFmpeg by hand.** If a user could write the equivalent FFmpeg command in under 60 seconds, this tool isn't saving them time. The two ways it earns its keep:

1. **Cloud service presets** — encoding the non-obvious requirements of MediaLive/MediaConnect/IVS so the user doesn't have to dig through AWS docs.
2. **Sensible defaults + readable config** — YAML files that are easier to edit and version-control than shell history.

---

## Tech stack

| Layer | Choice |
|---|---|
| Language | Python 3.13+ |
| CLI framework | Typer (Click-based, type-hint native) |
| Config validation | Pydantic v2 |
| Config files | YAML (PyYAML) |
| Interactive prompts | questionary |
| FFmpeg interface | `subprocess.Popen` with arg lists — no `shell=True` ever |
| Terminal output | `rich` — all output through `rich.console.Console`, no bare `print()` |
| Package manager | uv |
| Testing | pytest |

---

## How to find things

| What | Where |
|---|---|
| Config schema (FeedConfig, VideoConfig, AudioTrack, OutputConfig) | `mockfeed/config/feed_config.py` |
| YAML loading, preset merging, CLI override merging | `mockfeed/config/loaders.py` |
| URL/address validation | `mockfeed/config/validators.py` |
| FFmpeg command builder | `mockfeed/ffmpeg/command_builder.py` |
| FFmpeg runner + signal handling | `mockfeed/ffmpeg/runner.py` |
| Progress parser (fps/bitrate from stderr) | `mockfeed/ffmpeg/progress_parser.py` |
| Rich terminal display | `mockfeed/output/reporter.py` |
| CLI commands | `mockfeed/cli.py` |
| Interactive flow | `mockfeed/interactive.py` |
| Preset YAML files | `mockfeed/presets/*.yaml` |
| Preset registry (discovery, lookup) | `mockfeed/presets/registry.py` |
| Unit tests | `tests/unit/` |
| Integration tests (real FFmpeg) | `tests/integration/` |
| Example configs | `examples/` |

---

## Style and conventions

- **Type hints everywhere.** `from __future__ import annotations` at every file top.
- **Pyright strict mode** — no `Any` leakage, no ignored errors.
- **Pydantic v2 syntax** — `model_config`, `Field`, `Annotated`, `@field_validator`, `@model_validator`. No v1 patterns (`validator`, `root_validator`, `schema_extra`).
- **Format with `ruff format`, lint with `ruff check`.**
- **No `shell=True`** in any subprocess call. All FFmpeg invocations are arg lists.
- **No bare `except:`.** Always specify exception type.
- **All terminal output via `rich.console.Console`.** No `print()` in non-test code.
- **Logging via stdlib `logging`**, configured in the CLI entry point only.
- Tests live in `tests/` mirroring source tree. Integration tests marked `@pytest.mark.integration`.

---

## Security policy

- **Destination URL scheme whitelist:** only `rtmp`, `rtmps`, `srt`, `udp`. Reject `http`, `https`, `file`, `pipe`, `concat`, and anything else.
- **Blocked addresses:** `0.0.0.0` (broadcast risk) and `169.254.0.0/16` link-local (always misconfiguration for this tool).
- **Allowed addresses:** loopback `127.0.0.0/8` and RFC1918 private ranges (`10.x`, `172.16-31.x`, `192.168.x`) — local and LAN testing is a legitimate use case.
- **Duration cap:** 86400 seconds (24 hours) by default.
- **No `shell=True` ever.**
- **Preset comments:** never invent specific deep-link documentation URLs. Cite verified-real URLs or use a documentation root. If a URL cannot be verified, say so and link the root.

---

## Not currently implemented

- Additional presets (Azure Media Services, GCP Live Stream API, Cloudflare Stream, Mux, AWS IVS, WHIP)
- File output (`--output ./test.ts`) for offline content generation
- Multi-resolution / ABR ladder output
- SCTE-35 marker insertion
- CEA-608/708 closed captions
- Burned-in overlays (timecode, custom text) — `OverlayConfig` model exists but is not wired up
- Loudness normalization (-23 LUFS / -24 LKFS)
- Web server, database, or HTTP API
- Docker packaging for the tool itself (FFmpeg is a system dependency)
- PyPI distribution (install via `uv tool install` from git)

---

## Glossary

| Term | Meaning |
|---|---|
| Feed | One FFmpeg invocation pushing to a destination |
| Preset | A named YAML config template for a specific cloud video service |
| GOP | Group of Pictures — the keyframe interval. Matters for ABR repackaging: downstream packagers need keyframes to align segment boundaries. |
| ABR | Adaptive Bitrate — serving multiple quality renditions; cloud services repackage the ingest feed into HLS/DASH ladders. |
| IDR frame | Instantaneous Decoder Refresh — a keyframe that allows a decoder to start without prior context. |
| B-frame | Bidirectional predicted frame — references both past and future frames. Adds latency because the decoder must buffer the full GOP. Set `bframes: 0` for low-latency live. |
| AAC-LC | AAC Low Complexity profile (`aac_low`). Required by AWS Elemental services. |
| MPEG-TS | MPEG Transport Stream — container used for SRT and UDP delivery. |
| FLV | Flash Video container — required for RTMP. |
| RTMP_PUSH | MediaLive input type for RTMP ingest. The channel exposes a primary and backup URL. |
| SRT listener | SRT mode where the receiver opens a port and waits. mockfeed acts as the SRT *caller* and connects outbound. |
| MediaLive | AWS Elemental MediaLive — cloud live video processing service. |
| MediaConnect | AWS MediaConnect — managed live video transport service (contribution feeds). |
| IVS | Amazon Interactive Video Service — managed low-latency live streaming. |

---

## Working with AI assistants

This document is structured to serve as project context for AI coding assistants. When starting a session with Claude Code, Cursor, or a similar tool:

```
Read CONTRIBUTING.md, then [your task].
```

For work that requires internal project state (current status, recent decisions, dogfooding observations, what not to build next), also read `PROJECT_MEMORY.md` — it is gitignored and stays private:

```
Read PROJECT_MEMORY.md first, then CONTRIBUTING.md, then [your task].
```
