# mockfeed — Claude Code context

## What this is

A CLI tool that generates configurable synthetic test video feeds and pushes them to a destination
(RTMP, SRT, UDP). Built for a software engineer integrating with cloud video services (AWS
Elemental MediaLive, MediaConnect, IVS) who needs a realistic test input without writing FFmpeg
commands by hand or standing up infrastructure.

Pre-MVP. CLI only. No SaaS, no API, no auth, no payments. Built for the author's own use.

## Core principle

**The CLI must be more pleasant than writing FFmpeg by hand.** If a user could write the
equivalent FFmpeg command in under 60 seconds, this tool isn't saving them time. The two ways
it earns its keep:

1. **Cloud service presets** — encoding the non-obvious requirements of MediaLive/MediaConnect/IVS
   so the user doesn't have to dig through AWS docs.
2. **Sensible defaults + readable config** — YAML files that are easier to edit and version-control
   than shell history.

## Current state

Steps 1–7 of the build sequence are complete:

- Walking skeleton CLI (Typer, `mockfeed --help`, `mockfeed version`)
- FeedConfig schema + validation (Pydantic v2, URL/protocol validators)
- FFmpeg command builder (FeedConfig → `list[str]`)
- Runner + progress parsing (subprocess, SIGTERM/SIGKILL, `-progress pipe:2`)
- Push command + live terminal UI (Rich progress panel, Ctrl-C handling)
- Interactive mode (questionary arrow-key menus, guided config build)
- Config file loading, `validate` command, `--preset` flag, preset registry

**Step 8 is dogfooding.** Use the tool for real client work. Add features only when actual
need arises. Record every "I wish this did X" observation in `IDEAS.md`.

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

## Style and conventions

- **Type hints everywhere.** `from __future__ import annotations` at every file top.
- **Pyright strict mode** — no `Any` leakage, no ignored errors.
- **Pydantic v2 syntax** — `model_config`, `Field`, `Annotated`, `@field_validator`,
  `@model_validator`. No v1 patterns (`validator`, `root_validator`, `schema_extra`).
- **Format with `ruff format`, lint with `ruff check`.**
- **No `shell=True`** in any subprocess call. All FFmpeg invocations are arg lists.
- **No bare `except:`.** Always specify exception type.
- **All terminal output via `rich.console.Console`.** No `print()` in non-test code.
- **Logging via stdlib `logging`**, configured in the CLI entry point only.
- Tests live in `tests/` mirroring source tree. Integration tests marked
  `@pytest.mark.integration`.

## Security policy

- **Destination URL scheme whitelist:** only `rtmp`, `rtmps`, `srt`, `udp`. Reject `http`,
  `https`, `file`, `pipe`, `concat`, and anything else.
- **Blocked addresses:** `0.0.0.0` (broadcast risk) and `169.254.0.0/16` link-local (always
  misconfiguration for this tool).
- **Allowed addresses:** loopback `127.0.0.0/8` and RFC1918 private ranges (`10.x`,
  `172.16–31.x`, `192.168.x`) — local and LAN testing is a legitimate use case.
- **Duration cap:** 86400 seconds (24 hours) by default.
- **No `shell=True` ever.**
- **Preset comments:** never invent specific deep-link URLs. Cite verified-real URLs or use a
  documentation root. If a URL can't be verified, say so and link the root.

## Out of scope (not v1; revisit only if real usage demands it)

- More presets (Azure, GCP, Cloudflare Stream, Mux, IVS, WHIP) — add when needed for actual work
- File output (`--output ./test.ts`) for offline content generation
- Multi-resolution / ABR ladder output
- SCTE-35 marker insertion
- CEA-608/708 closed captions
- Burned-in overlays (timecode, custom text) — `OverlayConfig` model exists but is not wired up
- Loudness normalization (-23 LUFS / -24 LKFS)
- FastAPI / web server / database / auth / billing
- Docker for the tool itself (FFmpeg is a system dependency)
- PyPI packaging (use `uv tool install` from git for now)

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
