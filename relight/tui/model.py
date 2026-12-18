"""Pure-Python state, grouping, filtering, and key handling for the TUI."""
from dataclasses import dataclass
from pathlib import Path
import time

from .. import cli, sources

GROUP_MODES = ("time", "folder", "agent")
GROUP_LABELS = {"time": "Time", "folder": "Folder", "agent": "Agent"}


@dataclass(frozen=True)
class SessionItem:
    """One saved session with its immutable 1-based number and display folder."""
    number: int
    session: sources.Session
    is_open: bool
    folder: str
    was_opened: bool = False


@dataclass(frozen=True)
class ListRow:
    """A row in the rendered list: either a group header or a session item."""
    kind: str            # "header" or "session"
    label: str = ""
    count: int = 0
    item: SessionItem = None


def display_folder(cwd):
    """Shorten home directory to ~ and strip any non-printable escapes."""
    home = str(Path.home())
    short = cwd.replace(home, "~", 1) if cwd.startswith(home) else cwd
    return sources.clean(short, 200)


def time_bucket(session, cutoff):
    """Bucket a session relative to the restart/cutoff timestamp."""
    if session.was_open:
        return (0, "Open at crash")
    if cutoff - session.last <= 1800 or (
        session.touched and cutoff - 1800 <= session.touched <= cutoff + 60
    ):
        return (1, "Just before restart")
    cut_day = time.localtime(cutoff)[:3]
    ses_day = time.localtime(session.last)[:3]
    if ses_day == cut_day or cutoff - session.last <= 43200:
        return (2, "Earlier that day")
    return (3, "Earlier days")


def build_rows(items, group_mode, query, cutoff):
    """Filter and group items while preserving saved numbers and newest-first order."""
    needle = query.strip().lower()
    if needle:
        filtered = [it for it in items if _matches(it, needle)]
    else:
        filtered = list(items)

    if not filtered:
        return []

    buckets = {}
    order_keys = {}
    for it in filtered:
        if group_mode == "time":
            rank, label = time_bucket(it.session, cutoff)
            key = label
            order_keys[key] = (rank, label)
        elif group_mode == "folder":
            key = it.folder
            prev = order_keys.get(key)
            newest = -it.session.last
            order_keys[key] = min(prev, (newest, key)) if prev else (newest, key)
        else:
            key = it.session.tool
            prev = order_keys.get(key)
            newest = -it.session.last
            order_keys[key] = min(prev, (newest, key)) if prev else (newest, key)
        buckets.setdefault(key, []).append(it)

    rows = []
    for label in sorted(buckets, key=lambda k: order_keys[k]):
        group_items = sorted(buckets[label],
                             key=lambda it: (it.session.was_open, it.session.last),
                             reverse=True)
        rows.append(ListRow(kind="header", label=label, count=len(group_items)))
        for it in group_items:
            rows.append(ListRow(kind="session", item=it))
    return rows


def _matches(item, needle):
    extra = " open at crash" if item.session.was_open else ""
    hay = f"#{item.number} {item.session.tool} {item.session.title} {item.folder}{extra}".lower()
    return needle in hay


