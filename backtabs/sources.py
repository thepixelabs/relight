"""Read-only discovery of saved sessions. Nothing here writes to agent data."""
import json
import os
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{7,}\Z")
SKIP_FLAG = "--dangerously-skip-permissions"


@dataclass
class Session:
    tool: str
    id: str
    cwd: str
    title: str
    last: float            # last activity before the cutoff
    touched: float = 0.0   # file modification time, when known
    skip: bool = False     # was skipping permission prompts

    def argv(self):
        flag = "--resume" if self.tool == "claude" else "--conversation"
        return [self.tool, flag, self.id] + ([SKIP_FLAG] if self.skip else [])


def clean(text, limit=70):
    """One printable line: titles must not be able to send terminal escapes."""
    text = " ".join(str(text).split())
    return "".join(c for c in text if c.isprintable())[:limit] or "(untitled)"


def _json_lines(path):
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            try:
                record = json.loads(line)
            except ValueError:
                continue
            if isinstance(record, dict):
                yield record


def _epoch(stamp):
    try:
        return datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp()
    except (AttributeError, ValueError):
        return 0.0


def claude_sessions(root, before):
    for path in Path(root).glob("projects/*/*.jsonl"):
        cwd, title, last, spoke, mode = None, None, 0.0, False, None
        try:
            touched = path.stat().st_mtime
            for record in _json_lines(path):
                cwd = cwd or record.get("cwd")
                title = record.get("customTitle") or record.get("aiTitle") or title
                spoke = spoke or record.get("type") == "user"
                stamp = _epoch(record.get("timestamp"))
                if stamp < before:
                    last = max(last, stamp)
                    mode = record.get("permissionMode") or mode
        except OSError:
            continue
        if cwd and last and spoke and SAFE_ID.match(path.stem):
            yield Session("claude", path.stem, cwd, clean(title or ""), last, touched,
                          skip=mode == "bypassPermissions")


def _agy_meta(database):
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


def _agy_skipped(root, ident, before):
    """Did the last agy process before `before` that used it skip permissions?"""
    used = re.compile(r"(Created|Streaming|Sending user message to) conversation.*"
                      + re.escape(ident))
    for log in sorted(Path(root).glob("log/cli-*.log"), reverse=True):
        try:
            started = datetime.strptime(log.stem, "cli-%Y%m%d_%H%M%S").timestamp()
            if started >= before:
                continue
            text = log.read_text(encoding="utf-8", errors="replace")
        except (OSError, ValueError):
            continue
        if used.search(text):
            return f"{SKIP_FLAG}: auto-approving" in text
    return False


def agy_sessions(root, before):
    root, seen = Path(root), {}
    history = root / "history.jsonl"
    if not history.is_file():
        return
    for record in _json_lines(history):
        ident = record.get("conversationId")
        stamp = record.get("timestamp")
        if not isinstance(ident, str) or not isinstance(stamp, (int, float)):
            continue
        if stamp / 1000 < before:
            seen[ident] = (stamp / 1000, record.get("workspace"), record.get("display"))
    meta = _agy_meta(root / "conversation_summaries.db")
    for ident, (last, workspace, display) in seen.items():
        title, parent = meta.get(ident, ("", ""))
        if not parent and SAFE_ID.match(ident):
            yield Session("agy", ident, workspace or os.path.expanduser("~"),
                          clean(title or display or ""), last,
                          skip=_agy_skipped(root, ident, before))


def default_roots():
    home = Path.home()
    claude = os.environ.get("CLAUDE_CONFIG_DIR") or home / ".claude"
    return Path(claude), home / ".gemini" / "antigravity-cli"


def find(before, hours, claude_root=None, agy_root=None):
    """Sessions active within `hours` before `before`, newest first."""
    defaults = default_roots()
    found = list(claude_sessions(claude_root or defaults[0], before))
    found += agy_sessions(agy_root or defaults[1], before)
    since = before - hours * 3600
    keep = [s for s in found
            if s.last >= since or before - 7200 < s.touched < before + 60]
    return sorted(keep, key=lambda s: s.last, reverse=True)
