from __future__ import annotations

import time
from pathlib import Path
from typing import Annotated, Optional
from urllib.parse import urlparse

import typer
from pydantic import ValidationError
from rich.console import Console
from rich.live import Live

from mockfeed import __version__
from mockfeed.config.feed_config import AudioTrack, FeedConfig, OutputConfig, VideoConfig
from mockfeed.config.loaders import (
    ConfigLoadError,
    load_config_from_file,
    load_preset_config,
    merge_cli_overrides,
)
from mockfeed.ffmpeg.runner import FeedRunner, RunResult
from mockfeed.output.reporter import FeedDisplay, render_config, render_summary
from mockfeed.presets.registry import preset_registry

app = typer.Typer(
    name="mockfeed",
    help="Generate test video feeds and push them to cloud video service endpoints.",
    no_args_is_help=False,
    add_completion=False,
)

presets_app = typer.Typer(
    name="presets",
    help="List and inspect cloud service presets.",
    no_args_is_help=True,
)
app.add_typer(presets_app, name="presets")

console = Console()


@app.callback(invoke_without_command=True)
def main(ctx: typer.Context) -> None:
    if ctx.invoked_subcommand is not None:
        return

    from mockfeed.interactive import run_interactive_flow

    config = run_interactive_flow()
    if config is None:
        console.print("[dim]Cancelled.[/dim]")
        raise typer.Exit(0)

    _run_feed(config)


@presets_app.command("list")
def presets_list() -> None:
    """List all available cloud service presets."""
    from rich.table import Table

    table = Table(show_header=True, header_style="bold cyan", box=None, padding=(0, 2))
    table.add_column("Name", style="bold")
    table.add_column("Description")

    for meta in preset_registry.list_presets():
        table.add_row(meta.name, meta.description)

    console.print()
    console.print(table)
    console.print()


@presets_app.command("show")
def presets_show(
    name: Annotated[str, typer.Argument(help="Preset name (e.g. aws-medialive-rtmp).")],
) -> None:
    """Show the full YAML configuration of a preset."""
    from rich.syntax import Syntax

    try:
        raw = preset_registry.get_preset_raw(name)
    except KeyError as exc:
        console.print(f"[bold red]Error:[/bold red] {exc}")
        raise typer.Exit(1)

    console.print()
    console.print(Syntax(raw, "yaml", theme="monokai", line_numbers=False))


@app.command()
def version() -> None:
    """Show the mockfeed version and exit."""
    console.print(f"mockfeed {__version__}")


@app.command()
def push(
    config_file: Annotated[
        Optional[Path],
        typer.Option("--config", "-c", help="Load base config from a YAML file."),
    ] = None,
    preset: Annotated[
        Optional[str],
        typer.Option(
            "--preset", "-p",
            help="Load base config from a named preset (e.g. aws-medialive-rtmp). "
                 "Run 'mockfeed presets list' to see all presets.",
        ),
    ] = None,
    destination: Annotated[
        Optional[str],
        typer.Option(
            "--destination", "-d",
            help="Push destination URL (rtmp://, rtmps://, srt://, udp://). "
                 "Required when --config/--preset is not provided.",
        ),
    ] = None,
    resolution: Annotated[
        Optional[str],
        typer.Option(help="Output resolution (480p30, 720p30, 720p60, 1080p30, 1080p60). "
                         "Overrides --config/--preset when both are given."),
    ] = None,
    codec: Annotated[
        Optional[str],
        typer.Option(help="Video codec: h264 or hevc. Overrides --config/--preset."),
    ] = None,
    bitrate: Annotated[
        Optional[int],
        typer.Option(help="Video bitrate in kbps (500–20000). Overrides --config/--preset."),
    ] = None,
    audio_tracks: Annotated[
        Optional[int],
        typer.Option(help="Number of audio tracks (1–8). Overrides --config/--preset."),
    ] = None,
    duration: Annotated[
        Optional[int],
        typer.Option(help="Feed duration in seconds (10–86400). Overrides --config/--preset."),
    ] = None,
) -> None:
    """Push a synthetic test video feed to a destination URL."""
    if config_file is not None and preset is not None:
        console.print("[bold red]Error:[/bold red] --config and --preset are mutually exclusive.")
        raise typer.Exit(1)

    if preset is not None:
        if destination is None:
            console.print(
                "[bold red]Error:[/bold red] --destination is required when using --preset."
            )
            raise typer.Exit(1)
        config = _load_preset_and_merge(
            preset_name=preset,
            destination=destination,
            resolution=resolution,
            codec=codec,
            bitrate_kbps=bitrate,
            audio_track_count=audio_tracks,
            duration_seconds=duration,
        )
    elif config_file is not None:
        config = _load_and_merge(
            config_file=config_file,
            destination=destination,
            resolution=resolution,
            codec=codec,
            bitrate_kbps=bitrate,
            audio_track_count=audio_tracks,
            duration_seconds=duration,
        )
    else:
        if destination is None:
            console.print(
                "[bold red]Error:[/bold red] --destination is required "
                "when --config is not provided."
            )
            raise typer.Exit(1)
        config = _build_config(
            destination=destination,
            resolution=resolution or "1080p30",
            codec=codec or "h264",
            bitrate_kbps=bitrate or 5000,
            audio_track_count=audio_tracks or 1,
            duration_seconds=duration,
        )

    _run_feed(config)


@app.command()
def validate(
    path: Annotated[
        Path,
        typer.Argument(help="Path to the config YAML file to validate."),
    ],
) -> None:
    """Validate a config YAML file without running a feed.

    Exits 0 if the file is valid, non-zero otherwise.
    """
    try:
        config = load_config_from_file(path)
    except ConfigLoadError as exc:
        console.print(f"[bold red]Invalid config:[/bold red] {path}\n")
        console.print(str(exc))
        raise typer.Exit(1)

    console.print(f"[bold green]Config is valid[/bold green]  —  {path}\n")
    console.print(render_config(config))


