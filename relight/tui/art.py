"""Half-block pixel mascot sprites for the relight TUI (curses-native)."""
import curses

# 10x8 / 10x6 pixel grids -> rendered as 4 or 3 terminal rows via Unicode half-blocks.
SPRITES = {
    "ember": (
        "....O.....",
        "...OO.....",
        "...OAAO...",
        "..OAYYAO..",
        ".OAEYYEAO.",
        ".OAYYYYAO.",
        "..OAAAAO..",
        "..OO..OO..",
    ),
    "fuse": (
        "..MMMMMM..",
        ".MGGGGGGM.",
        ".MGFFEFGM.",
        ".MGFEEFGM.",
        ".MGGGGGGM.",
        "..MM..MM..",
    ),
    "moth": (
        ".W..AA..W.",
        "WWWAEEAWWW",
        "WWAAYYAAWW",
        ".WWAYYAWW.",
        "..W.YY.W..",
        "....AA....",
    ),
}

# xterm-256 color palettes for each mascot (idle/crashed vs relit).
PALETTES_256 = {
    "ember": {
        "idle": {"O": 202, "A": 208, "Y": 221, "E": 234},
        "relit": {"O": 33, "A": 75, "Y": 159, "E": 234},
    },
    "fuse": {
        "idle": {"M": 103, "G": 237, "F": 208, "E": 222},
        "relit": {"M": 146, "G": 24, "F": 75, "E": 195},
    },
    "moth": {
        "idle": {"W": 202, "A": 214, "Y": 222, "E": 234},
        "relit": {"W": 33, "A": 75, "Y": 159, "E": 234},
    },
}

# Fallback 8-color palettes when terminal reports < 256 colors.
PALETTES_8 = {
    "ember": {
        "idle": {"O": curses.COLOR_RED, "A": curses.COLOR_YELLOW,
                 "Y": curses.COLOR_YELLOW, "E": curses.COLOR_BLACK},
        "relit": {"O": curses.COLOR_BLUE, "A": curses.COLOR_CYAN,
                  "Y": curses.COLOR_WHITE, "E": curses.COLOR_BLACK},
    },
    "fuse": {
        "idle": {"M": curses.COLOR_WHITE, "G": curses.COLOR_BLACK,
                 "F": curses.COLOR_YELLOW, "E": curses.COLOR_WHITE},
        "relit": {"M": curses.COLOR_WHITE, "G": curses.COLOR_BLUE,
                  "F": curses.COLOR_CYAN, "E": curses.COLOR_WHITE},
    },
    "moth": {
        "idle": {"W": curses.COLOR_RED, "A": curses.COLOR_YELLOW,
                 "Y": curses.COLOR_YELLOW, "E": curses.COLOR_BLACK},
        "relit": {"W": curses.COLOR_BLUE, "A": curses.COLOR_CYAN,
                  "Y": curses.COLOR_WHITE, "E": curses.COLOR_BLACK},
    },
}

MONO_FALLBACK = {
    "ember": ("   ▄▀    ", "  ▄▀▀▄   ", " █◉  ◉█  ", " ▀████▀  "),
    "fuse": (" ▄▀▀▀▄ ", " █⚡ ◉█ ", " ▀▄▄▄▀ "),
    "moth": (" ▄▀▄▀▄ ", " █◉ ◉█ ", "  ▀▄▀  "),
}

DEFAULT_MASCOT = "ember"


class SpritePalette:
    """Allocates and caches curses color pairs for half-block sprite cells."""

    def __init__(self, use_color, start_pair=30):
        self.use_color = use_color
        self.next_pair = start_pair
        self.pairs = {}
        self.high_color = use_color and getattr(curses, "COLORS", 0) >= 256

    def _pair(self, fg, bg):
        key = (fg, bg)
        if key not in self.pairs:
            pid = self.next_pair
            self.next_pair += 1
            try:
                curses.init_pair(pid, fg, bg)
                self.pairs[key] = curses.color_pair(pid)
            except curses.error:
                self.pairs[key] = 0
        return self.pairs[key]

    def draw(self, win, y, x, name=DEFAULT_MASCOT, state="idle"):
        """Draw a 3-row mascot at (y, x). Returns width drawn."""
        if not self.use_color:
            lines = MONO_FALLBACK.get(name, MONO_FALLBACK[DEFAULT_MASCOT])
            for dy, line in enumerate(lines):
                _safe_addstr(win, y + dy, x, line, curses.A_BOLD)
            return len(lines[0])

        grid = SPRITES.get(name, SPRITES[DEFAULT_MASCOT])
        table = PALETTES_256 if self.high_color else PALETTES_8
        pal = table.get(name, table[DEFAULT_MASCOT])[state]
        for row_idx, py in enumerate(range(0, len(grid), 2)):
            top = grid[py]
            bot = grid[py + 1] if py + 1 < len(grid) else "." * len(top)
            for dx, (t, b) in enumerate(zip(top, bot)):
                tc, bc = pal.get(t), pal.get(b)
                if tc is not None and bc is not None:
                    _safe_addstr(win, y + row_idx, x + dx, "▀", self._pair(tc, bc))
                elif tc is not None:
                    _safe_addstr(win, y + row_idx, x + dx, "▀", self._pair(tc, -1))
                elif bc is not None:
                    _safe_addstr(win, y + row_idx, x + dx, "▄", self._pair(bc, -1))
        return len(grid[0])


def _safe_addstr(win, y, x, text, attr=0):
    height, width = win.getmaxyx()
    if y < 0 or y >= height or x >= width:
        return
    clipped = text[: max(0, width - x - 1)]
    if not clipped:
        return
    try:
        win.addstr(y, x, clipped, attr)
    except curses.error:
        pass
