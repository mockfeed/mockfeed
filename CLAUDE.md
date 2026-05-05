# mockfeed — CLI tool for generating test video feeds

## What this is

A command-line tool that generates configurable test video feeds and pushes them to a destination (RTMP, SRT, UDP). Designed for software engineers integrating with cloud video services (AWS Elemental MediaLive, MediaConnect, IVS; Azure Media Services; GCP Live Stream API) who need realistic test inputs without writing FFmpeg commands by hand or standing up infrastructure.

The tool wraps FFmpeg with a clean config interface and a library of presets matched to specific cloud video service requirements.

## Product status

Pre-MVP. CLI tool only. No SaaS, no API, no auth, no payments. Built for the author's own use first; productization considered later if it proves useful.

## Core principle

**The CLI must be more pleasant than writing FFmpeg by hand.** If a user could write the equivalent FFmpeg command in under 60 seconds, this tool isn't saving them time. The two ways we earn our keep:

1. **Cloud service presets** — encoding the not-obvious requirements of MediaLive/MediaConnect/IVS/etc. so the user doesn't have to dig through AWS docs.
2. **Sensible defaults + readable config** — YAML files that are easier to edit and version-control than shell history.

If neither of these provides clear value over `ffmpeg -f lavfi -i ...`, the tool has no reason to exist.

## Target user (single user for now: the author)

Software engineer working on cloud video integration. Comfortable with terminal, Docker, AWS CLI. Not a broadcast video expert. Wants to type one command and have a feed pushing to their MediaLive/MediaConnect endpoint within seconds.

Concrete scenarios the tool must handle smoothly:

- "Push a 1080p H.264 RTMP feed to my MediaLive RTMP_PUSH input for 10 minutes."
- "Push an SRT caller feed to my MediaConnect flow for testing failover."
- "Generate a feed with two audio tracks (English + Spanish) and burned-in timecode for QA."
- "Generate the same feed I generated yesterday but at a different bitrate."

## Tech stack

| Layer | Choice | Reason |
|---|---|---|
| Language | Python 3.13+ | Fast to write, good FFmpeg subprocess libraries, ecosystem familiar to author |
| CLI framework | Typer | Built on Click, type-hint native, great help output, pairs with Pydantic |
| Config validation | Pydantic v2 | Same models work for CLI args, config files, and (later) HTTP API |
| Config files | YAML (PyYAML) | More readable than JSON, supports comments, video engineers expect it |
| Interactive prompts | questionary | Arrow-key menus, multi-select, validated input; pairs cleanly with Typer |
| FFmpeg interface | `subprocess.Popen` with arg lists | Maximum control, no shell injection, works for every codec/protocol |
| Package manager | `uv` | Fast, modern, single tool for venv + deps + scripts |
| Testing | pytest | Standard |
| Distribution | `uv tool install` from git, later PyPI | One-line install, no Docker required for end user |

Things deliberately NOT in scope:

- No FastAPI, no web server, no database
- No auth, no users, no tiers
- No Stripe, no billing
- No Docker for the tool itself (FFmpeg is a system dependency)
- No nginx-rtmp receiver — users have real cloud endpoints to test against

## Repository layout

```
mockfeed/
├── CLAUDE.md                       # this file
├── README.md
├── pyproject.toml
├── uv.lock
├── .gitignore
├── .python-version
├── Makefile
├── mockfeed/
│   ├── __init__.py
│   ├── __main__.py                 # entry point: `python -m mockfeed`
│   ├── cli.py                      # Typer app, command definitions
│   ├── interactive.py              # questionary-based interactive flow
│   ├── config/
│   │   ├── __init__.py
│   │   ├── feed_config.py          # Pydantic models for feed configuration
│   │   ├── loaders.py              # load YAML, merge with CLI args
│   │   └── validators.py           # SSRF check, port validation, etc.
│   ├── presets/
│   │   ├── __init__.py
│   │   ├── registry.py             # preset lookup by name
│   │   ├── aws_medialive.yaml
│   │   ├── aws_mediaconnect.yaml
│   │   ├── aws_ivs.yaml
│   │   ├── azure_media_services.yaml
│   │   └── gcp_live_stream.yaml
│   ├── ffmpeg/
│   │   ├── __init__.py
│   │   ├── command_builder.py      # FeedConfig → list[str] of FFmpeg args
│   │   ├── runner.py               # subprocess.Popen + supervision
│   │   └── progress_parser.py      # parse FFmpeg stderr for fps/bitrate/duration
│   └── output/
│       ├── __init__.py
│       └── reporter.py             # rich-based progress display in terminal
├── tests/
│   ├── unit/
│   │   ├── test_command_builder.py # the most important test file
│   │   ├── test_config_validation.py
│   │   └── test_preset_registry.py
│   └── integration/
│       └── test_real_ffmpeg.py     # actually runs ffmpeg with -t 5
└── examples/
    ├── medialive_rtmp.yaml
    ├── mediaconnect_srt.yaml
    └── two_audio_tracks.yaml
```

