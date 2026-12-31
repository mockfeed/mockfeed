# mockfeed reference

This document covers every command, flag, config field, and preset currently implemented.
For installation and a quick introduction, see [README.md](../README.md).

---

## Commands

### mockfeed (interactive)

```
mockfeed
```

Running `mockfeed` with no arguments launches an interactive session. The prompts walk through:

1. Mode selection: build a custom feed or use a preset
2. If preset: choose from the available presets, enter a destination URL, choose duration
3. If custom: resolution → codec → bitrate → audio track count → per-track settings (codec, channels,
   language code) → protocol → destination URL → duration
4. A configuration summary panel is shown before the feed starts; confirm to proceed or cancel

Ctrl-C at any prompt cancels without starting a feed.

**Exit codes:** 0 on clean cancellation, 1 if the feed fails.

---

### mockfeed push

```
mockfeed push [OPTIONS]
```

Push a synthetic test video feed to a destination URL. Exactly one of `--config`, `--preset`,
or a bare `--destination` must be provided as the base configuration.

**Options:**

| Flag | Short | Type | Description |
|------|-------|------|-------------|
| `--config` | `-c` | path | Load base configuration from a YAML file |
| `--preset` | `-p` | string | Load base configuration from a named preset |
| `--destination` | `-d` | string | Push destination URL (`rtmp://`, `rtmps://`, `srt://`, `udp://`) |
| `--resolution` | | string | Override resolution: `480p30`, `720p30`, `720p60`, `1080p30`, `1080p60` |
| `--codec` | | string | Override video codec: `h264` or `hevc` |
| `--bitrate` | | integer | Override video bitrate in kbps (500–20000) |
| `--audio-tracks` | | integer | Override number of audio tracks (1–8; RTMP/RTMPS allow only 1). Extra tracks copy the last configured one |
| `--duration` | | integer | Override feed duration in seconds (10–86400) |

`--config` and `--preset` are mutually exclusive. `--destination` is required when using `--preset`
and when neither `--config` nor `--preset` is given.

When `--config` or `--preset` is used, any additional flags override the corresponding field from
the file or preset. Omitted flags keep the file/preset value.

When no `--config` or `--preset` is given, defaults applied to unspecified flags are:
resolution=1080p30, codec=h264, bitrate=5000, audio-tracks=1.

**Examples:**

```bash
# Preset with a real destination
mockfeed push --preset aws-medialive-rtmp \
              --destination rtmp://endpoint.medialive.amazonaws.com/live/key

# Preset with inline override
mockfeed push --preset aws-medialive-rtmp \
              --destination rtmp://endpoint/live/key \
              --resolution 720p30 --duration 60

# Config file
mockfeed push --config examples/udp_localhost.yaml

# Config file with destination override
mockfeed push --config examples/rtmp_template.yaml \
              --destination rtmp://my-server/live/key

# All flags, no config
mockfeed push --destination udp://127.0.0.1:5000 \
              --resolution 720p30 --codec h264 --bitrate 2500 \
              --audio-tracks 2 --duration 30
```

**Exit codes:** 0 on success or clean Ctrl-C stop, 1 on error or FFmpeg failure.

---

### mockfeed validate

```
mockfeed validate <path>
```

Validate a YAML config file without running a feed. Prints a summary panel on success.

**Arguments:**

| Argument | Description |
|----------|-------------|
| `path` | Path to the YAML config file to validate |

**Examples:**

```bash
mockfeed validate examples/udp_localhost.yaml
mockfeed validate ~/feeds/medialive.yaml
```

**Exit codes:** 0 if valid, 1 if invalid (error message is printed to stdout).

---

### mockfeed presets list

```
mockfeed presets list
```

Print a table of all available presets with their names and descriptions.

```bash
mockfeed presets list
```

---

### mockfeed presets show

```
mockfeed presets show <name>
```

Print the full YAML of a preset with syntax highlighting. Includes the comment block documenting
encoding requirements and AWS documentation citations.

**Arguments:**

| Argument | Description |
|----------|-------------|
| `name` | Preset name, e.g. `aws-medialive-rtmp` |

```bash
mockfeed presets show aws-medialive-rtmp
mockfeed presets show aws-mediaconnect-srt-listener
```

**Exit codes:** 0 on success, 1 if the preset name is not found.

---

