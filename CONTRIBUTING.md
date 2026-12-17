# Contributing to relight

Thanks for helping keep `relight` small and dependable.

## Running tests

Run the full test suite on both macOS system Python (3.9) and your active `python3`:

```sh
/usr/bin/python3 -m unittest discover -s tests -t .
python3 -m unittest discover -s tests -t .
```

To test changes locally without opening terminal windows or overwriting your saved
session list, pass `--print` and a scratch cache directory:

```sh
XDG_CACHE_HOME=/tmp/relight-dev python3 -m relight --print --plain
```

## Code rules

- **Python 3.9+ and standard library only.** `relight` runs straight from a clone with
  no `pip install`. Avoid third-party packages and Python 3.10+ syntax (`match`,
  `X | Y` type unions, nested same-type quotes in f-strings).
- **Read-only on agent data.** Never write to any agent's files. The only file `relight`
  writes is `$XDG_CACHE_HOME/relight/last.json` (default `~/.cache/relight/last.json`,
  mode `600`).
- **No network requests.** Everything stays local.
- **Safe commands and display.** Session IDs must match `SAFE_ID` (`relight/providers/base.py`),
  shell commands must go through `shlex.quote` / `shlex.join` (`relight/terminals.py`),
  and displayed titles/folders must pass through `clean()`.
- **Small files and functions.** Aim for files under 300 lines (500 max) and functions
  under ~60 lines.

## Privacy rule

Never commit real session titles, project paths, session IDs, or usernames in tests,
docs, or examples. Tests must create fake session folders in temporary directories with
a fixed fake boot time; never point tests at a real home directory.

## Adding a provider

1. Create a module in `relight/providers/` exporting `default_root()` and
   `sessions(root, before, since)`. Ignore records at or after `before`, skip files
   whose mtime is older than `since`, and read defensively (skip malformed lines and
   missing fields without crashing).
2. Register the provider in `PROVIDERS` (`relight/providers/__init__.py`) and add its
   command and skip flag to `RESUME` and `SKIP` (`relight/providers/base.py`).
3. Add tests with a fake session folder in `tests/test_relight.py`.
4. Add a row to the "What it reads" table in `README.md`.

## Pull requests

- Keep each PR focused on one change.
- Add tests for every behavior change. For TUI changes, cover state, grouping,
  filtering, key handling, and plain-mode fallback in `tests/test_tui.py`.
- Update `README.md` if you add or change a CLI flag, keybinding, or provider.
- Verify both test commands pass before opening the PR.