## Usage shape (what the user types)

The CLI should support four usage modes, in order of complexity:

### Mode 1: interactive (default when run with no args)

```
mockfeed
```

Walks the user through choosing a preset (or building a custom config), entering a destination, picking duration, then starts the feed. Uses `questionary` for arrow-key menus and validated text input. This is the entry point for new users and the "I just want to push a feed quickly" case.

Flow:
1. Pick mode: preset / custom build / load from file
2. If preset: select from list (arrow keys), enter destination URL, optionally customize defaults
3. If custom: walk through resolution → codec → bitrate → audio tracks (count + per-track config) → protocol → destination → duration
4. Confirmation screen showing the resolved config
5. Start feed with live progress display

Sensible defaults at every step so the user can hit Enter through most prompts.

### Mode 2: preset + flags (non-interactive)

```
mockfeed push --preset aws-medialive-rtmp --destination rtmp://x.medialive.amazonaws.com/live/streamkey
```

Defaults from the preset, override only what's necessary. This is the 80% case.

### Mode 3: config file

```
mockfeed push --config ./examples/medialive_rtmp.yaml
```

For repeatable feeds, version-controlled, shareable with teammates.

### Mode 4: full CLI flags

```
mockfeed push \
  --resolution 1080p30 \
  --codec h264 \
  --bitrate 5000 \
  --audio-tracks 2 \
  --duration 600 \
  --destination rtmp://...
```

For one-off experimentation. Anything in CLI flags overrides config file values.

### Other commands

```
mockfeed presets list                    # show all available presets
mockfeed presets show aws-medialive-rtmp # show a preset's full config
mockfeed validate ./my-config.yaml       # check config without running
mockfeed version
```

## The central abstraction: FeedConfig

`mockfeed/config/feed_config.py` is the heart of the project. Pydantic v2 model that:

1. Validates configuration from any source (CLI args, YAML file, preset)
2. Gets passed unchanged to the command builder
3. Is the contract between input parsing and FFmpeg execution

Rough shape (refine during implementation):

```python
class VideoConfig(BaseModel):
    resolution: Literal["480p30", "720p30", "720p60", "1080p30", "1080p60"]
    codec: Literal["h264", "hevc"]
    bitrate_kbps: int = Field(ge=500, le=20000)
    pattern: Literal["smptebars", "testsrc2", "mandelbrot", "color"] = "smptebars"
    preset: Literal["ultrafast", "veryfast", "fast", "medium"] = "veryfast"
    keyframe_interval_seconds: int = 2  # GOP size; matters for ABR

class AudioTrack(BaseModel):
    codec: Literal["aac", "ac3", "mp2"] = "aac"
    channels: Literal[1, 2, 6] = 2
    sample_rate: Literal[44100, 48000] = 48000
    bitrate_kbps: int = 128
    source: Literal["sine_1khz", "silence", "pink_noise"] = "sine_1khz"
    language: str = "und"  # ISO 639-2

class OverlayConfig(BaseModel):
    timecode: bool = False
    text: str | None = None

class OutputConfig(BaseModel):
    protocol: Literal["rtmp", "rtmps", "srt", "udp"]
    destination: str  # full URL, validated separately
    container: Literal["flv", "mpegts"] | None = None  # auto-derived from protocol if None

class FeedConfig(BaseModel):
    video: VideoConfig
    audio: list[AudioTrack] = Field(min_length=1, max_length=8, default_factory=lambda: [AudioTrack()])
    overlays: OverlayConfig = Field(default_factory=OverlayConfig)
    output: OutputConfig
    duration_seconds: int | None = Field(default=None, ge=10, le=86400)  # None = until killed
```

