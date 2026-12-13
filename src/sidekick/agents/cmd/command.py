"""The `sidekick cmd` command."""

from __future__ import annotations

import asyncio
from typing import Annotated

import pyperclip
import typer
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.text import Text

from sidekick.agents.cmd import agent

out = Console()
err = Console(stderr=True)


def cmd(
    request: Annotated[str, typer.Argument(help="What you want to do, in Japanese.")],
    shell: Annotated[
        str | None,
        typer.Option("--shell", "-s", help="Shell to write the command for, like bash or powershell. Detected by default."),
    ] = None,
) -> None:
    """Suggest a shell command for what you want to do, and explain it."""
    try:
        with err.status("Thinking of a command..."):
            suggestion = asyncio.run(agent.suggest(request, shell=shell))
    except agent.AgentError as e:
        err.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(1)

    if not suggestion.command:
        err.print(Markdown(suggestion.explanation))
        raise typer.Exit(1)

    out.print(Panel(Text(suggestion.command), title="command", expand=False))
    err.print(Markdown(suggestion.explanation))

    if suggestion.caution:
        err.print(Panel(Text(suggestion.caution), title="注意", border_style="red"))

    try:
        pyperclip.copy(suggestion.command)
        err.print("[green]Copied the command to the clipboard.[/green]")
    except pyperclip.PyperclipException as e:
        err.print(f"[yellow]Could not copy to the clipboard:[/yellow] {e}")

