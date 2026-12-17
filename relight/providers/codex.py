"""OpenAI Codex CLI: sessions/YYYY/MM/DD/rollout-*.jsonl."""
import os
from pathlib import Path

from .base import SAFE_ID, Session, clean, epoch, json_lines


def default_root():
    return Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")


def _unrestricted(context):
    """No approvals and no sandbox: what --dangerously-bypass-approvals-and-sandbox sets.

    Newer Codex records `permission_profile: {"type": "disabled"}`; older
    versions recorded `sandbox_policy: {"type": "danger-full-access"}`.
    """
    if context.get("approval_policy") != "never":
        return False
    profile = context.get("permission_profile")
    if isinstance(profile, dict) and profile.get("type") == "disabled":
        return True
    sandbox = context.get("sandbox_policy")
    kind = sandbox.get("type") if isinstance(sandbox, dict) else sandbox
    return kind == "danger-full-access"


def _read(path, before):
    meta, title, last, skip = {}, "", 0.0, False
    for record in json_lines(path):
        kind, data = record.get("type"), record.get("payload")
        stamp = epoch(record.get("timestamp"))
        if not isinstance(data, dict):
            continue
        if kind == "session_meta" and not meta:
            meta = data
        if stamp >= before:
            continue
        last = max(last, stamp)
        if kind == "turn_context":
            skip = _unrestricted(data)
        if kind == "event_msg" and data.get("type") == "user_message":
            title = title or str(data.get("message", ""))
    return meta, title, last, skip


def sessions(root, before, since=0.0):
    for path in Path(root).glob("sessions/**/rollout-*.jsonl"):
        try:
            touched = path.stat().st_mtime
            if touched < since:
                continue
            meta, title, last, skip = _read(path, before)
        except OSError:
            continue
        ident, cwd = meta.get("id"), meta.get("cwd")
        source = meta.get("source")
        subagent = isinstance(source, dict) and "subagent" in source
        # No user message means nothing to come back to.
        if (title and cwd and last and not subagent
                and isinstance(ident, str) and SAFE_ID.match(ident)):
            yield Session("codex", ident, cwd, clean(title), last, touched, skip)