### mockfeed version

```
mockfeed version
```

Print the version string and exit.

```bash
mockfeed version
# mockfeed 0.1.0
```

---

## Config file format

Config files are YAML documents that map directly to the `FeedConfig` schema. All fields except
`video`, `output.protocol`, and `output.destination` have defaults and can be omitted.

**Fully annotated example:**

```yaml
video:
  resolution: 720p30          # 480p30 | 720p30 | 720p60 | 1080p30 | 1080p60
  codec: h264                 # h264 | hevc
  bitrate_kbps: 2500          # 500–20000
  pattern: smptebars          # smptebars | testsrc2 | mandelbrot | color  [default: smptebars]
  preset: veryfast            # ultrafast | veryfast | fast | medium        [default: veryfast]
  keyframe_interval_seconds: 2  # 1–10; seconds between IDR frames          [default: 2]
  bframes: 2                  # 0–16; B-frames per GOP                      [default: 2]
  pix_fmt: yuv420p            # yuv420p | yuv422p | yuv444p                 [default: yuv420p]

audio:                        # 1–8 tracks (rtmp/rtmps: 1 only)
  - codec: aac                # aac | ac3 | mp2                             [default: aac]
    channels: 2               # 1 (mono) | 2 (stereo) | 6 (5.1)            [default: 2]
    sample_rate: 48000        # 44100 | 48000                               [default: 48000]
    bitrate_kbps: 128         # 32–640                                      [default: 128]
    source: sine_1khz         # sine_1khz | silence | pink_noise            [default: sine_1khz]
    language: und             # ISO 639-2, 2–3 lowercase letters            [default: und]
    profile: null             # null | aac_low | aac_he | aac_he_v2        [default: null]

output:
  protocol: udp               # rtmp | rtmps | srt | udp
  destination: udp://127.0.0.1:5000
  # container is auto-derived from protocol (rtmp/rtmps → flv, srt/udp → mpegts)

duration_seconds: 30          # 10–86400; omit or set null to run until Ctrl-C
```

The `output.container` field is derived automatically and does not need to be set:
- `rtmp` / `rtmps` → `flv`
- `srt` / `udp` → `mpegts`

The destination URL scheme must match `output.protocol`. Supported destination schemes: `rtmp`,
`rtmps`, `srt`, `udp`. Loopback (127.x) and RFC1918 private addresses are allowed. The
unspecified address `0.0.0.0` and link-local range `169.254.0.0/16` are rejected.

**Minimal valid config (RTMP, all defaults):**

```yaml
video:
  resolution: 1080p30
  codec: h264
  bitrate_kbps: 5000

output:
  protocol: rtmp
  destination: rtmp://your-endpoint/live/key
```

---

## FeedConfig schema

### VideoConfig

| Field | Type | Default | Constraints |
|-------|------|---------|-------------|
| `resolution` | string | required | `480p30`, `720p30`, `720p60`, `1080p30`, `1080p60` |
| `codec` | string | required | `h264`, `hevc` |
| `bitrate_kbps` | integer | required | 500–20000 |
| `pattern` | string | `smptebars` | `smptebars`, `testsrc2`, `mandelbrot`, `color` |
| `preset` | string | `veryfast` | `ultrafast`, `veryfast`, `fast`, `medium` |
| `keyframe_interval_seconds` | integer | `2` | 1–10 |
| `bframes` | integer | `2` | 0–16 |
| `pix_fmt` | string | `yuv420p` | `yuv420p`, `yuv422p`, `yuv444p` |

`pattern` controls the FFmpeg lavfi video source: `smptebars` (standard colour bars),
`testsrc2` (moving test pattern with frame counter), `mandelbrot` (Mandelbrot set zoom),
`color` (solid black frame).

`bitrate_kbps` is a constant bitrate: the encoder pads simple patterns such as colour bars with
filler data so the feed stays close to the target.

`preset` is the libx264/libx265 encoding speed preset. `veryfast` is a good default for
live streaming; slower presets improve quality at the cost of CPU.

`bframes` sets the number of B-frames per GOP. Set to `0` for live streaming to services
that require low latency (MediaLive, IVS). The default of `2` suits offline or VOD use.

### AudioTrack

Up to 8 tracks over SRT/UDP; RTMP/RTMPS (FLV) allow only one. Each track maps to one FFmpeg audio input and one output stream.

