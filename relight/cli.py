"""Reopen the AI coding sessions you had before your computer restarted."""
import argparse
import json
import os
import subprocess
import sys
import time
from dataclasses import asdict
from pathlib import Path

from . import __version__, boot, running, sources, terminals


def cache_file():
    base = os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache"
    return Path(base) / "relight" / "last.json"


def save(key, sessions):
    """Keep the list, so its numbers stay the same on every run."""
    path = cache_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {"key": key, "sessions": [asdict(s) for s in sessions]}
    path.write_text(json.dumps(data), encoding="utf-8")
    path.chmod(0o600)


def load(key=None):
    """The saved list; with `key`, only if it was made for the same cutoff."""
    try:
        data = json.loads(cache_file().read_text(encoding="utf-8"))
        if key is not None and data["key"] != key:
            return []
        return [sources.Session(**row) for row in data["sessions"]]
    except (OSError, ValueError, TypeError, KeyError):
        return []


def show(sessions, open_ids=()):
    for number, s in enumerate(sessions, 1):
        when = time.strftime("%b %d %H:%M", time.localtime(s.last))
        folder = sources.clean(s.cwd.replace(str(Path.home()), "~", 1), 200)
        mark = "  [skips permissions]" if s.skip else ""
        mark += "  [already open]" if s.id in open_ids else ""
        print(f"{number:>3}  {s.tool:<7}  {when}  {s.title}\n{'':>14}{folder}{mark}")


def pick(text, total):
    """'1 3 5-7' or 'all' -> numbers. None if anything is off."""
    if text.strip().lower() == "all":
        return list(range(1, total + 1))
    numbers = []
    for part in text.replace(",", " ").split():
        first, dash, last = part.partition("-")
        try:
            low, high = int(first), int(last if dash else first)
        except ValueError:
            return None
        if not 1 <= low <= high <= total:
            return None
        numbers.extend(range(low, high + 1))
    return list(dict.fromkeys(numbers))


def parse(argv):
    parser = argparse.ArgumentParser(
        prog="python3 -m relight", description=__doc__,
        epilog="Run it with no numbers: it lists your sessions and asks which to open.")
    parser.add_argument("numbers", nargs="*",
                        help="sessions to reopen, e.g. 1 3 5-7, or all")
    parser.add_argument("--hours", type=float, default=12,
                        help="how far back to look (default: 12)")
    parser.add_argument("--now", action="store_true",
                        help="count back from now (only your terminal crashed)")
    parser.add_argument("--print", action="store_true", dest="dry",
                        help="print the commands instead of opening them")
    parser.add_argument("--ask-permissions", action="store_true",
                        help="never add a skip-permissions flag")
    parser.add_argument("--refresh", action="store_true",
                        help="build the list again instead of reusing the saved one")
    parser.add_argument("--terminal", choices=["iterm", "terminal", "tmux"])
    parser.add_argument("--version", action="version", version=__version__)
    return parser.parse_args(argv)


def scan(args):
    """The list for this restart. Built once, then reused, so numbers never shift:
    resuming a session rewrites its file, which would otherwise change the list."""
    restart = None if args.now else boot.boot_time()
    key = [round(restart) if restart else "now", args.hours]
    if restart and not args.refresh:
        saved = load(key)
        if saved:
            return saved
    sessions = sources.find(restart or time.time(), args.hours)
    save(key, sessions)
    return sessions


def ask(total):
    """Prompt for a selection. Empty list means quit."""
    while True:
        try:
            text = input("\nWhich ones? (e.g. 1 3 5-7, all, or Enter to quit): ")
        except (EOFError, KeyboardInterrupt):
            print()
            return []
        numbers = pick(text, total)
        if numbers is not None:
            return numbers
        print(f"Use numbers from 1 to {total}.")


def reopen(chosen, args):
    open_ids = running.running_ids(chosen)
    for number, session in chosen:
        if session.id in open_ids:
            print(f"Skipping {number}: it is already open.")
    chosen = [s for _, s in chosen if s.id not in open_ids]
    if not chosen:
        return 0
    if args.ask_permissions:
        for session in chosen:
            session.skip = False
    terminal = args.terminal or terminals.detect()
    if args.dry or not terminal:
        print("\n".join(terminals.command_line(s) for s in chosen))
        return 0
    try:
        terminals.open_all(chosen, terminal)
    except (OSError, RuntimeError, subprocess.CalledProcessError) as error:
        print(f"Could not open a new window: {error}\nAdd --print to get the commands.")
        return 1
    print(f"Reopened {len(chosen)}.")
    return 0


def main(argv=None):
    args = parse(argv)
    # With numbers, reuse the list the user just saw so they can't shift.
    sessions = (load() if args.numbers else []) or scan(args)
    if not sessions:
        print("No sessions found. Try --hours 72, or --now.")
        return 1
    if args.numbers:
        numbers = pick(" ".join(args.numbers), len(sessions))
        if not numbers:
            print(f"Use numbers from 1 to {len(sessions)}, or all.")
            return 2
    else:
        show(sessions, running.running_ids(sessions))
        if not sys.stdin.isatty():
            return 0
        numbers = ask(len(sessions))
    return reopen([(n, sessions[n - 1]) for n in numbers], args) if numbers else 0
