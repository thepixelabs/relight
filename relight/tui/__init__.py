"""Interactive curses session picker for relight."""
import curses
import os
import time

from .art import DEFAULT_MASCOT
from .model import PickerState
from .render import Renderer, init_theme, read_key

REFRESH_MS = 2000
OPEN_GRACE_SEC = 3.0


def pick_interactive(sessions, open_ids=(), cutoff=None, ask_permissions=False,
                     mascot=DEFAULT_MASCOT, on_open=None, on_refresh=None):
    """Run the full-screen TUI picker.

    When `on_open` is provided, confirming calls `on_open(numbers, ask_permissions, force)`
    which returns `(opened_numbers, status_message)`, marks those rows open, and
    keeps the TUI running until the user presses `q`.

    Without `on_open`, returns `(chosen_numbers, ask_permissions)`.
    Raises curses.error if the terminal cannot initialize curses.
    """
    os.environ.setdefault("ESCDELAY", "25")
    state = PickerState(
        sessions=sessions,
        open_ids=open_ids,
        cutoff=cutoff,
        ask_permissions=ask_permissions,
    )

    def _run(stdscr):
        try:
            curses.curs_set(0)
        except curses.error:
            pass
        stdscr.keypad(True)
        if on_refresh is not None:
            stdscr.timeout(REFRESH_MS)
        use_color = init_theme()
        renderer = Renderer(use_color=use_color, mascot=mascot)
        last_open_at = 0.0
        dirty = True

        def _do_open(nums, force=False):
            nonlocal last_open_at
            if on_open is None:
                return nums
            state.status = f"Opening {len(nums)}..."
            renderer.draw(stdscr, state)
            opened, msg = on_open(nums, state.ask_permissions, force)
            if opened:
                state.mark_opened(opened)
                last_open_at = time.monotonic()
            state.status = msg
            return None

        while True:
            if dirty:
                renderer.draw(stdscr, state)
                dirty = False
            key = read_key(stdscr)
            if not key:
                if (on_refresh is not None
                        and time.monotonic() - last_open_at >= OPEN_GRACE_SEC):
                    live = set(on_refresh())
                    current = {it.session.id for it in state.items if it.is_open}
                    if live != current:
                        state.sync_open_ids(live)
                        dirty = True
                continue
            if key == "RESIZE":
                dirty = True
                continue
            dirty = True
            action, result = state.handle_key(key)
            if action == "quit":
                return []
            if action == "refresh":
                if on_refresh is not None:
                    state.sync_open_ids(on_refresh())
                    state.status = "Refreshed running status."
                continue
            if action == "confirm_open":
                if on_refresh is not None:
                    live = on_refresh()
                    state.sync_open_ids(live)
                    num = result[0]
                    if not state.by_number[num].is_open:
                        ret = _do_open([num], force=False)
                        if ret is not None:
                            return ret
                        continue
                state.status = f"#{result[0]} is already open — press f to force-open in a new window."
                continue
            if action in ("confirm", "force"):
                ret = _do_open(result, force=(action == "force"))
                if ret is not None:
                    return ret

    chosen = curses.wrapper(_run)
    return chosen, state.ask_permissions
