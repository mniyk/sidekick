"""The `sidekick doctor` command."""

from __future__ import annotations

import typer
from rich.console import Console
from rich.table import Table
from rich.text import Text

from sidekick.agents.doctor import checks
from sidekick.agents.doctor.checks import Check, Status

out = Console()

MARKS = {
    Status.OK: Text("✓", style="green"),
    Status.WARN: Text("!", style="yellow"),
    Status.FAIL: Text("✗", style="red"),
}


def doctor() -> None:
    """Check that everything sidekick needs is set up on this machine."""
    results: list[Check] = [check() for check in checks.QUICK_CHECKS]
    with out.status("Asking Claude a short question to check the login..."):
        results.append(checks.check_login())
    results += [check() for check in checks.LATER_CHECKS]

    table = Table.grid(padding=(0, 1))
    for result in results:
        table.add_row(MARKS[result.status], Text(result.name, style="bold"), Text(result.detail))
        if result.fix:
            table.add_row("", "", Text(f"→ {result.fix}", style="dim"))
    out.print(table)

    if any(r.status is Status.FAIL for r in results):
        raise typer.Exit(1)

