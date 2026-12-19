"""The `sidekick secrets` command."""

from __future__ import annotations

import asyncio

import typer
from rich.console import Console
from rich.panel import Panel
from rich.text import Text

from sidekick.agents.secrets import agent

out = Console()
err = Console(stderr=True)

RISK_STYLE = {"high": ("✗", "red", "危険"), "medium": ("!", "yellow", "注意"), "low": ("✓", "green", "問題なし")}
VERDICT = {"real": "本物", "likely_real": "本物の可能性あり", "dummy": "ダミー"}
SOURCE = {"history": "コミット済み", "staged": "ステージ中"}


def secrets() -> None:
    """Find secrets in the commits and staged changes, and explain what to do."""
    try:
        with err.status("Scanning the commits and staged changes with Gitleaks..."):
            root, report = agent.scan()
        scope = f"コミット {report.commits} 件とステージした変更"

        if not report.findings:
            out.print(f"[green]✓[/green] 秘密情報は見つかりませんでした({scope}を調べました)")
            return

        with err.status(f"Asking Claude about {len(report.findings)} finding(s)..."):
            report = asyncio.run(agent.judge(root, report))
    except (agent.ScanError, agent.AgentError) as e:
        err.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(1)

    out.print(f"{scope}を調べ、{len(report.findings)} 件見つかりました。\n")
    for f in report.findings:
        mark, color, label = RISK_STYLE.get(f.risk, RISK_STYLE["high"])
        where = f"{f.file}:{f.line}"
        if f.commit:
            where += f"(commit {f.commit})"
        body = Text()
        body.append(f"{f.rule}  {f.secret}\n", style="bold")
        body.append(f"{SOURCE.get(f.source, f.source)} / {VERDICT.get(f.verdict, f.verdict)}\n")
        body.append(f.reason)
        if f.action:
            body.append("\n\n→ " + f.action, style="dim")
        out.print(Panel(body, title=f"{mark} {label}  {where}", title_align="left", border_style=color))

    if report.summary:
        out.print(report.summary)

    if any(f.risk == "high" for f in report.findings):
        raise typer.Exit(1)

