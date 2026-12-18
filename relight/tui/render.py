"""Curses rendering for the relight interactive session picker."""
import curses
from dataclasses import replace
import os
import time

from .. import sources, terminals
from .art import DEFAULT_MASCOT, SpritePalette, _safe_addstr
from .model import GROUP_LABELS, GROUP_MODES

# UI color pair IDs (kept below 30 so sprite pairs start cleanly at 30).
P_ACCENT = 1    # sky blue / restored
P_EMBER = 2     # orange / amber
P_CLAUDE = 3
P_GEMINI = 4
P_CODEX = 5
P_COPILOT = 6
P_DIM = 7
P_WARN = 8
P_SELECTED = 9
P_OPEN = 10

TOOL_PAIRS = {
    "claude": P_CLAUDE,
    "gemini": P_GEMINI,
    "codex": P_CODEX,
    "copilot": P_COPILOT,
}


def colors_enabled():
    """Respect NO_COLOR and terminal color capability."""
    if os.environ.get("NO_COLOR"):
        return False
    return bool(curses.has_colors())


def init_theme():
    """Initialize theme-safe color pairs using default terminal background (-1)."""
    use_color = colors_enabled()
    if not use_color:
        return False
    try:
        curses.start_color()
        curses.use_default_colors()
    except curses.error:
        return False

    high = getattr(curses, "COLORS", 0) >= 256
    specs = (
        (P_ACCENT, 75 if high else curses.COLOR_CYAN, -1),
        (P_EMBER, 208 if high else curses.COLOR_YELLOW, -1),
        (P_CLAUDE, 208 if high else curses.COLOR_YELLOW, -1),
        (P_GEMINI, 75 if high else curses.COLOR_CYAN, -1),
        (P_CODEX, 78 if high else curses.COLOR_GREEN, -1),
        (P_COPILOT, 177 if high else curses.COLOR_MAGENTA, -1),
        (P_DIM, 250 if high else curses.COLOR_WHITE, -1),
        (P_WARN, 214 if high else curses.COLOR_YELLOW, -1),
        (P_SELECTED, 78 if high else curses.COLOR_GREEN, -1),
        (P_OPEN, 242 if high else curses.COLOR_WHITE, -1),
    )
    for pid, fg, bg in specs:
        try:
            curses.init_pair(pid, fg, bg)
        except curses.error:
            pass
    return True


def clip(text, width):
    """Truncate text to at most `width` chars with an ellipsis."""
    if width <= 0:
        return ""
    if len(text) <= width:
        return text
    if width == 1:
        return text[:1]
    return text[: width - 1] + "…"


def short_folder(folder, width):
    """Keep the tail of a folder path when space is tight."""
    if width <= 0:
        return ""
    if len(folder) <= width:
        return folder
    if width <= 3:
        return folder[:width]
    return "…" + folder[-(width - 1):]


def row_badge(item, ask_permissions=False):
    """Short status tag at the right edge of a session row."""
    if item.is_open:
        return " [opened]" if item.was_opened else " [open]"
    badge = ""
    if item.session.was_open:
        badge += " [was open]"
    if item.session.skip and not ask_permissions:
        badge += " !skip"
    return badge


def format_when(ts, cutoff):
    """Compact timestamp: HH:MM if same day as cutoff, else Mon DD."""
    t_loc = time.localtime(ts)
    c_loc = time.localtime(cutoff)
    if t_loc[:3] == c_loc[:3]:
        return time.strftime("%H:%M", t_loc)
    return time.strftime("%b %d", t_loc)