# ---------------------------------------------------------------------------
# Shared feed runner (used by both push and interactive mode)
# ---------------------------------------------------------------------------

def _run_feed(config: FeedConfig) -> None:
    destination = config.output.destination
    display = FeedDisplay(destination=destination, duration_seconds=config.duration_seconds)
    runner = FeedRunner(args=config, on_progress=display.update)

    console.print(f"\n  [bold cyan]mockfeed[/bold cyan] → {destination}\n")

    start = time.monotonic()
    result: RunResult | None = None

    try:
        with Live(display, refresh_per_second=4, console=console, transient=True):
            try:
                result = runner.run()
            except (FileNotFoundError, OSError) as exc:
                console.print(f"\n[bold red]Error:[/bold red] {exc}")
                console.print(
                    "  Is [bold]ffmpeg[/bold] installed? "
                    "Run [bold]ffmpeg -version[/bold] to check."
                )
                raise typer.Exit(1) from exc
    except KeyboardInterrupt:
        console.print("\n[yellow]Force-stopped.[/yellow]")
        raise typer.Exit(1)

    elapsed = time.monotonic() - start

    if result is None:
        raise typer.Exit(1)

    if result.was_interrupted:
        console.print("[yellow]Feed stopped by user.[/yellow]")
        console.print(render_summary(result.last_progress, elapsed))
    elif result.exit_code == 0:
        console.print("[bold green]Feed completed successfully.[/bold green]")
        console.print(render_summary(result.last_progress, elapsed))
    else:
        console.print(
            f"[bold red]Feed failed[/bold red] (FFmpeg exit code {result.exit_code})."
        )
        if result.stderr_tail:
            console.print("\n[bold red]Last FFmpeg output:[/bold red]")
            for line in result.stderr_tail[-20:]:
                console.print(f"  {line}")
        raise typer.Exit(1)


# ---------------------------------------------------------------------------
# Config builders
# ---------------------------------------------------------------------------

def _load_preset_and_merge(
    *,
    preset_name: str,
    destination: str,
    resolution: str | None,
    codec: str | None,
    bitrate_kbps: int | None,
    audio_track_count: int | None,
    duration_seconds: int | None,
) -> FeedConfig:
    try:
        preset_data = preset_registry.get_preset(preset_name)
    except KeyError as exc:
        console.print(f"[bold red]Preset error:[/bold red] {exc}")
        raise typer.Exit(1)

    try:
        config = load_preset_config(preset_data, destination)
    except ConfigLoadError as exc:
        console.print(f"[bold red]Config error:[/bold red]\n{exc}")
        raise typer.Exit(1)

    overrides: dict = {}
    if resolution is not None:
        overrides["resolution"] = resolution
    if codec is not None:
        overrides["codec"] = codec
    if bitrate_kbps is not None:
        overrides["bitrate_kbps"] = bitrate_kbps
    if audio_track_count is not None:
        overrides["audio_track_count"] = audio_track_count
    if duration_seconds is not None:
        overrides["duration_seconds"] = duration_seconds

    if not overrides:
        return config

    try:
        return merge_cli_overrides(config, overrides)
    except ConfigLoadError as exc:
        console.print(f"[bold red]Config error:[/bold red]\n{exc}")
        raise typer.Exit(1)


def _load_and_merge(
    *,
    config_file: Path,
    destination: str | None,
    resolution: str | None,
    codec: str | None,
    bitrate_kbps: int | None,
    audio_track_count: int | None,
    duration_seconds: int | None,
) -> FeedConfig:
    try:
        config = load_config_from_file(config_file)
    except ConfigLoadError as exc:
        console.print(f"[bold red]Config error:[/bold red]\n{exc}")
        raise typer.Exit(1) from exc

    overrides: dict = {}
    if destination is not None:
        overrides["destination"] = destination
    if resolution is not None:
        overrides["resolution"] = resolution
    if codec is not None:
        overrides["codec"] = codec
    if bitrate_kbps is not None:
        overrides["bitrate_kbps"] = bitrate_kbps
    if audio_track_count is not None:
        overrides["audio_track_count"] = audio_track_count
    if duration_seconds is not None:
        overrides["duration_seconds"] = duration_seconds

    if not overrides:
        return config

    try:
        return merge_cli_overrides(config, overrides)
    except ConfigLoadError as exc:
        console.print(f"[bold red]Config error:[/bold red]\n{exc}")
        raise typer.Exit(1) from exc


def _build_config(
    *,
    destination: str,
    resolution: str,
    codec: str,
    bitrate_kbps: int,
    audio_track_count: int,
    duration_seconds: int | None,
) -> FeedConfig:
    scheme = urlparse(destination).scheme

    try:
        return FeedConfig(
            video=VideoConfig(
                resolution=resolution,  # type: ignore[arg-type]
                codec=codec,  # type: ignore[arg-type]
                bitrate_kbps=bitrate_kbps,
            ),
            audio=[AudioTrack() for _ in range(audio_track_count)],
            output=OutputConfig(
                protocol=scheme,  # type: ignore[arg-type]
                destination=destination,
            ),
            duration_seconds=duration_seconds,
        )
    except ValidationError as exc:
        console.print("[bold red]Configuration error:[/bold red]")
        for error in exc.errors():
            loc = " → ".join(str(x) for x in error["loc"])
            console.print(f"  [red]•[/red] {loc}: {error['msg']}")
        raise typer.Exit(1) from exc
