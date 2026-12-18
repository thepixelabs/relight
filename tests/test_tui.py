import curses
import io
import os
import unittest
from unittest import mock

from relight import cli, sources
from relight.tui import model, render

BOOT = 2_000_000_000.0


def _sample_sessions():
    return [
        sources.Session("claude", "11111111-aaaa-bbbb-cccc-000000000001",
                        "/work/webapp", "Fix login redirect", BOOT - 300, skip=True),
        sources.Session("gemini", "11111111-aaaa-bbbb-cccc-000000000002",
                        "/work/cli", "Draft release notes", BOOT - 600),
        sources.Session("codex", "11111111-aaaa-bbbb-cccc-000000000003",
                        "/work/webapp", "Migrate webhooks", BOOT - 7200, skip=True),
        sources.Session("copilot", "11111111-aaaa-bbbb-cccc-000000000004",
                        "/work/api", "Fix flaky e2e tests", BOOT - 90000),
    ]


class TuiModelTest(unittest.TestCase):
    def test_time_grouping_and_saved_numbers_preserved(self):
        sessions = _sample_sessions()
        state = model.PickerState(sessions, cutoff=BOOT)
        headers = [r.label for r in state.rows if r.kind == "header"]
        self.assertEqual(headers, ["Just before restart", "Earlier that day", "Earlier days"])

        # Cycle to folder grouping: saved numbers stay identical even when order changes.
        state.handle_key("g")
        self.assertEqual(state.group_mode, "folder")
        by_id = {r.item.session.id: r.item.number for r in state.rows if r.kind == "session"}
        self.assertEqual(by_id[sessions[0].id], 1)
        self.assertEqual(by_id[sessions[2].id], 3)

        # Cycle to agent grouping and back to time.
        state.handle_key("g")
        self.assertEqual(state.group_mode, "agent")
        state.handle_key("g")
        self.assertEqual(state.group_mode, "time")

    def test_open_at_crash_bucket_and_filter(self):
        sessions = _sample_sessions()
        sessions[2] = sources.Session(
            sessions[2].tool, sessions[2].id, sessions[2].cwd,
            sessions[2].title, sessions[2].last, skip=True, was_open=True,
        )
        state = model.PickerState(sessions, cutoff=BOOT)
        headers = [r.label for r in state.rows if r.kind == "header"]
        self.assertEqual(headers[0], "Open at crash")
        first_row = next(r for r in state.rows if r.kind == "session")
        # Saved number (#3) is preserved even when promoted to the top group.
        self.assertEqual(first_row.item.number, 3)

        # Filtering by "crash" finds the open-at-crash session.
        state.handle_key("/")
        for ch in "crash":
            state.handle_key(ch)
        state.handle_key("ENTER")
        self.assertEqual([r.item.number for r in state.rows if r.kind == "session"], [3])

    def test_navigation_skips_headers_and_toggles_selection(self):
        state = model.PickerState(_sample_sessions(), cutoff=BOOT)
        self.assertEqual(state.current.number, 1)

        state.handle_key("j")
        self.assertEqual(state.current.number, 2)
        state.handle_key("DOWN")
        self.assertEqual(state.current.number, 3)
        state.handle_key("k")
        self.assertEqual(state.current.number, 2)

        state.handle_key(" ")
        self.assertEqual(state.selected, {2})
        action, picked = state.handle_key("ENTER")
        self.assertEqual((action, picked), ("confirm", [2]))

    def test_already_open_cannot_be_picked(self):
        sessions = _sample_sessions()
        state = model.PickerState(sessions, open_ids={sessions[0].id}, cutoff=BOOT)
        self.assertEqual(state.current.number, 1)

        state.handle_key(" ")
        self.assertEqual(state.selected, set())
        self.assertIn("force-open", state.status)

        action, nums = state.handle_key("ENTER")
        self.assertEqual((action, nums), ("confirm_open", [1]))

        action, nums = state.handle_key("f")
        self.assertEqual((action, nums), ("force", [1]))

        action, _ = state.handle_key("r")
        self.assertEqual(action, "refresh")

        # Select all skips already-open #1.
        state.handle_key("a")
        self.assertEqual(state.selected, {2, 3, 4})
        # Second 'a' deselects all.
        state.handle_key("a")
        self.assertEqual(state.selected, set())

    def test_number_typing_and_ranges(self):
        sessions = _sample_sessions()
        state = model.PickerState(sessions, open_ids={sessions[0].id}, cutoff=BOOT)
        for ch in "1 3-4":
            state.handle_key(ch)
        self.assertEqual(state.mode, "number")
        action, picked = state.handle_key("ENTER")
        # #1 is already open so it is dropped; #3 and #4 are returned.
        self.assertEqual((action, picked), ("confirm", [3, 4]))

    def test_filter_and_escape_and_quit(self):
        state = model.PickerState(_sample_sessions(), cutoff=BOOT)
        state.handle_key("/")
        for ch in "webhooks":
            state.handle_key(ch)
        state.handle_key("ENTER")
        self.assertEqual(state.mode, "normal")
        self.assertEqual([r.item.number for r in state.rows if r.kind == "session"], [3])

        # First Esc/q clears active filter; second q quits.
        action, _ = state.handle_key("q")
        self.assertEqual(action, "continue")
        self.assertEqual(state.query, "")
        action, _ = state.handle_key("q")
        self.assertEqual(action, "quit")

    def test_toggle_ask_permissions(self):
        state = model.PickerState(_sample_sessions(), cutoff=BOOT, ask_permissions=False)
        state.handle_key("p")
        self.assertTrue(state.ask_permissions)
        state.handle_key("p")
        self.assertFalse(state.ask_permissions)

    def test_mark_opened_and_sync_after_tab_closed(self):
        state = model.PickerState(_sample_sessions(), cutoff=BOOT)
        state.handle_key(" ")
        self.assertEqual(state.selected, {1})
        state.mark_opened([1])
        self.assertEqual(state.selected, set())
        self.assertTrue(state.by_number[1].is_open)
        self.assertTrue(state.by_number[1].was_opened)

        # Once the user closes that tab, live ps refresh clears is_open
        # while keeping was_opened, clears the [opened] row badge, and allows re-picking.
        self.assertEqual(render.row_badge(state.by_number[1]), " [opened]")
        state.sync_open_ids(set())
        self.assertFalse(state.by_number[1].is_open)
        self.assertTrue(state.by_number[1].was_opened)
        self.assertEqual(state.open_count(), 0)
        self.assertNotIn("[opened]", render.row_badge(state.by_number[1]))
        self.assertEqual(render.row_badge(state.by_number[1]), " !skip")
        state.handle_key(" ")
        self.assertEqual(state.selected, {1})

    def test_open_for_tui_callback_supports_force_open(self):
        sessions = _sample_sessions()
        cb = cli._open_for_tui(sessions, "iterm")
        with mock.patch.object(cli.running, "running_ids", return_value=set()), \
                mock.patch.object(cli.terminals, "open_all") as open_all:
            opened, msg = cb([1], True)
        self.assertEqual(opened, [1])
        self.assertIn("Reopened 1 session", msg)
        self.assertFalse(open_all.call_args[0][0][0].skip)
        self.assertTrue(sessions[0].skip)

        # Force-open bypasses running_ids and opens in a new window anyway.
        with mock.patch.object(cli.running, "running_ids", return_value={sessions[0].id}), \
                mock.patch.object(cli.terminals, "open_all") as open_all:
            opened_blocked, _ = cb([1], False, False)
            opened_forced, _ = cb([1], False, True)
        self.assertEqual(opened_blocked, [])
        self.assertEqual(opened_forced, [1])
        self.assertEqual(open_all.call_count, 1)


