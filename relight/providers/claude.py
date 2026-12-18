"""Claude Code: one JSONL transcript per session."""
import json
import os
from pathlib import Path

from .base import SAFE_ID, Session, clean, epoch, json_lines


def default_root():
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")


def _epoch_value(value):
    """Normalize epoch seconds or milliseconds to seconds (0.0 if invalid)."""
    if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0:
        return value / 1000.0 if value > 1e11 else float(value)
    return 0.0


def _crashed_pid_times(root, before):
    """session_id -> latest pre-cutoff timestamp from leftover sessions/*.json files.

    Claude Code creates ~/.claude/sessions/<pid>.json while running and deletes it
    on clean exit. Files started before `before` that are still on disk are strong
    read-only evidence that the session was open when the machine went down.
    """
    seen = {}
    for path in Path(root).glob("sessions/*.json"):
        try:
            mtime = path.stat().st_mtime
            data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
        except (OSError, ValueError):
            continue
        if not isinstance(data, dict):
            continue
        ident = data.get("sessionId")
        if not isinstance(ident, str) or not SAFE_ID.match(ident):
            continue
        started = _epoch_value(data.get("startedAt"))
        updated = _epoch_value(data.get("updatedAt"))
        origin = started or mtime
        if origin >= before:
            continue
        latest = max(origin,
                     updated if updated < before + 60 else 0.0,
                     mtime if mtime < before + 60 else 0.0)
        seen[ident] = max(seen.get(ident, 0.0), latest)
    return seen


def sessions(root, before, since=0.0):
    crashed = _crashed_pid_times(root, before)
    for path in Path(root).glob("projects/*/*.jsonl"):
        cwd, title, last, spoke, mode = None, None, 0.0, False, None
        try:
            touched = path.stat().st_mtime
            if touched < since:
                continue
            for record in json_lines(path):
                cwd = cwd or record.get("cwd")
                title = record.get("customTitle") or record.get("aiTitle") or title
                spoke = spoke or record.get("type") == "user"
                stamp = epoch(record.get("timestamp"))
                if stamp < before:
                    last = max(last, stamp)
                    mode = record.get("permissionMode") or mode
        except OSError:
            continue
        if cwd and last and spoke and SAFE_ID.match(path.stem):
            pid_time = crashed.get(path.stem, 0.0)
            was_open = bool(pid_time and pid_time >= last - 3600)
            yield Session("claude", path.stem, cwd, clean(title or ""), last, touched,
                          skip=mode == "bypassPermissions", was_open=was_open)