class Renderer:
    """Draws the relight TUI frame cleanly across 80+ col dark/light terminals."""

    def __init__(self, use_color, mascot=DEFAULT_MASCOT):
        self.use_color = use_color
        self.mascot = mascot
        self.sprites = SpritePalette(use_color, start_pair=30)

    def attr(self, pair_id, extra=0):
        if not self.use_color:
            return extra
        return curses.color_pair(pair_id) | extra

    def muted(self):
        """Readable secondary text without double-dimming in color terminals."""
        return curses.color_pair(P_DIM) if self.use_color else curses.A_DIM

    def open_row_attr(self):
        """Visibly dimmer grey for already-open rows so active rows stand out."""
        if not self.use_color:
            return curses.A_DIM
        if getattr(curses, "COLORS", 0) >= 256:
            return curses.color_pair(P_OPEN)
        return curses.color_pair(P_OPEN) | curses.A_DIM

    def draw(self, win, state):
        win.erase()
        height, width = win.getmaxyx()
        if height < 6 or width < 30:
            _safe_addstr(win, 0, 0, "Terminal too small (need >=30x6).", curses.A_BOLD)
            win.refresh()
            return

        header_h = self._draw_header(win, state, height, width)
        show_inspector = height >= 14
        footer_y = height - 1
        inspector_y = footer_y - 3 if show_inspector else footer_y
        list_top = header_h
        list_h = max(1, inspector_y - list_top)

        self._draw_list(win, state, list_top, list_h, width)
        if show_inspector:
            self._draw_inspector(win, state, inspector_y, width)
        self._draw_footer(win, state, footer_y, width)
        win.refresh()

    def _draw_header(self, win, state, height, width):
        boot_str = time.strftime("%b %d %H:%M", time.localtime(state.cutoff))
        total = len(state.items)
        n_open = state.open_count()
        n_sel = len(state.selected)
        summary = f"{total} sessions"
        if n_open:
            summary += f" · {n_open} open"
        if n_sel:
            summary += f" · {n_sel} picked"

        if height < 18:
            title = f" relight  ·  {summary}  ·  Group: {GROUP_LABELS[state.group_mode]}"
            _safe_addstr(win, 0, 0, clip(title, width - 1), self.attr(P_ACCENT, curses.A_BOLD))
            _safe_addstr(win, 1, 0, "─" * max(0, width - 1), self.muted())
            return 2

        sprite_state = "relit" if n_sel > 0 else "idle"
        w_sprite = self.sprites.draw(win, 0, 1, self.mascot, sprite_state)
        tx = w_sprite + 3

        _safe_addstr(win, 1, tx, "relight", self.attr(P_ACCENT if n_sel else P_EMBER, curses.A_BOLD))
        meta = f"  ·  before {boot_str}  ·  {summary}"
        _safe_addstr(win, 1, tx + 7, clip(meta, width - tx - 8), self.muted())

        self._draw_group_bar(win, 2, tx, state, width)
        perms = "perms: ask" if state.ask_permissions else "perms: keep"
        p_attr = self.attr(P_ACCENT) if state.ask_permissions else self.muted()
        _safe_addstr(win, 3, tx, clip(f"[p] {perms}   [/] filter   [f] force-open   [r] refresh", width - tx - 1), p_attr)
        _safe_addstr(win, 4, 0, "─" * max(0, width - 1), self.muted())
        return 5

    def _draw_group_bar(self, win, y, x, state, width):
        _safe_addstr(win, y, x, "Group [g]: ", self.muted())
        cx = x + 11
        for mode in GROUP_MODES:
            label = GROUP_LABELS[mode]
            if mode == state.group_mode:
                pill = f"[{label}]"
                _safe_addstr(win, y, cx, clip(pill, width - cx - 1),
                             self.attr(P_ACCENT, curses.A_BOLD))
                cx += len(pill) + 1
            else:
                _safe_addstr(win, y, cx, clip(label, width - cx - 1),
                             self.muted())
                cx += len(label) + 2

    def _draw_list(self, win, state, top, height, width):
        if not state.rows:
            msg = "  No sessions match your filter. Press Esc to clear."
            _safe_addstr(win, top + 1, 0, clip(msg, width - 1), self.muted())
            return

        if state.cursor < state.scroll:
            state.scroll = state.cursor
        elif state.cursor >= state.scroll + height:
            state.scroll = state.cursor - height + 1
        if state.scroll > 0 and state.cursor == state.scroll and state.rows[state.scroll - 1].kind == "header":
            state.scroll -= 1

        visible = state.rows[state.scroll : state.scroll + height]
        for offset, row in enumerate(visible):
            y = top + offset
            if row.kind == "header":
                hdr = f" ▾ {row.label.upper()} ({row.count})"
                _safe_addstr(win, y, 0, clip(hdr, width - 1), self.attr(P_ACCENT, curses.A_BOLD))
            else:
                is_cur = (state.scroll + offset) == state.cursor
                self._draw_session_row(win, y, width, row.item, state, is_cur)

    def _draw_session_row(self, win, y, width, item, state, is_cur):
        s = item.session
        picked = item.number in state.selected
        cursor_ch = "▸" if is_cur else " "
        box = "[—]" if item.is_open else ("[✓]" if picked else "[ ]")
        num = f"#{item.number:<2}"
        tool = f"{s.tool:<7}"
        when = format_when(s.last, state.cutoff)

        badge = row_badge(item, state.ask_permissions)

        # Responsive column budget (works cleanly at 80 columns and wider).
        fixed = 1 + 1 + 3 + 1 + len(num) + 1 + 7 + 2 + 2 + len(when) + len(badge) + 2
        avail = max(12, width - fixed)
        folder_w = min(24, max(10, avail // 3)) if avail >= 28 else 0
        title_w = max(8, avail - (folder_w + 2 if folder_w else 0))

        title = clip(s.title, title_w).ljust(title_w)
        folder = short_folder(item.folder, folder_w).ljust(folder_w) if folder_w else ""

        if is_cur:
            row_line = f"{cursor_ch} {box} {num} {tool}  {title}"
            if folder:
                row_line += f"  {folder}"
            row_line += f"  {when}{badge}"
            base_attr = curses.A_REVERSE | (curses.A_DIM if item.is_open else curses.A_BOLD)
            _safe_addstr(win, y, 0, clip(row_line, width - 1).ljust(width - 1), base_attr)
            return

        if item.is_open:
            line = f"{cursor_ch} {box} {num} {tool}  {title}"
            if folder:
                line += f"  {folder}"
            line += f"  {when}{badge}"
            _safe_addstr(win, y, 0, clip(line, width - 1), self.open_row_attr())
            return

        x = 0
        _safe_addstr(win, y, x, f"{cursor_ch} ", 0)
        x += 2
        box_attr = self.attr(P_SELECTED, curses.A_BOLD) if picked else self.muted()
        _safe_addstr(win, y, x, box, box_attr)
        x += 4
        _safe_addstr(win, y, x, num, self.attr(P_EMBER, curses.A_BOLD))
        x += len(num) + 1
        _safe_addstr(win, y, x, tool, self.attr(TOOL_PAIRS.get(s.tool, P_ACCENT), curses.A_BOLD))
        x += 9
        _safe_addstr(win, y, x, title, curses.A_BOLD if picked else 0)
        x += title_w
        if folder:
            _safe_addstr(win, y, x + 2, folder, self.muted())
            x += folder_w + 2
        _safe_addstr(win, y, x + 2, when, self.muted())
        x += len(when) + 2
        if badge:
            _safe_addstr(win, y, x, badge, self.attr(P_WARN, curses.A_BOLD))

    def _draw_inspector(self, win, state, y, width):
        _safe_addstr(win, y, 0, "─" * max(0, width - 1), self.muted())
        cur = state.current
        if not cur:
            return
        s = cur.session
        flags = []
        if s.was_open:
            flags.append("open at crash")
        if s.skip:
            flags.append("skips permissions (suppressed)" if state.ask_permissions
                         else "skips permissions")
        if cur.is_open:
            flags.append("opened (running)" if cur.was_opened else "running")
        elif cur.was_opened:
            flags.append("opened earlier")
        stamp = time.strftime("%b %d %H:%M", time.localtime(s.last))
        info = f" #{cur.number} · {s.tool} · {stamp} · {cur.folder}"
        if flags:
            info += " · [" + ", ".join(flags) + "]"
        _safe_addstr(win, y + 1, 0, clip(info, width - 1), self.attr(P_ACCENT))

        preview_session = s if not state.ask_permissions else replace(s, skip=False)
        cmd = sources.clean(f"$ {terminals.command_line(preview_session)}", max(1, width - 2))
        _safe_addstr(win, y + 2, 1, clip(cmd, width - 2), self.muted())

    def _draw_footer(self, win, state, y, width):
        if state.mode == "filter":
            text = f" Filter: /{state.query}_   (Enter: keep · Esc: clear)"
            _safe_addstr(win, y, 0, clip(text, width - 1).ljust(width - 1),
                         self.attr(P_ACCENT, curses.A_REVERSE))
            return
        if state.mode == "number":
            text = f" Pick numbers: {state.number_buf}_   (Enter: reopen · Esc: cancel)"
            _safe_addstr(win, y, 0, clip(text, width - 1).ljust(width - 1),
                         self.attr(P_EMBER, curses.A_REVERSE))
            return
        if state.status:
            _safe_addstr(win, y, 0, clip(f" ! {state.status}", width - 1),
                         self.attr(P_WARN, curses.A_BOLD))
            return

        cur = state.current
        if cur and cur.is_open and not state.selected:
            hint = f" #{cur.number} is open — press f to force-open in new window · r refresh · q quit"
            _safe_addstr(win, y, 0, clip(hint, width - 1), self.attr(P_WARN, curses.A_BOLD))
            return

        count = len(state.selected)
        enter_hint = f"enter reopen ({count})" if count else "enter reopen"
        if width >= 96:
            keys = f" ↑↓/jk move · space pick · a all · g group · / filter · f force-open · r refresh · {enter_hint} · q"
        else:
            keys = f" jk move · spc pick · g grp · / find · f force-open · r · {enter_hint} · q"
        _safe_addstr(win, y, 0, clip(keys, width - 1), self.muted())


def read_key(win):
    """Translate curses key codes into normalized action strings."""
    try:
        ch = win.get_wch()
    except curses.error:
        return ""
    if ch == curses.KEY_RESIZE:
        return "RESIZE"
    if ch in (curses.KEY_UP,):
        return "UP"
    if ch in (curses.KEY_DOWN,):
        return "DOWN"
    if ch in (curses.KEY_NPAGE,):
        return "PGDN"
    if ch in (curses.KEY_PPAGE,):
        return "PGUP"
    if ch in (curses.KEY_HOME,):
        return "HOME"
    if ch in (curses.KEY_END,):
        return "END"
    if ch in (curses.KEY_BACKSPACE, "\b", "\x7f", 127, 8):
        return "BACKSPACE"
    if ch in (curses.KEY_ENTER, "\n", "\r", 10, 13):
        return "ENTER"
    if ch in ("\x1b", 27):
        return "ESC"
    if ch in ("\x03", 3):
        return "q"
    if isinstance(ch, str):
        return ch
    return ""
