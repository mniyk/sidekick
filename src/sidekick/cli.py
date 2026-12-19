"""Command line entry point: `sidekick <agent>`.

Each agent lives in its own folder under `sidekick/agents/` and is registered here.
"""

from __future__ import annotations

import typer

from sidekick.agents.ask.command import ask
from sidekick.agents.cmd.command import cmd
from sidekick.agents.commit.command import commit
from sidekick.agents.doctor.command import doctor
from sidekick.agents.explain.command import explain
from sidekick.agents.repo.command import repo
from sidekick.agents.research.command import research
from sidekick.agents.secrets.command import secrets

app = typer.Typer(
    help="Personal AI agents built with the Claude Agent SDK.",
    no_args_is_help=True,
)


@app.callback()
def main() -> None:
    """Personal AI agents built with the Claude Agent SDK."""


app.command()(commit)
app.command()(research)
app.command()(explain)
app.command()(cmd)
app.command()(ask)
app.command()(repo)
app.command()(secrets)
app.command()(doctor)

