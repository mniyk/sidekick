"""Explain a source file line by line in Japanese.

The agent can only read files in the current folder: it cannot edit them or run commands.
"""

from __future__ import annotations

from collections.abc import Callable
from importlib.resources import files
from pathlib import Path

from claude_agent_sdk import AssistantMessage, ClaudeAgentOptions, ResultMessage, query

READ_ONLY_TOOLS = ["Read", "Grep", "Glob"]


class SourceError(RuntimeError):
    """The file cannot be explained (missing, not text, empty, or a bad line range)."""


class AgentError(RuntimeError):
    """The agent did not return an explanation."""


def load_prompt() -> str:
    return files(__package__).joinpath("prompt.md").read_text(encoding="utf-8")


def parse_lines(spec: str) -> tuple[int, int]:
    """Turn "10-25" into (10, 25), and "10" into (10, 10)."""
    start_text, _, end_text = spec.partition("-")
    try:
        start = int(start_text)
        end = int(end_text) if end_text else start
    except ValueError:
        raise ValueError(f"'{spec}' is not a line range. Use a form like 10-25.") from None
    if start < 1 or end < start:
        raise ValueError(f"'{spec}' is not a valid range. The start must be 1 or more and not after the end.")
    return start, end


def read_source(path: Path) -> list[str]:
    data = path.read_bytes()
    if b"\0" in data:
        raise SourceError(f"{path} does not look like a text file.")
    lines = data.decode("utf-8", errors="replace").splitlines()
    if not lines:
        raise SourceError(f"{path} is empty.")
    return lines


def number_lines(lines: list[str], start: int, end: int) -> str:
    width = len(str(end))
    return "\n".join(f"{n:>{width}} | {lines[n - 1]}" for n in range(start, end + 1))


def describe_step(name: str, tool_input: dict) -> str | None:
    """Turn a tool call into a short line for the progress display."""
    if name == "Read":
        return f"Reading: {tool_input.get('file_path', '')}"
    if name == "Grep":
        return f"Searching: {tool_input.get('pattern', '')}"
    if name == "Glob":
        return f"Looking for: {tool_input.get('pattern', '')}"
    return None


async def explain(
    path: Path,
    line_range: tuple[int, int] | None = None,
    on_step: Callable[[str], None] | None = None,
) -> str:
    lines = read_source(path)
    total = len(lines)
    start, end = line_range or (1, total)
    if start > total:
        raise SourceError(f"{path} has only {total} lines.")
    end = min(end, total)

    scope = "the whole file" if (start, end) == (1, total) else f"lines {start}-{end} of {total}"
    prompt = (
        f"File: {path.as_posix()} ({scope})\n\n"
        f"```\n{number_lines(lines, start, end)}\n```"
    )

    options = ClaudeAgentOptions(
        system_prompt=load_prompt(),
        tools=READ_ONLY_TOOLS,
        allowed_tools=READ_ONLY_TOOLS,
        permission_mode="dontAsk",
        setting_sources=[],
        cwd=Path.cwd(),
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
        reason = result.result if result and result.result else "no explanation was returned"
        raise AgentError(f"The explanation failed: {reason}")
    return result.result

