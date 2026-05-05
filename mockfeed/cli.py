from __future__ import annotations

import typer
from rich.console import Console

from mockfeed import __version__

app = typer.Typer(
    name="mockfeed",
    help="Generate test video feeds and push them to cloud video service endpoints.",
    no_args_is_help=False,
    add_completion=False,
)

console = Console()


@app.callback(invoke_without_command=True)
def main(ctx: typer.Context) -> None:
    if ctx.invoked_subcommand is None:
        console.print("[yellow]Interactive mode coming soon.[/yellow]")
        console.print("Run [bold]mockfeed --help[/bold] to see available commands.")


@app.command()
def version() -> None:
    """Show the mockfeed version and exit."""
    console.print(f"mockfeed {__version__}")
