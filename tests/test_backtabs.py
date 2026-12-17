import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from backtabs import cli, sources, terminals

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

    def find(self):
        return sources.find(BOOT, 12, self.claude, self.agy)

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

    def test_missing_folders(self):
        self.assertEqual(sources.find(BOOT, 12, "/nope", "/nope"), [])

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
        self.assertEqual(found.argv()[-1], sources.SKIP_FLAG)

    def test_picking(self):
        self.assertEqual(cli.pick("3 1-2,3", 5), [3, 1, 2])
        self.assertEqual(cli.pick("all", 2), [1, 2])
        for bad in ("0", "6", "2-1", "x", "1-"):
            self.assertIsNone(cli.pick(bad, 5), bad)

if __name__ == "__main__":
    unittest.main()
