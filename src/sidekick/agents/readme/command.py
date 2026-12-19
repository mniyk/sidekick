"""The `sidekick readme` command."""

from __future__ import annotations

import asyncio
import difflib

import typer
from rich.console import Console
from rich.text import Text

from sidekick.agents.readme import agent

out = Console()
err = Console(stderr=True)


def show_diff(old: str, new: str, name: str) -> None:
    lines = difflib.unified_diff(
        old.splitlines(), new.splitlines(), fromfile=f"{name} (now)", tofile=f"{name} (new)", lineterm=""
    )
    for line in lines:
        if line.startswith(("+++", "---")):
            style = "bold"
        elif line.startswith("+"):
            style = "green"
        elif line.startswith("-"):
            style = "red"
        elif line.startswith("@@"):
            style = "cyan"
        else:
            style = ""
        out.print(Text(line, style=style))


def readme() -> None:
    """Fix README.md where it no longer matches the code, after showing you the diff."""
    try:
        project = agent.load_project()
        with err.status("Comparing the README with the code...") as status:
            result = asyncio.run(agent.rewrite(project, on_step=status.update))
    except (agent.ReadmeError, agent.AgentError) as e:
        err.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(1)

    name = project.readme_path.name
    if result.readme == project.readme:
        out.print(f"[green]✓[/green] {name} はコードと合っています。変更はありません。")
        return

    show_diff(project.readme, result.readme, name)
    if result.changes:
        out.print("\n[bold]変更内容[/bold]")
        for change in result.changes:
            out.print(Text(f"- {change}"))
    out.print()

    if typer.confirm(f"{name} を上書きしますか?", default=False):
        agent.save(project, result.readme)
        out.print(f"[green]✓[/green] {name} を更新しました。git diff で確認できます。")
    else:
        out.print("何も変更していません。")

