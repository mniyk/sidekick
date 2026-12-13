"""The `sidekick ask` command."""

from __future__ import annotations

import asyncio
from typing import Annotated

import typer
from rich.console import Console
from rich.markdown import Markdown

from sidekick.agents.ask import agent

out = Console()
err = Console(stderr=True)


def ask(
    question: Annotated[str, typer.Argument(help="Your question about the code, in Japanese.")],
) -> None:
    """Answer a question about the code in the current project."""
    try:
        with err.status("Looking through the project...") as status:
            answer = asyncio.run(agent.ask(question, on_step=status.update))
    except agent.AgentError as e:
        err.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(1)

    if out.is_terminal:
        out.print(Markdown(answer))
    else:
        # Redirected to a file or a pipe: write the Markdown as it is.
        print(answer)

