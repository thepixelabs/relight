import json
import os
import tempfile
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
