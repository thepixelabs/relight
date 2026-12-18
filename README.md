# relight

Your computer crashed and every AI coding session went with it. The conversations
are still on disk. `relight` lists them and reopens each in its own tab.

Works with Claude Code, Gemini (through Google Antigravity CLI, `agy`), Codex and Copilot CLI.
Python 3.9+, no dependencies.

## Run it

    git clone https://github.com/thepixelabs/relight
    cd relight
    python3 -m relight

Nothing to install. Python 3.9 or newer.

It opens an interactive picker grouped by time (open at crash, just before
restart, earlier that day, earlier days), with an Ember header and a live
command preview:

- `↑`/`↓` or `j`/`k` move, `Space` pick, `a` select all, `n` clear
- `g` cycle grouping (`Time`, `Folder`, `Agent`), `/` filter, `p` toggle ask-permissions
- `f` force-open the highlighted session in a new window even if running, `r` refresh live running status
- Type numbers (e.g. `1 3 5-7`) and press `Enter`, or `Enter` to reopen selected (or the highlighted row)
- Reopened sessions are marked `[opened]` and the picker stays open until you press `q`; if you close a tab and hit `Enter` again, `relight` re-checks `ps` live and reopens it automatically

When piped, with `--plain`, or when `TERM=dumb`, it prints the plain text list instead:

      1  claude  May 17 23:41  Fix the login redirect
                 ~/code/webapp
      2  gemini  May 17 23:02  Draft release notes
                 ~/code/cli  [skips permissions]

    Which ones? (e.g. 1 3 5-7, all, or Enter to quit):

Each one reopens in iTerm2, Terminal.app or tmux, in its own folder.
In other terminals the commands are printed for you to run. Set `NO_COLOR=1` to
disable color in the picker.

A session marked `[skips permissions]` was running with
its tool's skip-permissions flag, and is reopened the same way.

| Add to the command | Does |
|---|---|
| `1 3` (or `5-7`, `all`) | reopen those without being asked |
| `--hours 72` | look further back than 12 hours |
| `--now` | only your terminal crashed, not the computer |
| `--print` | show the commands, open nothing |
| `--ask-permissions` | never add a skip-permissions flag |
| `--refresh` | build the list again instead of reusing the saved one |
| `--plain` | print the plain text list instead of the interactive picker |
| `--terminal iterm` | force `iterm`, `terminal`, or `tmux` instead of auto-detecting |
| `--version` | print the version and exit |

The list is saved after the first run, so its numbers stay the same no matter
how often you run it or how many sessions you reopen. Sessions that are still
running are marked `[already open]` and are not opened twice.

## What it reads

| Agent | Folder | Override |
|---|---|---|
| Claude Code | `~/.claude/projects/` and `~/.claude/sessions/` | `CLAUDE_CONFIG_DIR` |
| Gemini (`agy`) | `~/.gemini/antigravity-cli/` | |
| Codex | `~/.codex/sessions/` | `CODEX_HOME` |
| Copilot CLI | `~/.copilot/session-state/` | `COPILOT_HOME` |

The open source `gemini` CLI is a different program and is not supported.
Codex support follows its published source and has not been run against a real install.

It only reads these, and makes no network requests. It saves the last list to
`~/.cache/relight/last.json` (or under `$XDG_CACHE_HOME`, mode `600`), which
contains your session titles, folders, and IDs.

## Limits

- It can't always tell what was open when the crash happened. For Claude Code (leftover `~/.claude/sessions/` PID files), Gemini/`agy` (CLI logs without a clean shutdown), and Copilot CLI (transcripts without `session.shutdown`), it flags sessions that appear to have been running (`[open at crash]`). For Codex, or when those markers are unavailable, it falls back to recent activity.
- Resuming a Claude Code session in an untrusted folder (including `~`) stops on Claude's "Do you trust the files in this folder?" prompt until you confirm it.
- Running commands and unfinished tasks are not restarted.
- Apart from the permissions flag, your original command-line flags are not restored.
- These file formats are internal to each tool and can change in any release.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT
