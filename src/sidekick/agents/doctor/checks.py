"""The checks behind `sidekick doctor`.

Each check returns a Check. Only the login check calls Claude, with one short message.
"""

from __future__ import annotations

import asyncio
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from enum import Enum

import pyperclip
from claude_agent_sdk import ClaudeAgentOptions, ResultMessage, query

LOGIN_TIMEOUT_SECONDS = 60


class Status(Enum):
    OK = "ok"  # fine
    WARN = "warn"  # some commands will not work
    FAIL = "fail"  # sidekick will not work


@dataclass
class Check:
    name: str
    status: Status
    detail: str
    fix: str = ""


def run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace")


def first_line(text: str) -> str:
    return text.strip().splitlines()[0] if text.strip() else ""


def on_windows() -> bool:
    return sys.platform == "win32"


def check_git() -> Check:
    path = shutil.which("git")
    if not path:
        fix = "winget install Git.Git" if on_windows() else "sudo apt install git"
        return Check("git", Status.FAIL, "見つかりません(commit と ask で使います)", fix)
    return Check("git", Status.OK, first_line(run(path, "--version").stdout))


def check_claude_code() -> Check:
    path = shutil.which("claude")
    if not path:
        fix = (
            "irm https://claude.ai/install.ps1 | iex"
            if on_windows()
            else "curl -fsSL https://claude.ai/install.sh | bash"
        )
        return Check(
            "Claude Code",
            Status.WARN,
            "見つかりません(ログインやログインのやり直しに必要です)",
            fix,
        )
    return Check("Claude Code", Status.OK, first_line(run(path, "--version").stdout))


def check_api_key() -> Check:
    if os.environ.get("ANTHROPIC_API_KEY"):
        return Check(
            "API key",
            Status.WARN,
            "ANTHROPIC_API_KEY が設定されています。Pro プランではなく API の従量課金になります",
            "使わないなら環境変数 ANTHROPIC_API_KEY を削除してください",
        )
    return Check("API key", Status.OK, "設定なし(Pro プランで動きます)")


async def _ask_claude() -> ResultMessage | None:
    options = ClaudeAgentOptions(
        system_prompt="Reply with exactly: OK",
        tools=[],
        allowed_tools=[],
        permission_mode="dontAsk",
        setting_sources=[],
        max_turns=1,
    )
    result: ResultMessage | None = None
    async for message in query(prompt="OK?", options=options):
        if isinstance(message, ResultMessage):
            result = message
    return result


def check_login() -> Check:
    fix = "claude auth login"
    try:
        result = asyncio.run(asyncio.wait_for(_ask_claude(), LOGIN_TIMEOUT_SECONDS))
    except TimeoutError:
        return Check("Claude login", Status.FAIL, f"{LOGIN_TIMEOUT_SECONDS} 秒待っても返事がありません", "ネットワークを確認してください")
    except Exception as e:  # the SDK raises on login problems
        return Check("Claude login", Status.FAIL, first_line(str(e)) or type(e).__name__, fix)

    if result is None:
        return Check("Claude login", Status.FAIL, "返事がありませんでした", fix)
    if result.is_error:
        return Check("Claude login", Status.FAIL, first_line(result.result or result.subtype), fix)
    return Check("Claude login", Status.OK, "Claude から返事が来ました")


def check_gh() -> Check:
    path = shutil.which("gh")
    if not path:
        fix = "winget install GitHub.cli" if on_windows() else "sudo apt install gh"
        return Check("GitHub CLI", Status.WARN, "見つかりません(repo が使えません)", fix)

    status = run(path, "auth", "status")
    if status.returncode != 0:
        return Check("GitHub CLI", Status.WARN, "ログインしていません(repo が使えません)", "gh auth login")
    # gh prints "Logged in to github.com account NAME (...)" to stderr or stdout depending on version.
    output = status.stdout + status.stderr
    account = next((line.strip().lstrip("✓ ") for line in output.splitlines() if "Logged in" in line), "")
    return Check("GitHub CLI", Status.OK, account or "ログインしています")


def check_gitleaks() -> Check:
    path = shutil.which("gitleaks")
    if not path:
        fix = "winget install --id Gitleaks.Gitleaks -e" if on_windows() else "sudo apt install gitleaks"
        return Check("Gitleaks", Status.WARN, "見つかりません(secrets が使えません)", fix)
    # Some Linux packages print "version is set by build process" instead of a number.
    version = first_line(run(path, "version").stdout)
    return Check("Gitleaks", Status.OK, version if any(ch.isdigit() for ch in version) else "入っています")


def check_clipboard() -> Check:
    try:
        pyperclip.paste()  # reading does not change what is in the clipboard
    except pyperclip.PyperclipException:
        fix = "sudo apt install xclip(Wayland なら wl-clipboard)" if sys.platform.startswith("linux") else ""
        return Check("Clipboard", Status.WARN, "使えません(commit と cmd のコピーが動きません)", fix)
    return Check("Clipboard", Status.OK, "使えます")


QUICK_CHECKS = [check_git, check_claude_code, check_api_key]
LATER_CHECKS = [check_gh, check_gitleaks, check_clipboard]

