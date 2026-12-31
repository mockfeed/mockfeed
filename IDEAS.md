# Ideas and observations from real usage

Capture friction immediately, not from memory. Update this file the moment you hit something.

## Things that worked well
- 2026-12-31: both presets worked against real AWS endpoints with only `--destination` and
  `--duration` set (see Preset improvements for measurements).


## Friction points


## Missing features I needed


## Bugs found in production use
Found by code review and local testing on 2026-12-31, before the AWS runs. Fixed in `fc58137`:
- Colour bars were sent at about 164 kbps instead of the requested 5000.
- Misspelled config fields were silently ignored.
- CLI overrides on a preset or config skipped range checks.
- `--audio-tracks` discarded the preset's audio settings.
- Multiple audio tracks over RTMP failed inside FFmpeg with an unclear error.


## Preset improvements
### AWS MediaLive
- 2026-12-31: `aws-medialive-rtmp` validated against a real RTMP_PUSH input. Alerts cleared once the
  feed arrived, Network In was 5.43 Mbps, and HLS segments reached S3. mockfeed showed 1.00x speed,
  5122 kbps and 0 dropped frames at 4m31s.

### AWS MediaConnect
- 2026-12-31: `aws-mediaconnect-srt-listener` validated against a real SRT listener source
  (`latency=2000000`). Source bitrate was about 5.5 Mbps.


## Questions worth answering with usage data
- How often do I use interactive mode vs flag-based?
- Which presets do I reach for most?
- What overrides do I apply repeatedly (suggesting wrong defaults)?
- Where does the tool surprise me (good or bad)?

