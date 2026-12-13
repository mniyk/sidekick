"""The `sidekick repo` command."""

from __future__ import annotations

import asyncio
from typing import Annotated

import typer
from rich.console import Console
from rich.markdown import Markdown

from sidekick.agents.repo import agent

out = Console()
err = Console(stderr=True)


def repo(
    repository: Annotated[
        str,
        typer.Argument(help="The repository, as owner/name or a github.com URL."),
    ],
) -> None:
    """Look into a GitHub repository and report what it is, in Japanese."""
    try:
        name = agent.parse_repo(repository)
    except ValueError as e:
        raise typer.BadParameter(str(e), param_hint="REPOSITORY")

    try:
        with err.status(f"Looking into {name}...") as status:
            text = asyncio.run(agent.report(name, on_step=status.update))
    except (agent.RepoError, agent.AgentError) as e:
        err.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(1)

    if out.is_terminal:
        out.print(Markdown(text))
    else:
        # Redirected to a file or a pipe: write the Markdown as it is.
        print(text)

