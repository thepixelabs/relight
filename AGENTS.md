# AGENTS.md

A guide for coding agents working on **relight**. Read it before changing anything.

## What relight is for

A computer crashes or restarts while someone has many AI coding agent sessions open in
their terminal. The terminal brings back old text, but the agents behind it are gone.
The conversations are still saved on disk by each agent.

relight finds the sessions that were active before the restart, shows them as a numbered
list, and reopens the ones the user picks. Each one starts in its own folder, in a new
window or tab of the terminal relight was run from.

The person running it has just lost their work and may have dozens of sessions. They
should understand the list at a glance, pick quickly, and never open the wrong one.

## Your task: a better TUI

The owner finds today's list ugly and hard to scan. It is plain `print` output from
`cli.show()`, two lines per session, then an `input()` prompt. The order is by last
activity before the restart, newest first, across every agent. To the owner that reads
as unsorted: tools, folders and dates are interleaved with nothing grouping them.

Build a proper interactive picker. What the owner wants:

- Clearly laid out and good-looking: aligned columns, colour, a header, a footer with keys.
- Grouped or sorted so it is easy to scan. Good options: group by time (just before the
  crash, earlier that day, earlier days) or by project folder, newest first in each group.
  Pick one, and make it obvious which order is in use.
- Move with arrow keys or j/k, select with space, select all, Enter to open, q to quit.
  Typing numbers should still work.
- Show for each session: agent, title, folder, last active, and the two markers
  `skips permissions` and `already open`. Already open rows are dimmed and can't be picked.
- Works in an 80-column terminal, in dark and light themes, and when colour is off
  (`NO_COLOR` set, or not a TTY).

Constraints for the TUI:

- Standard library only. Use `curses` (it ships with Python on macOS and Linux). No pip
  packages: relight is run straight from a clone with `python3 -m relight`.
- Python 3.9 or newer. macOS ships 3.9, so no 3.10+ syntax (`match`, `X | Y` types,
  nested same-type quotes in f-strings). Run the tests on `/usr/bin/python3`.
- Keep the plain mode. When stdin or stdout is not a TTY, print the list as today and keep
  the `Which ones?` prompt; scripts and pipes depend on it. Add a `--plain` flag that forces it.
- Put the TUI in its own module (for example `relight/tui.py`, split further if it grows).
  `cli.py` calls it; providers and terminals don't know it exists.

## Rules that must not break

1. **Read only.** relight never writes to an agent's files. The only file it writes is its
   own list in `~/.cache/relight/last.json` (or under `$XDG_CACHE_HOME`), mode 600.
2. **Numbers never shift.** The list for a restart is built once and saved. Later runs reuse
   it until `--refresh`. This matters because resuming a session rewrites its file, which
   would change the list. `python3 -m relight 3` must open what the user saw as 3. If the
   TUI groups or re-sorts, the number shown next to each row stays the saved one.
3. **Never open a session twice.** `running.running_ids()` marks sessions already running.
   Don't open those.
4. **Safe commands.** Session IDs must match `SAFE_ID` before use. Every command is built
   with `shlex.quote` / `shlex.join` in `terminals.command_line()`. Titles and folders go
   through `clean()` before display, so a title can't send terminal escape codes. Keep all
   three when you change display code.
5. **Skip-permissions only where it was on.** A session gets its tool's skip flag only if
   it had it before the restart. `--ask-permissions` turns that off.
6. **No network.** Nothing in relight makes a network request.

## How it is built

```
relight/
  __main__.py        python3 -m relight -> cli.main()
  cli.py             arguments, saved list, show / pick / ask, reopen
  boot.py            time of the last start (macOS sysctl, Linux /proc/stat)
  sources.py         asks every provider, applies the time window, sorts
  running.py         which listed sessions are already running (from `ps`)
  terminals.py       opens one command per new iTerm2 tab, Terminal.app window or tmux window
  providers/
    base.py          Session, resume commands, skip flags, clean(), JSON helpers
    claude.py        Claude Code
    agy.py           Gemini, through Google's Antigravity CLI (`agy`)
    codex.py         OpenAI Codex CLI
    copilot.py       GitHub Copilot CLI
tests/test_relight.py
site/                the landing page (static, deployed separately; leave it alone)
```

### The flow

