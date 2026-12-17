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

It lists your recent sessions and asks which to reopen:

      1  claude  May 17 23:41  Fix the login redirect
                 ~/code/webapp
      2  gemini  May 17 23:02  Draft release notes
                 ~/code/cli  [skips permissions]

    Which ones? (e.g. 1 3 5-7, all, or Enter to quit):

Each one reopens in iTerm2, Terminal.app or tmux, in its own folder.
In other terminals the commands are printed for you to run.

A session marked `[skips permissions]` was running with
its tool's skip-permissions flag, and is reopened the same way.

| Add to the command | Does |
|---|---|
| `1 3` | reopen those without being asked |
| `--ask-permissions` | never add the skip flag |
| `--print` | show the commands, open nothing |
| `--hours 72` | look further back than 12 hours |
| `--now` | only your terminal crashed, not the computer |
| `--refresh` | build the list again |

The list is saved after the first run, so its numbers stay the same no matter
how often you run it or how many sessions you reopen. Sessions that are still
running are marked `[already open]` and are not opened twice.

## What it reads

| Agent | Folder | Override |
|---|---|---|
| Claude Code | `~/.claude/projects/` | `CLAUDE_CONFIG_DIR` |
| Gemini (`agy`) | `~/.gemini/antigravity-cli/` | |
| Codex | `~/.codex/sessions/` | `CODEX_HOME` |
| Copilot CLI | `~/.copilot/session-state/` | `COPILOT_HOME` |

The open source `gemini` CLI is a different program and is not supported.
Codex support follows its published source and has not been run against a real install.

It only reads these, and makes no network requests. It saves the last list to
`~/.cache/relight/last.json`, which contains your session titles and folders.

## Limits

- It can't know what was open. It lists sessions by recent activity.
- Running commands and unfinished tasks are not restarted.
- Apart from the permissions flag, your original command-line flags are not restored.
- These file formats are internal to each tool and can change in any release.

## License

MIT