## Cloud service presets — the actual product value

Presets are YAML files that encode the non-obvious requirements of each cloud service. The user picks a preset by name; the tool merges preset + CLI overrides into a FeedConfig.

Each preset must answer: "What does this specific cloud service want as input, exactly?"

Example: `aws_medialive_rtmp.yaml`

```yaml
name: aws-medialive-rtmp
description: |
  RTMP_PUSH input for AWS Elemental MediaLive.
  Defaults align with MediaLive's documented input requirements:
  H.264 baseline/main profile, AAC-LC audio, 2-second GOP for ABR.

video:
  resolution: 1080p30
  codec: h264
  bitrate_kbps: 5000
  pattern: smptebars
  preset: veryfast
  keyframe_interval_seconds: 2  # MediaLive ABR requires 2s alignment

audio:
  - codec: aac
    channels: 2
    sample_rate: 48000
    bitrate_kbps: 128
    source: sine_1khz
    language: eng

output:
  protocol: rtmp
  container: flv

# User must provide --destination at runtime.
# Format: rtmp://<input-url-from-medialive>/<app>/<stream-key>
```

Presets to ship in v1 (priority based on author's actual work):

1. **aws-medialive-rtmp** — RTMP push, the most common MediaLive input
2. **aws-medialive-rtp-fec** — RTP with FEC, the painful-to-set-up one
3. **aws-mediaconnect-srt-listener** — SRT to MediaConnect (SRT listener mode)
4. **aws-mediaconnect-srt-caller** — SRT to MediaConnect (SRT caller mode)
5. **aws-ivs-rtmp** — Amazon IVS RTMP ingest
6. (later) Azure Media Services, GCP Live Stream API

Each preset should be researched against current AWS docs at implementation time — protocol requirements drift.

## Security: what to validate even in a CLI tool

This is a CLI on the user's own machine, but FFmpeg with user-controlled URLs is still risky. Validate:

- **Whitelist protocols** in destination URLs: only `rtmp`, `rtmps`, `srt`, `udp`. Reject `file://`, `http://`, `pipe:`, `concat:`, etc.
- **Block specific dangerous addresses only**: reject `0.0.0.0` (broadcast risk) and link-local `169.254.0.0/16` (always misconfiguration). **Allow loopback (127.0.0.0/8) and RFC1918 private ranges (10.x, 172.16-31.x, 192.168.x)** — local and LAN testing is legitimate for a CLI tool, unlike a SaaS where these would be SSRF risks.
- **Never use `shell=True`**. All subprocess calls are arg lists.
- **Cap duration** at 24 hours by default to prevent runaway feeds. Allow override with `--no-duration-cap` flag for power users.

The full SSRF blocklist from a SaaS plan is overkill for a CLI tool — the user is running this on their own machine, against destinations they control. Don't over-engineer.

## FFmpeg interaction

### Command structure

The command builder produces commands shaped like:

```
ffmpeg \
  -hide_banner -nostats -progress pipe:2 \
  -re \                                              # real-time pacing for live push
  -f lavfi -i smptebars=size=1920x1080:rate=30 \     # video input
  -f lavfi -i sine=frequency=1000:sample_rate=48000  # audio input(s)
  -filter_complex "..." \                            # overlays, timecode (if any)
  -c:v libx264 -preset veryfast -profile:v main -b:v 5000k -maxrate 5000k -bufsize 10000k \
  -g 60 -keyint_min 60 -sc_threshold 0 \             # GOP/keyframe alignment for ABR
  -c:a aac -b:a 128k -ac 2 -ar 48000 \
  -metadata:s:a:0 language=eng \
  -t 600 \                                           # duration if specified
  -f flv \                                           # container
  rtmp://...                                         # destination
```

Build incrementally in `command_builder.py`: separate functions for inputs, video encoding args, audio encoding args, filter graph (if any), output args. Compose the full arg list at the end.

### Process supervision

The CLI process IS the supervisor. No background daemon, no job queue.

Lifecycle:
1. Validate config, build FFmpeg arg list
2. Spawn `subprocess.Popen(args, stderr=PIPE, stdout=PIPE)`
3. Read stderr in a background thread, parse FFmpeg's `-progress pipe:2` output
4. Show live progress in terminal using `rich` library (fps, bitrate, duration elapsed)
5. On user Ctrl-C: send SIGTERM to FFmpeg, wait 5s, SIGKILL if still alive, exit cleanly
6. On FFmpeg exit: report exit code, last error from stderr, success/failure to user
7. Return non-zero exit code on FFmpeg failure (for CI/scripting use)

### FFmpeg progress parsing

FFmpeg with `-progress pipe:2 -nostats` writes structured key=value progress to stderr every second. Parse keys: `fps`, `bitrate`, `out_time_ms`, `dup_frames`, `drop_frames`, `speed`. Display in a `rich.live.Live` panel that updates in place.

## Distribution

Goal: make installation a one-line command for any developer with Python.

```bash
uv tool install git+https://github.com/<you>/mockfeed.git
```

This installs `mockfeed` as an executable in the user's PATH. No Docker, no virtualenv management, no `pip install -e`.

`pyproject.toml` declares the entry point:

```toml
[project.scripts]
mockfeed = "mockfeed.cli:app"
```

FFmpeg itself is a system dependency — document in README:
- macOS: `brew install ffmpeg`
- Ubuntu/Debian: `apt install ffmpeg`
- Verify: `ffmpeg -version` (require 6.0+)

## Build sequence

When implementing with Claude Code, follow this order. Each step has tests; don't move on until they pass.

### Step 1: Repo skeleton + walking skeleton CLI

- `pyproject.toml` with uv, Typer, Pydantic, PyYAML, rich as deps
- Empty `mockfeed/cli.py` with a working `mockfeed --help` and `mockfeed version`
- Makefile with `install`, `test`, `lint`, `format` targets
- README with install + usage placeholder
- Acceptance: `uv tool install -e .` puts `mockfeed` on PATH, `mockfeed --help` runs

### Step 2: FeedConfig schema + validation

- Implement `FeedConfig`, `VideoConfig`, `AudioConfig`, `OutputConfig` in Pydantic v2
- Implement URL/protocol validators
- Unit tests covering: valid configs, invalid resolutions, bad URLs, audio track limits, container/protocol mismatches
- Acceptance: 20+ unit tests pass, schema rejects all bad inputs

### Step 3: Command builder

- `mockfeed/ffmpeg/command_builder.py` with `build_command(config: FeedConfig) -> list[str]`
- Cover: video input, audio input(s), encoder args, output container, destination
- Unit tests with snapshot-style assertions: given FeedConfig X, expect arg list Y
- Acceptance: command builder produces correct args for at least 6 distinct config shapes

### Step 4: Runner + progress parsing

- `runner.py` spawns FFmpeg, captures stderr, parses progress
- Signal handling: Ctrl-C → SIGTERM → SIGKILL with timeout
- Integration test: spawn `ffmpeg -t 3` against a local file output, assert it runs to completion and we capture progress events
- Acceptance: can run a 5-second feed end-to-end against a `/tmp/test.ts` output

### Step 5: Push command + terminal UI

- `mockfeed push --resolution 720p30 --codec h264 --destination udp://127.0.0.1:5000` works
- Live progress display with `rich.live.Live` showing fps/bitrate/duration
- Clean exit on Ctrl-C, summary on completion
- Acceptance: author can manually run a feed against any UDP/RTMP/SRT destination from terminal

### Step 5b: Interactive mode

- Running `mockfeed` with no arguments launches interactive flow using `questionary`
- Three top-level paths: pick preset / build custom / load from file
- For preset path: list with arrow-key selection, prompt for destination, optional "customize?" branch
- For custom path: guided prompts for resolution → codec → bitrate → audio track count → per-track config → protocol → destination → duration
- Confirmation screen showing resolved FeedConfig before launching
- Same underlying `run_feed(config)` function as flag-based mode — interactive mode only differs in how it builds the FeedConfig
- Acceptance: author can run a feed end-to-end without typing any flags

### Step 6: Config file loading

- `mockfeed push --config feed.yaml` loads YAML, parses into FeedConfig
- CLI flags override config file values
- `mockfeed validate feed.yaml` checks config without running
- Acceptance: round-trip — write a YAML, load it, generate command, matches expected

### Step 7: Preset system

- Presets shipped as YAML files inside the `mockfeed/presets/` package directory
- `--preset aws-medialive-rtmp` loads preset config, allows CLI overrides
- `mockfeed presets list` and `mockfeed presets show <name>` commands
- Implement at minimum: aws-medialive-rtmp, aws-mediaconnect-srt-listener
- Acceptance: author runs preset against actual MediaLive/MediaConnect endpoint, feed reaches the service

### Step 8: Real-world dogfooding

- Author uses `mockfeed` for at least 2 weeks of actual client work
- Add features only as actual needs arise
- Document every "I wish this tool did X" moment in `IDEAS.md` for later

Stop here for the MVP. Anything beyond step 8 (more presets, overlays, SCTE-35, multiple audio tracks, captions, file output, packaging for PyPI, productization) is deferred until usage proves the foundation is right.

## Style and conventions

- **Type hints everywhere.** Use `from __future__ import annotations` at file top to keep them clean.
- **Pyright strict mode** in CI.
- **Pydantic v2 syntax** — `model_config`, `Field`, `Annotated`, validators with `@field_validator` / `@model_validator`. No v1 patterns.
- **Format with `ruff format`, lint with `ruff check`.**
- **Tests live in `tests/` mirroring the source tree.**
- **No bare `except:`.** Always specify exception type.
- **Logging: stdlib `logging` module configured in CLI entry point.** No structlog at this stage — overkill for a CLI tool.
- **One module = one responsibility.** Keep `command_builder.py` under 400 lines; split when it grows.
- **CLI output goes through `rich.console.Console`** — colored output, progress bars, panels. Don't `print()` directly.

## Testing strategy

- **Unit tests** for `command_builder.py` are the most valuable code in the project. A wrong flag means a broken feed; tests catch this fast.
- **Schema tests** for FeedConfig: valid configs, invalid configs, edge cases (single audio track, max audio tracks, all protocols).
- **Integration tests** that actually run FFmpeg with `-t 3` and assert the output file is valid (use `ffprobe` to verify). These run in CI but are slow; mark with `@pytest.mark.integration`.
- **Manual end-to-end testing** is the author running real feeds against real cloud endpoints. No automated test substitutes for this.

Don't write tests against external services in CI. Use `udp://127.0.0.1:1234` or local file outputs.

## Open questions to resolve during implementation

These will come up; flagging so they aren't surprises:

- **Exact bitrate ladders per resolution** — pick reasonable defaults, refine with real testing
- **GOP/keyframe alignment** — for ABR, MediaLive expects 2s GOP at exact frame boundaries; verify FFmpeg flags actually produce this
- **SRT mode flags** — SRT has caller/listener/rendezvous modes and dozens of params (latency, encryption, stream ID); start with caller + listener only, defaults from MediaConnect docs
- **Audio source content** — sine tones are fine for proving signal flow but useless for actual encoder testing; consider adding "voice-like" audio source later
- **Color space and HDR** — out of scope for MVP, but real broadcasts care about BT.709 vs BT.2020; track for later

## Deferred (not v1, but think ahead)

These are features that will be obvious once the CLI is in use, and the architecture should not preclude them:

- More presets (Azure, GCP, Cloudflare Stream, Mux, LiveKit/WHIP)
- File output (`--output ./test.ts`) for offline test content generation
- Multi-resolution output (ABR ladder generation)
- SCTE-35 marker insertion
- CEA-608/708 closed captions
- Burned-in overlays (timecode, custom text)
- Loudness normalization (-23 LUFS / -24 LKFS)
- IDEAS.md becomes the backlog driven by actual usage
- Eventually: a SaaS layer wrapping this CLI, if and only if usage justifies it

## Glossary

- **Feed**: one FFmpeg invocation pushing to a destination
- **Preset**: a named config template tailored to a cloud video service
- **FeedConfig**: the Pydantic model representing a fully-specified feed
- **GOP**: Group of Pictures (keyframe interval); matters for adaptive bitrate
- **ABR**: Adaptive Bitrate; cloud services often expect specific GOP alignment for ABR repackaging
- **SCTE-35**: ad insertion markers in MPEG-TS streams (deferred feature)
- **CEA-608/708**: closed caption standards (deferred feature)
- **MediaLive / MediaConnect / IVS**: AWS Elemental cloud video services (the primary integration targets)