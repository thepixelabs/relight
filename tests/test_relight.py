import io
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from relight import cli, sources, terminals
from relight.providers import base

BOOT = 2_000_000_000.0
IDENT = "11111111-2222-3333-4444-555555555555"


class SourcesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.claude = Path(self.tmp.name) / "claude"
        self.agy = Path(self.tmp.name) / "agy"
        (self.claude / "projects" / "p").mkdir(parents=True)
        self.agy.mkdir()

    def date_files(self):
        """Give every sample file a modification time just before the boot."""
        for path in Path(self.tmp.name).rglob("*"):
            if path.is_file():
                os.utime(path, (BOOT - 60, BOOT - 60))

    def find(self):
        self.date_files()
        return sources.find(BOOT, 12, {"claude": self.claude, "gemini": self.agy})

    def test_claude_session_ignores_activity_after_boot(self):
        rows = [{"type": "user", "cwd": "/w", "timestamp": "2033-05-18T03:00:00Z"},
                {"type": "ai-title", "aiTitle": "Fix \x1b[31mbug"},
                {"type": "user", "timestamp": "2033-05-19T03:00:00Z"}]
        path = self.claude / "projects" / "p" / f"{IDENT}.jsonl"
        path.write_text("not json\n" + "\n".join(map(json.dumps, rows)))
        [found] = self.find()
        self.assertEqual(found.title, "Fix [31mbug")
        self.assertLess(found.last, BOOT)

    def test_agy_session_and_unsafe_id(self):
        rows = [{"conversationId": i, "timestamp": (BOOT - 60) * 1000,
                 "workspace": "/w", "display": "hello"}
                for i in (IDENT, "x; rm -rf ~")]
        (self.agy / "history.jsonl").write_text("\n".join(map(json.dumps, rows)))
        self.assertEqual([s.id for s in self.find()], [IDENT])

    def test_skips_files_untouched_in_window(self):
        rows = [{"type": "user", "cwd": "/w", "timestamp": "2033-05-18T03:00:00Z"}]
        path = self.claude / "projects" / "p" / f"{IDENT}.jsonl"
        path.write_text(json.dumps(rows[0]))
        self.date_files()
        os.utime(path, (BOOT - 86400, BOOT - 86400))
        self.assertEqual(sources.find(BOOT, 12, {"claude": self.claude}), [])

    def test_missing_folders(self):
        roots = dict.fromkeys(("claude", "gemini", "codex", "copilot"), "/nope")
        self.assertEqual(sources.find(BOOT, 12, roots), [])

    def test_command_quotes_folder(self):
        s = sources.Session("claude", IDENT, "/a b;c", "t", 1.0)
        self.assertEqual(terminals.command_line(s),
                         f"cd '/a b;c' && claude --resume {IDENT}")

    def test_skip_flag_follows_last_mode_before_boot(self):
        rows = [{"type": "user", "cwd": "/w", "timestamp": "2033-05-18T03:00:00Z",
                 "permissionMode": "bypassPermissions"},
                {"type": "user", "timestamp": "2033-05-19T03:00:00Z",
                 "permissionMode": "default"}]
        path = self.claude / "projects" / "p" / f"{IDENT}.jsonl"
        path.write_text("\n".join(map(json.dumps, rows)))
        [found] = self.find()
        self.assertEqual(found.argv()[-1], base.SKIP["claude"])

    def test_claude_crashed_pid_file_marks_open_at_crash_and_sorts_first(self):
        crashed_id = IDENT
        closed_id = "22222222-3333-4444-5555-666666666666"
        post_boot_id = "33333333-4444-5555-6666-777777777777"
        stale_zombie_id = "44444444-5555-6666-7777-888888888888"

        # Closed session is newer than crashed session, but crashed session sorts first.
        for sid, ts in (
            (crashed_id, "2033-05-18T01:00:00Z"),
            (closed_id, "2033-05-18T03:20:00Z"),
            (post_boot_id, "2033-05-18T03:10:00Z"),
            (stale_zombie_id, "2033-05-18T03:05:00Z"),
        ):
            row = {"type": "user", "cwd": "/w", "timestamp": ts}
            (self.claude / "projects" / "p" / f"{sid}.jsonl").write_text(json.dumps(row))

        sdir = self.claude / "sessions"
        sdir.mkdir()
        # Pre-boot crashed session PID file (ms timestamps).
        (sdir / "12345.json").write_text(json.dumps({
            "pid": 12345, "sessionId": crashed_id,
            "startedAt": int((BOOT - 10000) * 1000),
            "updatedAt": int((BOOT - 7200) * 1000),
        }))
        # Post-boot live session PID file must NOT mark was_open.
        (sdir / "23456.json").write_text(json.dumps({
            "pid": 23456, "sessionId": post_boot_id,
            "startedAt": int((BOOT + 120) * 1000),
            "updatedAt": int((BOOT + 180) * 1000),
        }))
        # Zombie PID file from days earlier before the session was resumed and closed.
        zombie = sdir / "34567.json"
        zombie.write_text(json.dumps({
            "pid": 34567, "sessionId": stale_zombie_id,
            "startedAt": int((BOOT - 86400 * 5) * 1000),
            "updatedAt": int((BOOT - 86400 * 5) * 1000),
        }))
        # Corrupt file must be ignored cleanly.
        (sdir / "bad.json").write_text("{not json")

        self.date_files()
        os.utime(zombie, (BOOT - 86400 * 5, BOOT - 86400 * 5))

        found = sources.find(BOOT, 12, {"claude": self.claude})
        by_id = {s.id: s for s in found}
        self.assertEqual(found[0].id, crashed_id)
        self.assertTrue(by_id[crashed_id].was_open)
        self.assertFalse(by_id[closed_id].was_open)
        self.assertFalse(by_id[post_boot_id].was_open)
        self.assertFalse(by_id[stale_zombie_id].was_open)

        buf = io.StringIO()
        with mock.patch("sys.stdout", buf):
            cli.show(found)
        self.assertIn("[open at crash]", buf.getvalue())

    def test_load_old_cache_without_was_open_field(self):
        old_row = {"tool": "claude", "id": IDENT, "cwd": "/w",
                   "title": "old", "last": BOOT - 60, "touched": BOOT - 60, "skip": False}
        with mock.patch.dict(os.environ, {"XDG_CACHE_HOME": self.tmp.name}):
            path = cli.cache_file()
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"key": [round(BOOT), 12], "sessions": [old_row]}))
            [loaded] = cli.load([round(BOOT), 12])
        self.assertFalse(loaded.was_open)

    def test_codex_session(self):
        root = Path(self.tmp.name) / "codex"
        folder = root / "sessions" / "2033" / "05" / "18"
        folder.mkdir(parents=True)
        at = "2033-05-18T03:00:00Z"
        rows = [("session_meta", {"id": IDENT, "cwd": "/w", "source": "cli"}),
                ("turn_context", {"approval_policy": "never",
                                  "permission_profile": {"type": "disabled"}}),
                ("event_msg", {"type": "user_message", "message": "fix it"})]
        (folder / "rollout-x.jsonl").write_text("\n".join(
            json.dumps({"timestamp": at, "type": k, "payload": p}) for k, p in rows))
        [found] = (self.date_files(), sources.find(BOOT, 12, {"codex": root}))[1]
        self.assertEqual(found.argv(), ["codex", "resume", IDENT, base.SKIP["codex"]])

    def test_codex_older_sandbox_field(self):
        from relight.providers import codex
        old = {"approval_policy": "never", "sandbox_policy": {"type": "danger-full-access"}}
        self.assertTrue(codex._unrestricted(old))
        self.assertFalse(codex._unrestricted({"approval_policy": "on-request",
                                              "permission_profile": {"type": "disabled"}}))

    def test_copilot_session(self):
        root = Path(self.tmp.name) / "copilot"
        folder = root / "session-state" / IDENT
        folder.mkdir(parents=True)
        (folder / "workspace.yaml").write_text("id: x\ncwd: /w\nname: Release notes\n")
        rows = [("user.message", {"content": "hi"}),
                ("session.permissions_changed", {"allowAllPermissions": False})]
        (folder / "events.jsonl").write_text("\n".join(
            json.dumps({"timestamp": "2033-05-18T03:00:00Z", "type": k, "data": d})
            for k, d in rows))
        [found] = (self.date_files(), sources.find(BOOT, 12, {"copilot": root}))[1]
        self.assertEqual((found.title, found.cwd), ("Release notes", "/w"))
        self.assertEqual(found.argv(), ["copilot", f"--resume={IDENT}"])
        self.assertTrue(found.was_open)

    def test_copilot_crash_vs_clean_shutdown_and_resume(self):
        root = Path(self.tmp.name) / "copilot"
        closed_id = "22222222-3333-4444-5555-666666666666"
        resumed_id = "33333333-4444-5555-6666-777777777777"
        post_shutdown_id = "44444444-5555-6666-7777-888888888888"

        def write_session(sid, events):
            folder = root / "session-state" / sid
            folder.mkdir(parents=True)
            (folder / "workspace.yaml").write_text("cwd: /w\n")
            (folder / "events.jsonl").write_text("\n".join(
                json.dumps({"timestamp": ts, "type": kind, "data": data})
                for ts, kind, data in events
            ))

        write_session(closed_id, [
            ("2033-05-18T03:10:00Z", "user.message", {"content": "done"}),
            ("2033-05-18T03:15:00Z", "session.shutdown", {}),
        ])
        write_session(resumed_id, [
            ("2033-05-18T01:00:00Z", "user.message", {"content": "resumed"}),
            ("2033-05-18T01:05:00Z", "session.shutdown", {}),
            ("2033-05-18T02:00:00Z", "session.resume", {}),
            ("2033-05-18T02:05:00Z", "user.message", {"content": "still open"}),
        ])
        write_session(post_shutdown_id, [
            ("2033-05-18T02:30:00Z", "user.message", {"content": "closed after boot"}),
            ("2033-05-19T03:00:00Z", "session.shutdown", {}),
        ])
        self.date_files()
        found = {s.id: s for s in sources.find(BOOT, 12, {"copilot": root})}
        self.assertFalse(found[closed_id].was_open)
        self.assertTrue(found[resumed_id].was_open)
        self.assertTrue(found[post_shutdown_id].was_open)

    def test_agy_crash_vs_clean_shutdown_from_cli_logs(self):
        crashed_id = IDENT
        closed_id = "22222222-3333-4444-5555-666666666666"
        no_log_id = "33333333-4444-5555-6666-777777777777"
        rows = [
            {"conversationId": crashed_id, "timestamp": (BOOT - 600) * 1000,
             "workspace": "/w", "display": "crashed"},
            {"conversationId": closed_id, "timestamp": (BOOT - 300) * 1000,
             "workspace": "/w", "display": "closed"},
            {"conversationId": no_log_id, "timestamp": (BOOT - 200) * 1000,
             "workspace": "/w", "display": "no log"},
        ]
        (self.agy / "history.jsonl").write_text("\n".join(map(json.dumps, rows)))
        log_dir = self.agy / "log"
        log_dir.mkdir()

        def log_name(ts):
            return time.strftime("cli-%Y%m%d_%H%M%S.log", time.localtime(ts))

        # Crashed conversation: pre-boot log with skip flag and NO shutdown line.
        (log_dir / log_name(BOOT - 500)).write_text(
            f"{base.SKIP['gemini']}: auto-approving\n"
            f"Sending user message to conversation {crashed_id}\n"
        )
        # Closed conversation: older crashed log, followed by newer cleanly exited log.
        (log_dir / log_name(BOOT - 400)).write_text(
            f"Sending user message to conversation {closed_id}\n"
        )
        (log_dir / log_name(BOOT - 250)).write_text(
            f"Streaming conversation {closed_id}\n"
            "CLI program exited, shutting down\n"
        )
        # Post-boot cleanly exited log for crashed_id must be ignored.
        (log_dir / log_name(BOOT + 300)).write_text(
            f"Streaming conversation {crashed_id}\n"
            "CLI program exited, shutting down\n"
        )

        found = self.find()
        by_id = {s.id: s for s in found}
        self.assertEqual(found[0].id, crashed_id)
        self.assertTrue(by_id[crashed_id].was_open)
        self.assertTrue(by_id[crashed_id].skip)
        self.assertFalse(by_id[closed_id].was_open)
        self.assertFalse(by_id[no_log_id].was_open)

    def test_list_is_kept_for_the_same_restart(self):
        first = [sources.Session("claude", IDENT, "/w", "a", 1.0)]
        with mock.patch.dict(os.environ, {"XDG_CACHE_HOME": self.tmp.name}), \
                mock.patch.object(cli.boot, "boot_time", return_value=BOOT), \
                mock.patch.object(cli.sources, "find", return_value=first) as find:
            args = cli.parse([])
            self.assertEqual(cli.scan(args), first)
            find.return_value = []          # files changed since: ignored
            self.assertEqual(cli.scan(args), first)
            self.assertEqual(cli.scan(cli.parse(["--refresh"])), [])
            self.assertEqual(find.call_count, 2)

    def test_picking(self):
        self.assertEqual(cli.pick("3 1-2,3", 5), [3, 1, 2])
        self.assertEqual(cli.pick("all", 2), [1, 2])
        for bad in ("0", "6", "2-1", "x", "1-"):
            self.assertIsNone(cli.pick(bad, 5), bad)

    def test_reopen_prints_command_and_skips_running(self):
        s1 = sources.Session("claude", IDENT, "/w", "a", 1.0, skip=True)
        args = cli.parse(["--print", "--ask-permissions"])
        with mock.patch.object(cli.running, "subprocess") as ps:
            ps.run.return_value.stdout = ""
            self.assertEqual(cli.reopen([(1, s1)], args), 0)
            self.assertFalse(s1.skip)
        with mock.patch.object(cli.running, "subprocess") as ps:
            ps.run.return_value.stdout = f"claude --resume {IDENT}\n"
            self.assertEqual(cli.reopen([(1, s1)], args), 0)

if __name__ == "__main__":
    unittest.main()