1. `cli.main()` parses arguments. With numbers on the command line it loads the saved list.
2. Otherwise `cli.scan()` gets the cutoff: the last start time from `boot.boot_time()`, or now
   with `--now`. If a saved list exists for the same cutoff and `--hours`, it is reused.
3. If not, `sources.find(cutoff, hours)` calls each provider's `sessions(root, before, since)`,
   keeps sessions active within `hours` before the cutoff, or whose file was written in the
   two hours before it, and sorts newest first. The result is saved.
4. `cli.show()` prints the list; `cli.ask()` reads the choice; `cli.pick()` parses `1 3 5-7`
   or `all`.
5. `cli.reopen()` drops sessions that are already open, then `terminals.open_all()` opens one
   new window or tab per session, each running `cd <folder> && <resume command>`.
   With `--print`, or in an unknown terminal, it prints those commands instead.

### Session

```python
@dataclass
class Session:
    tool: str       # "claude", "gemini", "codex", "copilot"
    id: str         # the agent's own session id
    cwd: str        # folder the session ran in
    title: str      # already cleaned, max 70 chars
    last: float     # last activity before the cutoff (epoch seconds)
    touched: float  # file modification time, 0 if unknown
    skip: bool      # was skipping permission prompts
```

`Session.argv()` builds the resume command from `RESUME` and `SKIP` in `providers/base.py`.

### Providers

Each provider has `default_root()` and `sessions(root, before, since)`. A provider ignores
anything recorded at or after `before`, and skips files last written before `since`
(they can't be in the window; this keeps a run fast with gigabytes of history).

| Tool | Where | Resume | Skip flag | How skip is detected |
|---|---|---|---|---|
| Claude Code | `~/.claude/projects/*/<id>.jsonl` (`CLAUDE_CONFIG_DIR`) | `claude --resume <id>` | `--dangerously-skip-permissions` | last `permissionMode` is `bypassPermissions` |
| Gemini (`agy`) | `~/.gemini/antigravity-cli/history.jsonl`, titles in `conversation_summaries.db` | `agy --conversation <id>` | `--dangerously-skip-permissions` | the last CLI log that used the conversation says it was auto-approving |
| Codex | `~/.codex/sessions/**/rollout-*.jsonl` (`CODEX_HOME`) | `codex resume <id>` | `--dangerously-bypass-approvals-and-sandbox` | `approval_policy: never` with `permission_profile.type: disabled` (or older `sandbox_policy: danger-full-access`) |
| Copilot CLI | `~/.copilot/session-state/<id>/` (`COPILOT_HOME`) | `copilot --resume=<id>` | `--allow-all` | last `session.permissions_changed` has `allowAllPermissions: true` |

Notes:

- These formats are internal to each tool and change between releases. Read defensively:
  skip bad lines, never crash on a missing field.
- Claude sub-agent transcripts live one folder deeper and are not listed. Codex sub-agent
  sessions are skipped by their `source`. agy child conversations are skipped by
  `parent_conversation_id`.
- Codex support was written from OpenAI's published source and has **not** been run against
  a real install. Copilot was checked against real sessions.
- To add a provider: a new module in `providers/`, an entry in `PROVIDERS`, `RESUME` and
  `SKIP`, a row in the README table, and a test with a small fake session folder.

### Terminals

`terminals.detect()` uses `$TMUX`, then `$TERM_PROGRAM` (`iTerm.app`, `Apple_Terminal`).
iTerm2: the first session opens a new window, the rest open as tabs in that window, each
addressed by window id so nothing is typed into whatever window happens to be in front.
Terminal.app has no scriptable new tab, so each session gets a window. tmux: a new window
per session. Anything else prints the commands.

## Working on it

Run the tests on both Pythons:

```sh
/usr/bin/python3 -m unittest discover -s tests -t .
python3 -m unittest discover -s tests -t .
```

- Tests use fake session folders in a temp directory and a fixed fake boot time. Never point
  tests at a real home folder.
- Add a test for every change in behaviour. For the TUI, test the parts that don't need a
  screen: grouping, sorting, the key-to-action mapping, the plain fallback.
- To try it without opening anything, use `--print`: it prints commands instead of opening
  windows. Use a scratch `XDG_CACHE_HOME` so you don't replace the user's saved list.
- Never commit real session titles, folders, IDs or user names. Examples are made up.
- Files stay under 300 lines (500 at most), functions under about 60 lines.
- Keep the README's usage section in step with any new key or flag.
