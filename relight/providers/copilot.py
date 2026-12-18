"""GitHub Copilot CLI: session-state/<id>/ with workspace.yaml and events.jsonl."""
import os
from pathlib import Path

from .base import SAFE_ID, Session, clean, epoch, json_lines


def default_root():
    return Path(os.environ.get("COPILOT_HOME") or Path.home() / ".copilot")


def _workspace(path):
    """The flat `key: value` lines of workspace.yaml. No YAML library needed."""
    values = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        key, colon, value = line.partition(":")
        value = value.strip().strip("\"'")
        if colon and value and not line[0].isspace() and value[0] not in "|>":
            values[key] = value
    return values


def _read(path, before):
    title, last, skip, cwd, closed = "", 0.0, False, "", False
    for record in json_lines(path):
        kind = record.get("type")
        stamp = epoch(record.get("timestamp"))
        data = record.get("data")
        if kind == "session.start" and isinstance(data, dict) and isinstance(data.get("context"), dict):
            cwd = cwd or str(data["context"].get("cwd") or "")
        if stamp >= before:
            continue
        last = max(last, stamp)
        if kind == "session.shutdown":
            closed = True
            continue
        if kind:
            closed = False
        if not isinstance(data, dict):
            continue
        if kind == "session.permissions_changed":
            skip = data.get("allowAllPermissions") is True
        if kind == "user.message":
            title = title or str(data.get("content", ""))
    return title, last, skip, cwd, not closed


def sessions(root, before, since=0.0):
    for folder in Path(root).glob("session-state/*"):
        events = folder / "events.jsonl"
        try:
            touched = events.stat().st_mtime
            if touched < since:
                continue
            title, last, skip, started_in, was_open = _read(events, before)
        except OSError:
            continue
        try:
            info = _workspace(folder / "workspace.yaml")
        except OSError:
            info = {}
        cwd = info.get("cwd") or started_in
        if title and cwd and last and SAFE_ID.match(folder.name):
            yield Session("copilot", folder.name, cwd,
                          clean(info.get("name") or title), last, touched,
                          skip, was_open=was_open)
