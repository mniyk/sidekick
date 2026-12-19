"""Find secrets in what would be pushed, and judge them with Claude.

Gitleaks scans every commit and the staged changes. Claude gets only redacted findings and
cannot read files, so it never sees a secret in full.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from importlib.resources import files
from pathlib import Path

from claude_agent_sdk import ClaudeAgentOptions, ResultMessage, query

# Glob only lists file names. Never give this agent a tool that reads file contents (Read, Grep):
# it would see the secrets unredacted.
NAME_ONLY_TOOLS = ["Glob"]
REDACT_PERCENT = 80

SCHEMA = {
    "type": "object",
    "properties": {
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "integer"},
                    "verdict": {"type": "string", "enum": ["real", "likely_real", "dummy"]},
                    "risk": {"type": "string", "enum": ["high", "medium", "low"]},
                    "reason": {"type": "string"},
                    "action": {"type": "string"},
                },
                "required": ["id", "verdict", "risk", "reason", "action"],
                "additionalProperties": False,
            },
        },
        "summary": {"type": "string"},
    },
    "required": ["findings", "summary"],
    "additionalProperties": False,
}


class ScanError(RuntimeError):
    """Gitleaks or git could not run."""


class AgentError(RuntimeError):
    """The agent did not return a judgment."""


@dataclass
class Finding:
    id: int
    source: str  # "history" or "staged"
    file: str
    line: int
    rule: str
    description: str
    secret: str  # redacted
    match: str  # redacted
    in_current_files: bool
    commit: str = ""
    date: str = ""
    message: str = ""
    # Filled in by Claude:
    verdict: str = ""
    risk: str = ""
    reason: str = ""
    action: str = ""


@dataclass
class Report:
    commits: int
    findings: list[Finding] = field(default_factory=list)
    summary: str = ""


def git(*args: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace"
    )


def repo_root() -> Path:
    proc = git("rev-parse", "--show-toplevel", cwd=Path.cwd())
    if proc.returncode != 0:
        raise ScanError("Not a git repository. Run this inside a repository.")
    return Path(proc.stdout.strip())


def run_gitleaks(root: Path, *, staged: bool) -> list[dict]:
    gitleaks = shutil.which("gitleaks")
    if not gitleaks:
        raise ScanError("gitleaks is not installed. Run `sidekick doctor` to see how to install it.")

    with tempfile.TemporaryDirectory() as tmp:
        report = Path(tmp) / "report.json"
        args = [
            gitleaks, "git",
            "--report-format", "json",
            "--report-path", str(report),
            f"--redact={REDACT_PERCENT}",
            "--exit-code", "0",  # finding leaks is not an error for us
            "--no-banner",
            "--log-level", "error",
        ]
        if staged:
            args.append("--staged")
        args.append(str(root))

        proc = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if proc.returncode != 0:
            raise ScanError(proc.stderr.strip() or "gitleaks failed")
        if not report.exists():
            return []
        text = report.read_text(encoding="utf-8").strip()
        return json.loads(text) if text else []


def scan() -> tuple[Path, Report]:
    root = repo_root()
    has_commits = git("rev-parse", "--verify", "HEAD", cwd=root).returncode == 0
    commits = int(git("rev-list", "--count", "HEAD", cwd=root).stdout.strip() or 0) if has_commits else 0
    tracked = set(git("ls-files", cwd=root).stdout.splitlines())

    raw: list[tuple[str, dict]] = []
    if has_commits:
        raw += [("history", f) for f in run_gitleaks(root, staged=False)]
    raw += [("staged", f) for f in run_gitleaks(root, staged=True)]

    findings = []
    for i, (source, f) in enumerate(raw, start=1):
        path = f.get("File", "").replace("\\", "/")
        findings.append(
            Finding(
                id=i,
                source=source,
                file=path,
                line=f.get("StartLine", 0),
                rule=f.get("RuleID", ""),
                description=f.get("Description", ""),
                secret=f.get("Secret", ""),
                match=f.get("Match", ""),
                in_current_files=path in tracked,
                commit=(f.get("Commit") or "")[:7],
                date=f.get("Date", ""),
                message=(f.get("Message") or "").strip().splitlines()[0] if f.get("Message") else "",
            )
        )
    return root, Report(commits=commits, findings=findings)


def load_prompt() -> str:
    return files(__package__).joinpath("prompt.md").read_text(encoding="utf-8")


def build_prompt(findings: list[Finding]) -> str:
    keys = ["id", "source", "file", "line", "rule", "description", "secret", "match",
            "in_current_files", "commit", "date", "message"]
    data = [{k: getattr(f, k) for k in keys} for f in findings]
    return "Gitleaks findings:\n```json\n" + json.dumps(data, ensure_ascii=False, indent=2) + "\n```"


async def judge(root: Path, report: Report) -> Report:
    options = ClaudeAgentOptions(
        system_prompt=load_prompt(),
        tools=NAME_ONLY_TOOLS,
        allowed_tools=NAME_ONLY_TOOLS,
        permission_mode="dontAsk",
        setting_sources=[],
        cwd=root,
        output_format={"type": "json_schema", "schema": SCHEMA},
    )
    result: ResultMessage | None = None
    async for message in query(prompt=build_prompt(report.findings), options=options):
        if isinstance(message, ResultMessage):
            result = message
    if result is None:
        raise AgentError("The agent ended without a result.")

    data = result.structured_output
    if result.is_error or not isinstance(data, dict):
        raise AgentError(result.result or f"The agent stopped with '{result.subtype}'.")

    by_id = {item["id"]: item for item in data["findings"]}
    for finding in report.findings:
        # A finding Claude skipped is treated as dangerous rather than dropped.
        item = by_id.get(finding.id, {})
        finding.verdict = item.get("verdict", "likely_real")
        finding.risk = item.get("risk", "high")
        finding.reason = item.get("reason", "判断がありませんでした。本物として扱ってください。")
        finding.action = item.get("action", "")
    report.summary = data["summary"].strip()
    return report

