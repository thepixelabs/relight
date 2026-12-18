"""What every provider shares. Nothing here writes to agent data."""
import json
import re
from dataclasses import dataclass
from datetime import datetime

SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{7,}\Z")
RESUME = {"claude": ["claude", "--resume", "{}"],
          "gemini": ["agy", "--conversation", "{}"],   # Gemini via Antigravity CLI
          "codex": ["codex", "resume", "{}"],
          "copilot": ["copilot", "--resume={}"]}
SKIP = {"claude": "--dangerously-skip-permissions",
        "gemini": "--dangerously-skip-permissions",
        "codex": "--dangerously-bypass-approvals-and-sandbox",
        "copilot": "--allow-all"}


@dataclass
class Session:
    tool: str
    id: str
    cwd: str
    title: str
    last: float            # last activity before the cutoff
    touched: float = 0.0   # file modification time, when known
    skip: bool = False     # was skipping permission prompts
    was_open: bool = False # evidence the session was still running at cutoff

    def argv(self):
        command = [part.format(self.id) for part in RESUME[self.tool]]
        return command + ([SKIP[self.tool]] if self.skip else [])


def clean(text, limit=70):
    """One printable line: titles must not be able to send terminal escapes."""
    text = " ".join(str(text).split())
    return "".join(c for c in text if c.isprintable())[:limit] or "(untitled)"


def json_lines(path):
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            try:
                record = json.loads(line)
            except ValueError:
                continue
            if isinstance(record, dict):
                yield record


def epoch(stamp):
    try:
        return datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp()
    except (AttributeError, ValueError):
        return 0.0
