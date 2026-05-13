# mockfeed

Generate synthetic test video feeds and push them to cloud video ingest endpoints.

## Why

Integrating with cloud video services — AWS MediaLive, MediaConnect, IVS, and others — requires
a live RTMP or SRT feed to test your pipeline. The usual path is to remember 20 FFmpeg flags, get
the GOP alignment wrong for ABR, and spend an afternoon debugging why the channel rejects the
input. mockfeed encodes those service-specific requirements as presets and reduces the whole thing
to one command.

## Before / After

Without mockfeed, a test feed to AWS Elemental MediaLive looks like this:

```bash
ffmpeg -re \
  -f lavfi -i smptebars=size=1920x1080:rate=30 \
  -f lavfi -i sine=frequency=1000:sample_rate=48000 \
  -map 0:v -map 1:a \
  -c:v libx264 -preset veryfast -profile:v main \
  -b:v 5000k -maxrate 5000k -bufsize 10000k \
  -g 60 -keyint_min 60 -sc_threshold 0 \
  -bf 0 -pix_fmt yuv420p \
  -c:a aac -profile:a aac_low -b:a 128k -ac 2 -ar 48000 \
  -metadata:s:a:0 language=eng \
  -f flv rtmp://your-medialive-endpoint/live/key
```

With mockfeed:

```bash
mockfeed push --preset aws-medialive-rtmp \
              --destination rtmp://your-medialive-endpoint/live/key
```

## Installation

**Prerequisites:** FFmpeg 6.0+ and [uv](https://docs.astral.sh/uv/).

```bash
# Install FFmpeg
brew install ffmpeg          # macOS
sudo apt install ffmpeg      # Ubuntu / Debian

# Install mockfeed
uv tool install git+https://github.com/IsrajurRahman/mockfeed.git

# Verify
mockfeed version
ffmpeg -version
```

## Quickstart

**Interactive mode** — run with no arguments for guided prompts:

```bash
mockfeed
```

**Preset mode:**

```bash
# AWS Elemental MediaLive RTMP_PUSH input
mockfeed push --preset aws-medialive-rtmp \
              --destination rtmp://your-endpoint/live/key

# AWS MediaConnect SRT listener source
mockfeed push --preset aws-mediaconnect-srt-listener \
              --destination "srt://your-ip:port?latency=2000000"

# Local smoke test — receive with: ffplay udp://127.0.0.1:5000
mockfeed push --config examples/udp_localhost.yaml
```

**Override preset defaults inline:**

```bash
mockfeed push --preset aws-medialive-rtmp \
              --destination rtmp://your-endpoint/live/key \
              --resolution 720p30 \
              --bitrate 2500 \
              --duration 60
```

## Features

- **Cloud service presets** — MediaLive and MediaConnect presets encode the non-obvious encoder
  requirements (GOP alignment, B-frames, chroma format, AAC profile) so you do not have to read
  service documentation to get a working feed.
- **YAML config files** — describe a feed in a file, commit it, share it: `mockfeed push --config feed.yaml`.
- **CLI flag overrides** — `--resolution`, `--bitrate`, `--codec`, `--audio-tracks`, and `--duration`
  override the corresponding config or preset value.
- **Interactive mode** — `mockfeed` with no arguments walks through each setting with arrow-key
  menus and validated text prompts.
- **Live progress display** — shows fps, bitrate, elapsed time, and speed while a feed is running;
  exits cleanly on Ctrl-C.
- **Validate without running** — `mockfeed validate feed.yaml` checks a config file for schema
  errors without starting FFmpeg.

## Status

Pre-MVP. This is a personal tool used for client work integrating with cloud video services.
The command interface and config schema may change without notice. There is no versioned release yet.

---

Full command and schema reference: [docs/USAGE.md](docs/USAGE.md)
