from __future__ import annotations

import time
from typing import Annotated, Optional
from urllib.parse import urlparse

import typer
from pydantic import ValidationError
from rich.console import Console
from rich.live import Live

from mockfeed import __version__
from mockfeed.config.feed_config import AudioTrack, FeedConfig, OutputConfig, VideoConfig
from mockfeed.ffmpeg.runner import FeedRunner, RunResult
from mockfeed.output.reporter import FeedDisplay, render_summary

app = typer.Typer(
    name="mockfeed",
    help="Generate test video feeds and push them to cloud video service endpoints.",
    no_args_is_help=False,
    add_completion=False,
)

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


@app.command()
def version() -> None:
    """Show the mockfeed version and exit."""
    console.print(f"mockfeed {__version__}")


@app.command()
def push(
    destination: Annotated[
        str,
        typer.Option(
            "--destination", "-d",
            help="Push destination URL (rtmp://, rtmps://, srt://, udp://)",
        ),
    ],
    resolution: Annotated[
        str,
        typer.Option(help="Output resolution (480p30, 720p30, 720p60, 1080p30, 1080p60)"),
    ] = "1080p30",
    codec: Annotated[
        str,
        typer.Option(help="Video codec (h264, hevc)"),
    ] = "h264",
    bitrate: Annotated[
        int,
        typer.Option(help="Video bitrate in kbps (500–20000)"),
    ] = 5000,
    audio_tracks: Annotated[
        int,
        typer.Option(help="Number of audio tracks (1–8)"),
    ] = 1,
    duration: Annotated[
        Optional[int],
        typer.Option(help="Feed duration in seconds (10–86400); omit to run until Ctrl-C"),
    ] = None,
) -> None:
    """Push a synthetic test video feed to a destination URL."""
    config = _build_config(
        destination=destination,
        resolution=resolution,
        codec=codec,
        bitrate_kbps=bitrate,
        audio_track_count=audio_tracks,
        duration_seconds=duration,
    )
    _run_feed(config)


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
# Config builder (used by push command)
# ---------------------------------------------------------------------------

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
