# sidekick

Personal AI agents built with the [Claude Agent SDK](https://code.claude.com/docs/en/agent-sdk/overview).
Each agent is a subcommand of one CLI, `sidekick`.

## Agents

| Command | What it does |
| --- | --- |
| `sidekick commit` | Drafts a Conventional Commits message for the staged changes, shows a Japanese translation, and copies the message to the clipboard |
| `sidekick research "<topic>"` | Researches a topic on the web and shows a report in Japanese, with sources |
| `sidekick explain <file>` | Explains a source file line by line in Japanese |
| `sidekick repo <owner/name>` | Looks into a GitHub repository and reports what it is, in Japanese |
| `sidekick ask "<question>"` | Answers a question about the code in the current project, in Japanese, pointing to files and lines |
| `sidekick cmd "<request>"` | Suggests a shell command for a request in Japanese, explains it, and copies it to the clipboard |
| `sidekick doctor` | Checks that everything sidekick needs is set up on this machine |
| `sidekick secrets` | Finds secrets in the commits and staged changes with Gitleaks, and explains what to do |
| `sidekick readme` | Fixes README.md where it no longer matches the code, after showing the diff |

## Requirements

- Python 3.12 or later
- [uv](https://docs.astral.sh/uv/)
- Git
- [GitHub CLI](https://cli.github.com/) signed in (`gh auth login`), for `sidekick repo`
- Claude Code signed in with a Claude plan (run `claude`, then `/login`), or an `ANTHROPIC_API_KEY` environment variable
- [Gitleaks](https://github.com/gitleaks/gitleaks), for `sidekick secrets` (`winget install --id Gitleaks.Gitleaks -e` on Windows, `sudo apt install gitleaks` on Kali)

## Installation

```bash
git clone https://github.com/mniyk/sidekick.git
cd sidekick
uv tool install -e .
```

`uv tool install` puts the `sidekick` command on your PATH, so it works in any directory.
With `-e` (editable), it runs the code in this folder, so edits to the source take effect right away.

If the shell cannot find `sidekick`, run `uv tool update-shell` and open a new terminal.

After adding a dependency or changing `[project.scripts]` in `pyproject.toml`, reinstall:

```bash
uv tool install -e . --reinstall
```

To remove it:

```bash
uv tool uninstall sidekick
```

To check the setup, run `sidekick doctor`. It checks Git, Claude Code, the Claude login (with one short message to Claude), the API key, the GitHub CLI, Gitleaks and the clipboard, and shows how to fix anything missing.

## Usage

### `sidekick commit`

Run it inside any Git repository after staging your changes.

```bash
git add .
sidekick commit
```

- The agent reads the staged diff and can open files in the repository, but it cannot edit files or commit.
- The message follows [the commit convention](src/sidekick/agents/commit/convention.md).
- If the branch name looks like `fix/42-cart-total`, `Refs: #42` is added. Use `-r 42` to set issue numbers yourself.
- If the staged changes mix more than one purpose, it suggests how to split them.

Paste the copied message with `git commit`.

### `sidekick research`

```bash
sidekick research "Claude Agent SDK の最新動向"
```

- The agent can only search the web and read web pages. It cannot touch files or run commands.
- The report is shown in the terminal. To keep it, redirect it: `sidekick research "..." > report.md`.

### `sidekick explain`

```bash
sidekick explain src/sidekick/cli.py                # the whole file
sidekick explain src/sidekick/cli.py --lines 10-25  # only lines 10 to 25
```

- Each line is explained in Japanese, followed by notes on the language features that appeared.
- The agent can read files in the current folder to see what imported names are. It cannot edit files or run commands.

### `sidekick repo`

```bash
sidekick repo astral-sh/uv
sidekick repo https://github.com/astral-sh/uv
```

- The repository's data (description, stars, languages, license, releases) and README are collected with `gh`.
- The agent reads them and, when needed, the official site or documentation. It can only search and read the web.
- The repository is not cloned.

### `sidekick ask`

```bash
sidekick ask "Claude を呼んでいるのはどこ?"
```

- Inside a Git repository it looks through the whole repository, even when run from a subfolder. Elsewhere it looks through the current folder.
- The answer points to the files and lines it is based on, like `src/sidekick/cli.py:12`.
- The agent can only read files. It cannot edit them or run commands.

### `sidekick cmd`

```bash
sidekick cmd "先週変更した .py ファイルを探したい"
sidekick cmd "ブランチを一覧で見たい" --shell bash
```

- The shell is detected automatically: PowerShell on Windows, bash in Git Bash, and `$SHELL` elsewhere (including WSL). Use `--shell` to choose another one.
- The command is never run. It is shown with an explanation of each part, and copied to the clipboard.
- A warning is shown when the command could delete files, discard changes or do something else hard to undo.

### `sidekick secrets`

```bash
sidekick secrets
```

- Gitleaks scans every commit and the staged changes, which is everything that would be pushed.
- Claude gets the findings with most of each value redacted, and cannot read files, so it never sees a secret in full.
- The command exits with 1 when it finds anything dangerous, so it can be used before `git push`.

### `sidekick readme`

```bash
sidekick readme
```

- The current README is always given to Claude in full, together with the list of tracked files. Claude reads the code to check each part.
- Everything that is still correct is kept as it is. Only what is wrong or missing changes.
- README.md is overwritten only when you answer `y` after reading the diff.

### `sidekick doctor`

```bash
sidekick doctor
```

- Checks Git, Claude Code, the Claude login, the `ANTHROPIC_API_KEY` variable, the GitHub CLI, Gitleaks and the clipboard.
- The login is checked by sending one short message to Claude, so an expired login is found too.
- `✓` means fine, `!` means some commands will not work, and `✗` means sidekick will not work. It exits with 1 when there is a `✗`.

## Project structure

One folder per agent, holding everything that agent needs.

```
src/sidekick/
├── cli.py              # registers each agent's command
└── agents/
    ├── ask/
    │   ├── agent.py        # finds the project folder and lets Claude search it
    │   ├── command.py      # the `sidekick ask` command
    │   └── prompt.md       # how to search and write the answer
    ├── cmd/
    │   ├── agent.py        # detects the shell and asks Claude for a command
    │   ├── command.py      # the `sidekick cmd` command
    │   └── prompt.md       # how to write the command and its explanation
    ├── commit/
    │   ├── agent.py        # calls Claude through the Agent SDK
    │   ├── command.py      # the `sidekick commit` command
    │   └── convention.md   # the commit convention given to Claude
    ├── doctor/
    │   ├── checks.py       # each check, and the one short message to Claude
    │   └── command.py      # the `sidekick doctor` command
    ├── explain/
    │   ├── agent.py        # reads the file and asks Claude to explain it
    │   ├── command.py      # the `sidekick explain` command
    │   └── prompt.md       # how to write the explanation
    ├── readme/
    │   ├── agent.py        # gives Claude the README and the file list, and saves the result
    │   ├── command.py      # the `sidekick readme` command and its diff
    │   └── prompt.md       # what to check in a README
    ├── repo/
    │   ├── agent.py        # collects data with gh and asks Claude for a report
    │   ├── command.py      # the `sidekick repo` command
    │   └── prompt.md       # how to write the report
    ├── research/
    │   ├── agent.py        # lets Claude search and read the web
    │   ├── command.py      # the `sidekick research` command
    │   └── prompt.md       # how to research and write the report
    └── secrets/
        ├── agent.py        # runs Gitleaks and asks Claude to judge the findings
        ├── command.py      # the `sidekick secrets` command
        └── prompt.md       # how to judge a finding and what to advise
```

To add an agent, create a folder under `agents/` and register its command in `cli.py`.

## Development

Set up the development environment (creates `.venv` for your editor):

```bash
uv sync
```

Run from the project folder without installing:

```bash
uv run sidekick --help
```

Unexpected errors are shown as one short message. To see the full traceback, set the `SIDEKICK_DEBUG=1` environment variable.

## License

[MIT](LICENSE)