class TuiFallbackAndRenderHelpersTest(unittest.TestCase):
    def test_plain_flag_and_non_tty_fallback(self):
        args_plain = cli.parse(["--plain"])
        self.assertFalse(cli.use_tui(args_plain))

        args_default = cli.parse([])
        with mock.patch("sys.stdin.isatty", return_value=False), \
                mock.patch("sys.stdout.isatty", return_value=True):
            self.assertFalse(cli.use_tui(args_default))

        with mock.patch("sys.stdin.isatty", return_value=True), \
                mock.patch("sys.stdout.isatty", return_value=True), \
                mock.patch.dict(os.environ, {"TERM": "dumb"}):
            self.assertFalse(cli.use_tui(args_default))

    def test_curses_error_falls_back_to_plain(self):
        sessions = _sample_sessions()[:1]
        args = cli.parse([])
        buf = io.StringIO()
        with mock.patch("sys.stdin.isatty", return_value=True), \
                mock.patch("sys.stdout.isatty", return_value=True), \
                mock.patch.dict(os.environ, {"TERM": "xterm-256color"}), \
                mock.patch("relight.tui.pick_interactive", side_effect=curses.error("no tty")), \
                mock.patch("sys.stdout", buf), \
                mock.patch("builtins.input", return_value="1"):
            picked = cli.choose_interactive(sessions, set(), args)
        self.assertEqual(picked, [1])
        self.assertIn("Fix login redirect", buf.getvalue())

    def test_no_color_and_truncation_helpers(self):
        with mock.patch.dict(os.environ, {"NO_COLOR": "1"}):
            self.assertFalse(render.colors_enabled())
        self.assertEqual(render.clip("abcdef", 4), "abc…")
        self.assertEqual(render.short_folder("~/a/very/long/project", 10), "…g/project")
        self.assertNotIn("\x1b", model.display_folder("/tmp/\x1b[31mevil"))


if __name__ == "__main__":
    unittest.main()
