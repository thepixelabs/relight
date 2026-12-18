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

## Runtime constraints

- **Standard library only.** The TUI uses `curses` (bundled with Python on macOS and Linux).
  No pip packages: relight runs straight from a clone with `python3 -m relight`.
- **Python 3.9 or newer.** macOS ships 3.9, so avoid 3.10+ syntax (`match`, `X | Y` types,
  nested same-type quotes in f-strings). Run tests on `/usr/bin/python3` as well as `python3`.
- **Keep plain mode.** When stdin or stdout is not a TTY, `TERM=dumb`, or `--plain` is set,
  fall back to `cli.show()` and (in a TTY) `cli.ask()`. Scripts and pipes depend on it.
- **Terminal compatibility.** The TUI must fit 80 columns, work on dark and light themes
  (`curses.use_default_colors()`), and respect `NO_COLOR`.
- **Isolation.** The TUI lives in `relight/tui/`. `cli.py` calls it; providers and terminals
  don't know it exists.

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
  cli.py             arguments, saved list, plain show / pick / ask, TUI launch, reopen
  boot.py            time of the last start (macOS sysctl, Linux /proc/stat)
  sources.py         asks every provider, applies the time window, sorts
  running.py         which listed sessions are already running (from `ps`)
  terminals.py       opens one command per new iTerm2 tab, Terminal.app window or tmux window
  tui/
    __init__.py      curses loop (`pick_interactive`) and in-place reopen callback
    model.py         pure-Python state, grouping (Time/Folder/Agent), filter, key handling
    render.py        80-col dark/light renderer, NO_COLOR support, key translation
    art.py           Ember ANSI sprite header
  providers/
    base.py          Session, resume commands, skip flags, clean(), JSON helpers
    claude.py        Claude Code
    agy.py           Gemini, through Google's Antigravity CLI (`agy`)
    codex.py         OpenAI Codex CLI
    copilot.py       GitHub Copilot CLI
tests/
  test_relight.py    CLI, providers, terminals, cache, and running-session tests
  test_tui.py        TUI grouping, filtering, key-to-action, and plain-fallback tests
site/                the landing page (static, deployed separately; leave it alone)
```

### The flow

1. `cli.main()` parses arguments. With numbers on the command line it loads the saved list.
2. Otherwise `cli.scan()` gets the cutoff: the last start time from `boot.boot_time()`, or now
   with `--now`. If a saved list exists for the same cutoff and `--hours`, it is reused.
3. If not, `sources.find(cutoff, hours)` calls each provider's `sessions(root, before, since)`,
   keeps sessions active within `hours` before the cutoff, or whose file was written in the
   two hours before it, and sorts newest first. The result is saved.
4. `cli.choose_interactive()` launches `tui.pick_interactive()` when in a TTY (unless `--plain`
   or `TERM=dumb`). With a detected terminal and no `--print`, `_open_for_tui()` opens chosen
   sessions in-place, marks them open, and keeps the TUI running until `q`. In plain or piped
   mode (or on `curses.error`), it falls back to `cli.show()` and `cli.ask()`.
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
    was_open: bool  # evidence the session was still running at cutoff
```

`Session.argv()` builds the resume command from `RESUME` and `SKIP` in `providers/base.py`.

### Providers

Each provider has `default_root()` and `sessions(root, before, since)`. A provider ignores
anything recorded at or after `before`, and skips files last written before `since`
(they can't be in the window; this keeps a run fast with gigabytes of history).

| Tool | Where | Resume | Skip flag | How skip / crash is detected |
|---|---|---|---|---|
| Claude Code | `~/.claude/projects/*/<id>.jsonl` and `sessions/*.json` (`CLAUDE_CONFIG_DIR`) | `claude --resume <id>` | `--dangerously-skip-permissions` | last `permissionMode` is `bypassPermissions`; leftover pre-cutoff `sessions/*.json` marks `was_open` |
| Gemini (`agy`) | `~/.gemini/antigravity-cli/history.jsonl`, titles in `conversation_summaries.db` | `agy --conversation <id>` | `--dangerously-skip-permissions` | last pre-cutoff CLI log for the conversation checks auto-approve and absence of `CLI program exited, shutting down` |
| Codex | `~/.codex/sessions/**/rollout-*.jsonl` (`CODEX_HOME`) | `codex resume <id>` | `--dangerously-bypass-approvals-and-sandbox` | `approval_policy: never` with `permission_profile.type: disabled` (or older `sandbox_policy: danger-full-access`) |
| Copilot CLI | `~/.copilot/session-state/<id>/` (`COPILOT_HOME`) | `copilot --resume=<id>` | `--allow-all` | last `session.permissions_changed` has `allowAllPermissions: true`; no `session.shutdown` after last pre-cutoff event marks `was_open` |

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
