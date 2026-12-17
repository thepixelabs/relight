"""Claude Code: one JSONL transcript per session."""
import os
from pathlib import Path

from .base import SAFE_ID, Session, clean, epoch, json_lines


def default_root():
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")


def sessions(root, before, since=0.0):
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
            yield Session("claude", path.stem, cwd, clean(title or ""), last, touched,
                          skip=mode == "bypassPermissions")