class PickerState:
    """Interactive picker state machine. Independent of curses for clean testing."""

    def __init__(self, sessions, open_ids=(), cutoff=None, ask_permissions=False,
                 group_mode="time"):
        open_set = set(open_ids)
        self.cutoff = cutoff if cutoff is not None else time.time()
        self.items = [
            SessionItem(
                number=idx,
                session=s,
                is_open=s.id in open_set,
                folder=display_folder(s.cwd),
            )
            for idx, s in enumerate(sessions, 1)
        ]
        self.by_number = {it.number: it for it in self.items}
        self.group_mode = group_mode if group_mode in GROUP_MODES else "time"
        self.ask_permissions = ask_permissions
        self.selected = set()
        self.query = ""
        self.mode = "normal"          # "normal", "filter", or "number"
        self.number_buf = ""
        self.status = ""
        self.rows = []
        self.cursor = 0
        self.scroll = 0
        self._rebuild()

    def _rebuild(self, keep_number=None):
        self.rows = build_rows(self.items, self.group_mode, self.query, self.cutoff)
        if not self.rows:
            self.cursor = 0
            self.scroll = 0
            return
        if keep_number is not None:
            for idx, row in enumerate(self.rows):
                if row.kind == "session" and row.item.number == keep_number:
                    self.cursor = idx
                    return
        self.cursor = self._first_session_index()

    def _first_session_index(self):
        for idx, row in enumerate(self.rows):
            if row.kind == "session":
                return idx
        return 0

    @property
    def current(self):
        if 0 <= self.cursor < len(self.rows) and self.rows[self.cursor].kind == "session":
            return self.rows[self.cursor].item
        return None

    def open_count(self):
        return sum(1 for it in self.items if it.is_open)

    def move(self, delta):
        if not self.rows:
            return
        step = 1 if delta > 0 else -1
        remaining = abs(delta)
        pos = self.cursor
        while remaining > 0:
            nxt = pos + step
            while 0 <= nxt < len(self.rows) and self.rows[nxt].kind != "session":
                nxt += step
            if not (0 <= nxt < len(self.rows)):
                break
            pos = nxt
            remaining -= 1
        self.cursor = pos

    def jump_edge(self, to_end):
        indices = [i for i, r in enumerate(self.rows) if r.kind == "session"]
        if indices:
            self.cursor = indices[-1] if to_end else indices[0]

    def toggle_current(self):
        cur = self.current
        if not cur:
            return
        if cur.is_open:
            self.status = f"#{cur.number} is already open — press f to force-open in a new window."
            return
        if cur.number in self.selected:
            self.selected.remove(cur.number)
        else:
            self.selected.add(cur.number)

    def select_all(self):
        visible = [r.item.number for r in self.rows
                   if r.kind == "session" and not r.item.is_open]
        if not visible:
            self.status = "No openable sessions in view."
            return
        if all(n in self.selected for n in visible):
            self.selected.difference_update(visible)
        else:
            self.selected.update(visible)

    def clear_selection(self):
        self.selected.clear()

    def mark_opened(self, numbers):
        """Mark reopened sessions as opened/running and clear them from selection."""
        opened = set(numbers)
        keep = self.current.number if self.current else None
        self.items = [
            SessionItem(it.number, it.session, it.is_open or it.number in opened,
                        it.folder, it.was_opened or it.number in opened)
            for it in self.items
        ]
        self.by_number = {it.number: it for it in self.items}
        self.selected.difference_update(opened)
        self.number_buf = ""
        if self.mode == "number":
            self.mode = "normal"
        self._rebuild(keep_number=keep)

    def sync_open_ids(self, open_ids):
        """Refresh live running status from ps while preserving `was_opened`."""
        open_set = set(open_ids)
        keep = self.current.number if self.current else None
        self.items = [
            SessionItem(it.number, it.session, it.session.id in open_set,
                        it.folder, it.was_opened)
            for it in self.items
        ]
        self.by_number = {it.number: it for it in self.items}
        for n in list(self.selected):
            if self.by_number[n].is_open:
                self.selected.remove(n)
        self._rebuild(keep_number=keep)

    def cycle_group(self):
        keep = self.current.number if self.current else None
        idx = (GROUP_MODES.index(self.group_mode) + 1) % len(GROUP_MODES)
        self.group_mode = GROUP_MODES[idx]
        self._rebuild(keep_number=keep)

    def handle_key(self, key):
        """Process a normalized key name/char.

        Returns ("continue", None), ("quit", None), or ("confirm", [numbers]).
        """
        self.status = ""
        if self.mode == "filter":
            return self._handle_filter_key(key)
        if self.mode == "number":
            return self._handle_number_key(key)
        return self._handle_normal_key(key)

    def _handle_filter_key(self, key):
        if key == "ESC":
            self.query = ""
            self.mode = "normal"
            self._rebuild()
        elif key == "ENTER":
            self.mode = "normal"
        elif key == "BACKSPACE":
            self.query = self.query[:-1]
            self._rebuild()
        elif len(key) == 1 and key.isprintable():
            self.query += key
            self._rebuild()
        return ("continue", None)

    def _handle_number_key(self, key):
        if key == "ESC":
            self.number_buf = ""
            self.mode = "normal"
        elif key == "BACKSPACE":
            self.number_buf = self.number_buf[:-1]
            if not self.number_buf:
                self.mode = "normal"
        elif key == "ENTER":
            return self._confirm_number_buffer()
        elif key in "0123456789-, ":
            self.number_buf += key
        return ("continue", None)

    def _confirm_number_buffer(self):
        parsed = cli.pick(self.number_buf, len(self.items))
        if not parsed:
            self.status = f"Use numbers from 1 to {len(self.items)} (e.g. 1 3 5-7)."
            return ("continue", None)
        pickable = [n for n in parsed if not self.by_number[n].is_open]
        if not pickable:
            self.status = "All typed sessions are already open."
            self.number_buf = ""
            self.mode = "normal"
            return ("continue", None)
        return ("confirm", pickable)

    def _handle_normal_key(self, key):
        if key in ("q", "ESC"):
            if self.query:
                self.query = ""
                self._rebuild()
                return ("continue", None)
            return ("quit", None)
        if key in ("DOWN", "j"):
            self.move(1)
        elif key in ("UP", "k"):
            self.move(-1)
        elif key == "PGDN":
            self.move(8)
        elif key == "PGUP":
            self.move(-8)
        elif key in ("HOME", "G_TOP"):
            self.jump_edge(False)
        elif key in ("END", "G"):
            self.jump_edge(True)
        elif key == " ":
            self.toggle_current()
        elif key == "a":
            self.select_all()
        elif key == "n":
            self.clear_selection()
        elif key == "g":
            self.cycle_group()
        elif key == "p":
            self.ask_permissions = not self.ask_permissions
        elif key == "f":
            cur = self.current
            if cur:
                return ("force", [cur.number])
        elif key == "r":
            return ("refresh", None)
        elif key == "/":
            self.mode = "filter"
        elif key in "0123456789":
            self.mode = "number"
            self.number_buf = key
        elif key == "ENTER":
            return self._confirm_selection()
        return ("continue", None)

    def _confirm_selection(self):
        if self.selected:
            return ("confirm", sorted(self.selected))
        cur = self.current
        if not cur:
            return ("continue", None)
        if cur.is_open:
            return ("confirm_open", [cur.number])
        return ("confirm", [cur.number])
