"""Gemini, through Google's Antigravity CLI (`agy`)."""
import os
import re
import sqlite3
from datetime import datetime
from pathlib import Path

from .base import SAFE_ID, SKIP, Session, clean, json_lines


def default_root():
    return Path.home() / ".gemini" / "antigravity-cli"


def _meta(database):
    """conversation_id -> (title, parent_id). Empty if the schema differs."""
    if not database.is_file():
        return {}
    try:
        db = sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)
        try:
            rows = db.execute(
                "select conversation_id, title, parent_conversation_id "
                "from conversation_summaries").fetchall()
        finally:
            db.close()
    except sqlite3.Error:
        return {}
    return {row[0]: (row[1], row[2]) for row in rows}


def _logs(root, before):
    """Text of each CLI log started before `before`, newest first. Read once."""
    texts = []
    for log in sorted(Path(root).glob("log/cli-*.log"), reverse=True):
        try:
            started = datetime.strptime(log.stem, "cli-%Y%m%d_%H%M%S").timestamp()
            if started < before:
                texts.append(log.read_text(encoding="utf-8", errors="replace"))
        except (OSError, ValueError):
            continue
    return texts


CLEAN_EXIT = "CLI program exited, shutting down"


def _log_state(logs, ident):
    """From the last pre-cutoff agy log that used `ident`: (skip, was_open)."""
    used = re.compile(r"(Created|Streaming|Sending user message to) conversation.*"
                      + re.escape(ident))
    marker = SKIP["gemini"] + ": auto-approving"
    for text in logs:
        if used.search(text):
            return marker in text, CLEAN_EXIT not in text
    return False, False


def sessions(root, before, since=0.0):
    root, seen = Path(root), {}
    history = root / "history.jsonl"
    if not history.is_file():
        return
    for record in json_lines(history):
        ident = record.get("conversationId")
        stamp = record.get("timestamp")
        if not isinstance(ident, str) or not isinstance(stamp, (int, float)):
            continue
        if since <= stamp / 1000 < before:
            seen[ident] = (stamp / 1000, record.get("workspace"), record.get("display"))
    meta = _meta(root / "conversation_summaries.db")
    logs = _logs(root, before)
    for ident, (last, workspace, display) in seen.items():
        title, parent = meta.get(ident, ("", ""))
        if not parent and SAFE_ID.match(ident):
            skip, was_open = _log_state(logs, ident)
            yield Session("gemini", ident, workspace or os.path.expanduser("~"),
                          clean(title or display or ""), last,
                          skip=skip, was_open=was_open)
