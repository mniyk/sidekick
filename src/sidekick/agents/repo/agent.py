"""Look into a GitHub repository and write a report on it in Japanese.

We collect the repository's data with `gh` ourselves. The agent can only search the web and read web
pages: it cannot touch files or run commands.
"""

from __future__ import annotations

import json
import re
import subprocess
from collections.abc import Callable
from datetime import date
from importlib.resources import files

from claude_agent_sdk import AssistantMessage, ClaudeAgentOptions, ResultMessage, query

WEB_TOOLS = ["WebSearch", "WebFetch"]
MAX_README_CHARS = 30_000
REPO_PATTERN = re.compile(
    r"^(?:(?:https?://)?(?:www\.)?github\.com/|git@github\.com:)?"
    r"(?P<owner>[A-Za-z0-9-]+)/(?P<name>[A-Za-z0-9._-]+?)(?:\.git)?(?:/.*)?$"
)


class RepoError(RuntimeError):
    """The repository could not be read with gh."""


class AgentError(RuntimeError):
    """The agent did not return a report."""


def parse_repo(spec: str) -> str:
    """Turn "owner/name" or a GitHub URL into "owner/name"."""
    match = REPO_PATTERN.match(spec.strip())
    if not match:
        raise ValueError(f"'{spec}' is not a GitHub repository. Use owner/name or a github.com URL.")
    return f"{match['owner']}/{match['name']}"


def gh_api(path: str, *, raw: bool = False) -> str:
    args = ["gh", "api", path]
    if raw:
        args += ["-H", "Accept: application/vnd.github.raw+json"]
    try:
        proc = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace")
    except FileNotFoundError:
        raise RepoError("gh is not installed. Install the GitHub CLI and run `gh auth login`.") from None
    if proc.returncode != 0:
        raise RepoError(proc.stderr.strip() or f"gh api {path} failed")
    return proc.stdout


def collect(repo: str) -> str:
    """Gather the repository's data into text for the prompt."""
    info = json.loads(gh_api(f"repos/{repo}"))
    languages = json.loads(gh_api(f"repos/{repo}/languages"))
    releases = json.loads(gh_api(f"repos/{repo}/releases?per_page=5"))
    try:
        readme = gh_api(f"repos/{repo}/readme", raw=True)
    except RepoError:  # no README
        readme = ""

    if len(readme) > MAX_README_CHARS:
        readme = readme[:MAX_README_CHARS] + "\n\n[The README was cut here.]"

    data = {
        "name": info.get("full_name"),
        "url": info.get("html_url"),
        "description": info.get("description"),
        "homepage": info.get("homepage"),
        "topics": info.get("topics"),
        "stars": info.get("stargazers_count"),
        "forks": info.get("forks_count"),
        "open_issues_and_pull_requests": info.get("open_issues_count"),
        "license": (info.get("license") or {}).get("spdx_id"),
        "created_at": info.get("created_at"),
        "last_push": info.get("pushed_at"),
        "archived": info.get("archived"),
        "is_fork": info.get("fork"),
        "languages_bytes": languages,
        "recent_releases": [
            {"tag": r.get("tag_name"), "published_at": r.get("published_at")} for r in releases
        ],
    }
    return (
        f"## Repository data\n```json\n{json.dumps(data, ensure_ascii=False, indent=2)}\n```\n\n"
        f"## README\n{readme or '(no README)'}"
    )


def load_prompt() -> str:
    text = files(__package__).joinpath("prompt.md").read_text(encoding="utf-8")
    return text.replace("{today}", date.today().isoformat())


def describe_step(name: str, tool_input: dict) -> str | None:
    """Turn a tool call into a short line for the progress display."""
    if name == "WebSearch":
        return f"Searching: {tool_input.get('query', '')}"
    if name == "WebFetch":
        return f"Reading: {tool_input.get('url', '')}"
    return None


async def report(repo: str, on_step: Callable[[str], None] | None = None) -> str:
    if on_step:
        on_step(f"Collecting data on {repo}...")
    prompt = collect(repo)

    options = ClaudeAgentOptions(
        system_prompt=load_prompt(),
        tools=WEB_TOOLS,
        allowed_tools=WEB_TOOLS,
        permission_mode="dontAsk",
        setting_sources=[],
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
        reason = result.result if result and result.result else "no report was returned"
        raise AgentError(f"The report failed: {reason}")
    return result.result

