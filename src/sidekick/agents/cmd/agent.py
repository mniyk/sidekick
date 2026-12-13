"""Suggest a shell command for a request in Japanese, and explain it.

The agent never runs anything. It can read files in the current folder, but cannot edit them or run
commands.
"""

from __future__ import annotations

import os
import platform
import subprocess
import sys
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path

from claude_agent_sdk import ClaudeAgentOptions, ResultMessage, query

READ_ONLY_TOOLS = ["Read", "Grep", "Glob"]

SCHEMA = {
    "type": "object",
    "properties": {
        "command": {
            "type": "string",
            "description": "The command, ready to paste. Empty when no command can do it.",
        },
        "explanation": {
            "type": "string",
            "description": "Markdown in Japanese explaining the command part by part.",
        },
        "caution": {
            "type": "string",
            "description": "A warning in Japanese when the command is risky, or an empty string.",
        },
    },
    "required": ["command", "explanation", "caution"],
    "additionalProperties": False,
}


class AgentError(RuntimeError):
    """The agent did not return a suggestion."""


@dataclass
class Suggestion:
    command: str
    explanation: str
    caution: str = ""


def detect_os() -> str:
    if sys.platform == "win32":
        return "Windows"
    if sys.platform == "darwin":
        return "macOS"
    if "microsoft" in platform.release().lower():
        return "Linux (WSL)"
    return "Linux"


def detect_shell() -> str:
    if sys.platform == "win32":
        # Git Bash sets MSYSTEM. Otherwise assume PowerShell, the usual Windows terminal.
        return "bash (Git Bash)" if os.environ.get("MSYSTEM") else "PowerShell 7"
    return Path(os.environ.get("SHELL", "")).name or "bash"


def git_context(cwd: Path) -> str:
    try:
        proc = subprocess.run(
            ["git", "branch", "--show-current"],
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except FileNotFoundError:
        return "git is not installed"
    if proc.returncode != 0:
        return "not a git repository"
    branch = proc.stdout.strip()
    return f"a git repository, on branch {branch}" if branch else "a git repository"


def load_prompt() -> str:
    return files(__package__).joinpath("prompt.md").read_text(encoding="utf-8")


def build_prompt(request: str, *, os_name: str, shell: str, cwd: Path) -> str:
    return (
        f"Operating system: {os_name}\n"
        f"Shell: {shell}\n"
        f"Current folder: {cwd} ({git_context(cwd)})\n\n"
        f"What the user wants to do:\n{request}"
    )


async def suggest(request: str, shell: str | None = None) -> Suggestion:
    cwd = Path.cwd()
    prompt = build_prompt(request, os_name=detect_os(), shell=shell or detect_shell(), cwd=cwd)
    options = ClaudeAgentOptions(
        system_prompt=load_prompt(),
        tools=READ_ONLY_TOOLS,
        allowed_tools=READ_ONLY_TOOLS,
        permission_mode="dontAsk",
        setting_sources=[],
        cwd=cwd,
        output_format={"type": "json_schema", "schema": SCHEMA},
    )

    result: ResultMessage | None = None
    async for message in query(prompt=prompt, options=options):
        if isinstance(message, ResultMessage):
            result = message
    if result is None:
        raise AgentError("The agent ended without a result.")

    data = result.structured_output
    if result.is_error or not isinstance(data, dict):
        raise AgentError(result.result or f"The agent stopped with '{result.subtype}'.")
    return Suggestion(
        command=data["command"].strip(),
        explanation=data["explanation"].strip(),
        caution=data["caution"].strip(),
    )

