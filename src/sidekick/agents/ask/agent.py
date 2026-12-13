"""Answer a question about the code in the current project, in Japanese.

The agent can only read files in the project: it cannot edit them or run commands.
"""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from importlib.resources import files
from pathlib import Path

from claude_agent_sdk import AssistantMessage, ClaudeAgentOptions, ResultMessage, query

READ_ONLY_TOOLS = ["Read", "Grep", "Glob"]


class AgentError(RuntimeError):
    """The agent did not return an answer."""


def load_prompt() -> str:
    return files(__package__).joinpath("prompt.md").read_text(encoding="utf-8")


def project_root(cwd: Path) -> Path:
    """The top of the git repository around cwd, or cwd itself outside a repository."""
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except FileNotFoundError:  # git is not installed
        return cwd
    return Path(proc.stdout.strip()) if proc.returncode == 0 else cwd


def describe_step(name: str, tool_input: dict) -> str | None:
    """Turn a tool call into a short line for the progress display."""
    if name == "Read":
        return f"Reading: {tool_input.get('file_path', '')}"
    if name == "Grep":
        return f"Searching: {tool_input.get('pattern', '')}"
    if name == "Glob":
        return f"Looking for: {tool_input.get('pattern', '')}"
    return None


async def ask(question: str, on_step: Callable[[str], None] | None = None) -> str:
    cwd = Path.cwd().resolve()
    root = project_root(cwd).resolve()
    try:
        where = cwd.relative_to(root).as_posix()
    except ValueError:  # paths spelled differently (drive letter case, links): fall back
        where = str(cwd)
    prompt = (
        f"Project folder: {root}\n"
        f"The user is in: {where} (relative to the project folder)\n\n"
        f"Question:\n{question}"
    )

    options = ClaudeAgentOptions(
        system_prompt=load_prompt(),
        tools=READ_ONLY_TOOLS,
        allowed_tools=READ_ONLY_TOOLS,
        permission_mode="dontAsk",
        setting_sources=[],
        cwd=root,
    )

    result: ResultMessage | None = None
    async for message in query(prompt=prompt, options=options):
        if isinstance(message, AssistantMessage) and on_step:
            for block in message.content:
                step = describe_step(getattr(block, "name", ""), getattr(block, "input", None) or {})
                if step:
                    on_step(step)
        elif isinstance(message, ResultMessage):
            result = message

    if result is None or result.is_error or not result.result:
        reason = result.result if result and result.result else "no answer was returned"
        raise AgentError(f"The question could not be answered: {reason}")
    return result.result

