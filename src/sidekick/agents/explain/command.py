"""The `sidekick explain` command."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.markdown import Markdown

from sidekick.agents.explain import agent

out = Console()
err = Console(stderr=True)


def explain(
    path: Annotated[
        Path,
        typer.Argument(help="The file to explain.", exists=True, dir_okay=False, readable=True),
    ],
    lines: Annotated[
        str | None,
        typer.Option("--lines", "-l", help="Only explain these lines, like 10-25."),
    ] = None,
) -> None:
    """Explain a source file line by line in Japanese."""
    try:
        line_range = agent.parse_lines(lines) if lines else None
    except ValueError as e:
        raise typer.BadParameter(str(e), param_hint="--lines")

    try:
        with err.status(f"Reading {path}...") as status:
            text = asyncio.run(agent.explain(path, line_range, on_step=status.update))
    except (agent.SourceError, agent.AgentError) as e:
        err.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(1)

    if out.is_terminal:
        out.print(Markdown(text))
    else:
        # Redirected to a file or a pipe: write the Markdown as it is.
        print(text)