| Field | Type | Default | Constraints |
|-------|------|---------|-------------|
| `codec` | string | `aac` | `aac`, `ac3`, `mp2` |
| `channels` | integer | `2` | `1` (mono), `2` (stereo), `6` (5.1) |
| `sample_rate` | integer | `48000` | `44100`, `48000` |
| `bitrate_kbps` | integer | `128` | 32–640 |
| `source` | string | `sine_1khz` | `sine_1khz`, `silence`, `pink_noise` |
| `language` | string | `und` | ISO 639-2, 2–3 lowercase letters |
| `profile` | string or null | `null` | `null`, `aac_low`, `aac_he`, `aac_he_v2` |

`source` controls the audio signal: `sine_1khz` (1 kHz test tone), `silence` (digital
silence), `pink_noise` (pink noise).

`profile` sets the AAC profile flag (`-profile:a`). Set to `aac_low` for AAC-LC, which is
required by AWS Elemental services. `null` means no `-profile:a` flag is emitted.

`language` is written as an ISO 639-2 metadata tag on the output stream. Use `und` for
undetermined, `eng` for English, `spa` for Spanish, etc.

### OutputConfig

| Field | Type | Default | Constraints |
|-------|------|---------|-------------|
| `protocol` | string | required | `rtmp`, `rtmps`, `srt`, `udp` |
| `destination` | string | required | Full URL; scheme must match protocol |
| `container` | string or null | auto | `flv` (rtmp/rtmps), `mpegts` (srt/udp) |

### FeedConfig (top-level)

| Field | Type | Default | Constraints |
|-------|------|---------|-------------|
| `video` | VideoConfig | required | — |
| `audio` | list[AudioTrack] | `[AudioTrack()]` | 1–8 tracks |
| `output` | OutputConfig | required | — |
| `duration_seconds` | integer or null | `null` | 10–86400; `null` = run until Ctrl-C |

---

## Presets

Presets are YAML files bundled with the package that encode the encoder requirements for
specific cloud video services. Use `mockfeed presets list` to list them and
`mockfeed presets show <name>` to inspect the full YAML.

When a preset is loaded, `--destination` replaces the sentinel destination and sets the
protocol from the URL scheme. All other CLI flags (`--resolution`, `--bitrate`, etc.) override
the preset's values.

### aws-medialive-rtmp

For AWS Elemental MediaLive RTMP_PUSH inputs.

**What it sets:**

| Setting | Value | Reason |
|---------|-------|--------|
| resolution | 1080p30 | — |
| codec | h264 | MediaLive RTMP_PUSH requires H.264 |
| bitrate_kbps | 5000 | Typical 1080p30 ingest bitrate |
| keyframe_interval_seconds | 2 | Required for ABR output group segment alignment |
| bframes | 0 | B-frames add latency; AWS Elemental recommends removal for live streaming |
| pix_fmt | yuv420p | MediaLive and most downstream decoders require 4:2:0 |
| audio.codec | aac | AAC-LC required |
| audio.profile | aac_low | Explicit AAC-LC profile; prevents codec default drift |
| audio.sample_rate | 48000 | — |
| output.protocol | rtmp | — |

**Usage:**

```bash
mockfeed push --preset aws-medialive-rtmp \
              --destination rtmp://<input-url>/<app>/<stream-key>
```

The RTMP_PUSH input URL is shown on the MediaLive channel's Input tab. Both a primary and
backup endpoint are provided; use the primary for testing.

**AWS documentation:** https://docs.aws.amazon.com/medialive/latest/ug/planning-rtmp-push.html

---

### aws-mediaconnect-srt-listener

For AWS MediaConnect flows configured with an SRT listener source.

In SRT listener mode, MediaConnect opens a port and waits for an inbound connection. mockfeed
acts as the SRT *caller* and connects outbound to the MediaConnect ingest endpoint.

**What it sets:**

| Setting | Value | Reason |
|---------|-------|--------|
| resolution | 1080p30 | — |
| codec | h264 | H.264 in MPEG-TS; MediaConnect passes through the codec |
| bitrate_kbps | 5000 | — |
| keyframe_interval_seconds | 2 | Recommended for ABR downstream output groups |
| audio.codec | aac | — |
| audio.sample_rate | 48000 | — |
| output.protocol | srt | — |

