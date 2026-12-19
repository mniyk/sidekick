"""Compare README.md with the code, and write a fixed version.

The agent can only read files. It returns the new README and we show the diff;
the file is changed only after the user agrees.
"""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from dataclasses import dataclass, field
from importlib.resources import files
from pathlib import Path

from claude_agent_sdk import AssistantMessage, ClaudeAgentOptions, ResultMessage, query

READ_ONLY_TOOLS = ["Read", "Grep", "Glob"]
README_NAMES = ["README.md", "Readme.md", "readme.md"]

WRITE_INSTRUCTIONS = """
## Your task

Return the complete new README in `readme`, and a short list of what you changed, in Japanese,
in `changes`.

- Keep everything that is still correct exactly as it is: wording, order, headings, language and
  formatting. Change only what is wrong or missing.
- Add missing items in the place and style of the items around them.
- If there is no README, write a new one in English: what it is, requirements, installation, usage
  and project structure.
- If nothing needs to change, return the current README unchanged and an empty `changes` list.
"""

WRITE_SCHEMA = {
    "type": "object",
    "properties": {
        "readme": {"type": "string", "description": "The complete new README.md."},
        "changes": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["readme", "changes"],
    "additionalProperties": False,
}


class ReadmeError(RuntimeError):
    """The project or README could not be read."""


class AgentError(RuntimeError):
    """The agent did not return a result."""


@dataclass
class Project:
    root: Path
    readme_path: Path
    readme: str  # empty when there is no README
    crlf: bool  # the README uses Windows line endings
    tracked: list[str] = field(default_factory=list)


@dataclass
class Rewrite:
    readme: str
    changes: list[str]


def load_project() -> Project:
    proc = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if proc.returncode != 0:
        raise ReadmeError("Not a git repository. Run this inside a repository.")
    root = Path(proc.stdout.strip())

    tracked = subprocess.run(
        ["git", "ls-files"], cwd=root,
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    ).stdout.splitlines()

    readme_path = next((root / n for n in README_NAMES if (root / n).is_file()), root / "README.md")
    if readme_path.is_file():
        raw = readme_path.read_bytes()
        text = raw.decode("utf-8", errors="replace").replace("\r\n", "\n")
        crlf = b"\r\n" in raw
    else:
        text, crlf = "", False
    return Project(root=root, readme_path=readme_path, readme=text, crlf=crlf, tracked=tracked)


def build_prompt(project: Project) -> str:
    readme = project.readme if project.readme else "(there is no README yet)"
    return (
        f"## Files tracked in the repository\n```\n" + "\n".join(project.tracked) + "\n```\n\n"
        f"## Current {project.readme_path.name}\n````markdown\n{readme}\n````"
    )


def describe_step(name: str, tool_input: dict) -> str | None:
    """Turn a tool call into a short line for the progress display."""
    if name == "Read":
        return f"Reading: {tool_input.get('file_path', '')}"
    if name == "Grep":
        return f"Searching: {tool_input.get('pattern', '')}"
    if name == "Glob":
        return f"Looking for: {tool_input.get('pattern', '')}"
    return None


async def rewrite(project: Project, on_step: Callable[[str], None] | None = None) -> Rewrite:
    base = files(__package__).joinpath("prompt.md").read_text(encoding="utf-8")
    options = ClaudeAgentOptions(
        system_prompt=base + WRITE_INSTRUCTIONS,
        tools=READ_ONLY_TOOLS,
        allowed_tools=READ_ONLY_TOOLS,
        permission_mode="dontAsk",
        setting_sources=[],
        cwd=project.root,
        output_format={"type": "json_schema", "schema": WRITE_SCHEMA},
    )
    result: ResultMessage | None = None
    async for message in query(prompt=build_prompt(project), options=options):
        if isinstance(message, AssistantMessage) and on_step:
            for block in message.content:
                step = describe_step(getattr(block, "name", ""), getattr(block, "input", None) or {})
                if step:
                    on_step(step)
        elif isinstance(message, ResultMessage):
            result = message
    if result is None or result.is_error:
        reason = result.result if result and result.result else "no result was returned"
        raise AgentError(f"The README check failed: {reason}")

    data = result.structured_output
    if not isinstance(data, dict) or not data.get("readme", "").strip():
        raise AgentError("The agent did not return a README.")
    text = data["readme"].replace("\r\n", "\n").rstrip("\n") + "\n"
    return Rewrite(readme=text, changes=[c.strip() for c in data["changes"] if c.strip()])


def save(project: Project, text: str) -> None:
    project.readme_path.write_text(text, encoding="utf-8", newline="\r\n" if project.crlf else "\n")

