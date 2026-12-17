# backtabs

Your computer crashed and every AI coding session went with it. The conversations
are still on disk. `backtabs` lists them and reopens each in its own tab.

Works with Claude Code and agy (Google Antigravity CLI). Python 3.9+, no dependencies.

## Install

    brew install thepixelabs/tap/backtabs

Without Homebrew, with [uv](https://docs.astral.sh/uv/):

    uv tool install git+https://github.com/thepixelabs/backtabs

## Use

    backtabs

It lists what you were working on and asks which to reopen:

      1  claude  May 17 23:41  Fix the login redirect
                 ~/code/webapp
      2  agy     May 17 23:02  Draft release notes
                 ~/code/cli  [skips permissions]

    Which ones? (e.g. 1 3 5-7, all, or Enter to quit):

Tabs open in iTerm2 or tmux; Terminal.app gets one window per session.
Elsewhere, the commands are printed.

A session marked `[skips permissions]` was running with
`--dangerously-skip-permissions`, and is reopened the same way.

| Option | Does |
|---|---|
| `backtabs 1 3` | reopen without the prompt |
| `--ask-permissions` | never add the skip flag |
| `--print` | show the commands, open nothing |
| `--hours 72` | look further back than 12 hours |
| `--now` | only your terminal crashed, not the computer |

## What it reads

- `~/.claude/projects/` (or `$CLAUDE_CONFIG_DIR`)
- `~/.gemini/antigravity-cli/`

It only reads these, and makes no network requests. It saves the last list to
`~/.cache/backtabs/last.json`, which contains your session titles and folders.

## Limits

- It can't know which tabs were open. It lists sessions by recent activity.
- Running commands and unfinished tasks are not restarted.
- Apart from the permissions flag, your original command-line flags are not restored.
- These file formats are internal to each tool and can change in any release.

## License

MIT