**Usage:**

```bash
mockfeed push --preset aws-mediaconnect-srt-listener \
              --destination "srt://<ingest-ip>:<port>"

# With SRT latency tuning (FFmpeg expects microseconds)
mockfeed push --preset aws-mediaconnect-srt-listener \
              --destination "srt://<ingest-ip>:<port>?latency=2000000"
```

The ingest IP and port are shown on the MediaConnect flow's Source tab. AWS recommends
starting with 2000 ms latency (`latency=2000000` in the URL) and tuning down based on
measured round-trip time.

**AWS documentation:** https://docs.aws.amazon.com/mediaconnect/latest/ug/

---

## Troubleshooting

**`Error: Is ffmpeg installed? Run ffmpeg -version to check.`**

FFmpeg is not in PATH. Install it:
```bash
brew install ffmpeg          # macOS
sudo apt install ffmpeg      # Ubuntu / Debian
```
Verify: `ffmpeg -version` (mockfeed requires 6.0+).

---

**`Config file not found: <path>`**

The path passed to `--config` or `mockfeed validate` does not exist. Check the path:
```bash
ls -la your-config.yaml
```

---

**`Invalid YAML in <path>: ...`**

The file contains a YAML syntax error. The error message includes the line number and
details from the YAML parser. Common causes: unquoted special characters, inconsistent
indentation, unclosed brackets.

---

**`Schema errors in <path>: • <field>: <message>`**

The YAML is valid but a field value is rejected. Common examples:
- `resolution: 4K` — not in the allowed list; use `1080p30`, `720p30`, etc.
- `bitrate_kbps: 100` — below the 500 kbps minimum
- `duration_second: 30` — `Unknown field`; field names must match the schema exactly
- `language: English` — must be a 2–3 letter ISO 639-2 code like `eng`

Run `mockfeed validate <path>` to see all errors at once before pushing.

---

**`Destination scheme 'http' is not allowed. Allowed: rtmp, rtmps, srt, udp.`**

The destination URL uses an unsupported scheme. Only `rtmp://`, `rtmps://`, `srt://`,
and `udp://` are accepted.

---

**`Error: --config and --preset are mutually exclusive.`**

Pass one or the other, not both.

---

**`Error: --destination is required when using --preset.`** / **`when --config is not provided.`**

Add `--destination <url>` to the command.

---

**`Feed failed (FFmpeg exit code 1).` followed by FFmpeg stderr output**

FFmpeg exited with an error. The last 20 lines of FFmpeg output are printed. Common causes:

- *RTMP connection refused / timed out* — the endpoint URL is wrong or the MediaLive channel
  is not running. Verify the URL format: `rtmp://<endpoint>/<app>/<stream-key>`.
- *SRT connection failed* — the MediaConnect flow is not active or the port/IP is wrong.
  Check the Source tab of the flow in the AWS console.
- *Codec not supported* — FFmpeg was built without the required encoder. `ffmpeg -codecs`
  lists available encoders.

---

## FAQ

**What protocols are supported?**

RTMP, RTMPS (RTMP over TLS), SRT, and UDP. HTTP, HTTPS, and file paths are not supported.
The URL scheme must match the configured protocol.

**Can I push to a file instead of a network endpoint?**

Not currently. mockfeed is designed for live network push. File output may be added in a
future step based on actual need.

**Can I use multiple audio tracks?**

Yes. Set `--audio-tracks N` on the command line (1–8), or define multiple entries under
`audio:` in a config file. Each track gets its own codec, channel layout, and language tag.
Multiple tracks require SRT or UDP; RTMP and RTMPS are limited to one track.

**Can I customize a preset without editing any files?**

Yes. All encoder flags (`--resolution`, `--bitrate`, `--codec`, `--audio-tracks`, `--duration`)
override the preset value when passed alongside `--preset`. For more than a one-off change,
copy the preset YAML locally and pass it with `--config`.

**Why does my MediaLive channel show no input even though the push appears to succeed?**

Check the RTMP URL format. MediaLive RTMP_PUSH input URLs have three path components:
`rtmp://<endpoint>/<app>/<stream-key>`. If the app or stream key is missing, FFmpeg may
connect and publish to a path MediaLive doesn't recognise. Copy the exact URL from the
MediaLive channel's Input tab.
