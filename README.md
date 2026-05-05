# mockfeed

Generate test video feeds and push them to cloud video service endpoints (AWS MediaLive, MediaConnect, IVS, and more). One command to get a realistic RTMP/SRT/UDP feed pushing to your endpoint — no FFmpeg muscle memory required.

## Requirements

- Python 3.13+
- FFmpeg 6.0+ (`brew install ffmpeg` / `apt install ffmpeg`)
- [uv](https://docs.astral.sh/uv/) (`curl -LsSf https://astral.sh/uv/install.sh | sh`)

## Installation

```bash
uv tool install git+https://github.com/IsrajurRahman/mockfeed.git
```

Verify:

```bash
mockfeed --help
mockfeed version
```

## Usage

> **Note:** Full usage docs will be added as each feature is implemented.

### Interactive mode (coming soon)

```bash
mockfeed
```

### Push with a preset

```bash
mockfeed push --preset aws-medialive-rtmp --destination rtmp://your-medialive-endpoint/live/streamkey
```

### Push with a config file

```bash
mockfeed push --config ./examples/medialive_rtmp.yaml
```

### List available presets

```bash
mockfeed presets list
```

## Development

```bash
git clone https://github.com/IsrajurRahman/mockfeed.git
cd mockfeed
make install   # creates .venv and installs all deps
make test      # run unit tests
make lint      # ruff + pyright
make format    # ruff format + autofix
```
