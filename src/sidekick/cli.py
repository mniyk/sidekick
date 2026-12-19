"""Command line entry point: `sidekick <agent>`.

Each agent lives in its own folder under `sidekick/agents/` and is registered here.
`pyproject.toml` points the `sidekick` command at `app` below.
"""

from __future__ import annotations

import os
import sys

import typer
from rich.console import Console
from rich.text import Text

from sidekick.agents.ask.command import ask
from sidekick.agents.cmd.command import cmd
from sidekick.agents.commit.command import commit
from sidekick.agents.doctor.command import doctor
from sidekick.agents.explain.command import explain
from sidekick.agents.readme.command import readme
from sidekick.agents.repo.command import repo
from sidekick.agents.research.command import research
from sidekick.agents.secrets.command import secrets

cli = typer.Typer(
    help="Personal AI agents built with the Claude Agent SDK.",
    no_args_is_help=True,
)
err = Console(stderr=True)

# Hints for well-known errors, checked in order: (words to look for, what to do).
HINTS = [
    (
        ("api key",),
        "環境変数 ANTHROPIC_API_KEY を確認してください。Pro プランで使うなら、削除すればログインが使われます"
        "(sidekick doctor でも確認できます)。",
    ),
    (
        ("authenticate", "login", "oauth", "401"),
        "claude auth login を実行して、ログインし直してください(sidekick doctor でも確認できます)。",
    ),
]


@cli.callback()
def main() -> None:
    """Personal AI agents built with the Claude Agent SDK."""


cli.command()(commit)
cli.command()(research)
cli.command()(explain)
cli.command()(cmd)
cli.command()(ask)
cli.command()(repo)
cli.command()(secrets)
cli.command()(readme)
cli.command()(doctor)


def app() -> None:
    """Run sidekick, showing an unexpected error as one short message instead of a traceback.

    Set SIDEKICK_DEBUG=1 to see the full traceback.
    """
    if os.environ.get("SIDEKICK_DEBUG"):
        cli()
        return

    try:
        cli()
    except Exception as e:  # errors the agents do not handle themselves, such as an expired login
        message = str(e).strip() or type(e).__name__
        err.print(Text.assemble(("Error: ", "red"), message))
        hint = next((h for words, h in HINTS if any(w in message.lower() for w in words)), None)
        if hint:
            err.print(hint)
        err.print("[dim]詳しい情報を見るには、環境変数 SIDEKICK_DEBUG=1 を付けて実行してください。[/dim]")
        sys.exit(1)

