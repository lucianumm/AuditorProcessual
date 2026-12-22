"""Batch 6 of the general audit: publishing, weekly schedules and pinned actions."""
from __future__ import annotations

import re
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
from check_public_links import REQUIRED_ASSETS, release_problems  # noqa: E402
from check_scheduled_runs import problems  # noqa: E402
from release_notes import checksums, code_version, main, notes  # noqa: E402


class Release(unittest.TestCase):
    def test_empty_release_is_reported(self):
        found = release_problems({"tag_name": "v1.1", "assets": [], "body": ""})
        self.assertEqual(len(found), len(REQUIRED_ASSETS) + 2)
        full = {"tag_name": "v1.2.0", "body": "notas", "assets": [{"name": n} for n in (*REQUIRED_ASSETS, "x-1.2.0-py3-none-any.whl")]}
        self.assertEqual(release_problems(full), [])

    def test_version_and_notes_come_from_the_code(self):
        version = code_version()
        self.assertTrue(notes(version, (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")))
        self.assertEqual(notes("2.0", "# C\n\n## 2.0 — hoje\n\n- a\n\n## 1.0 — ontem\n\n- b\n"), "- a")
        self.assertEqual(main(["--version", "v" + version]), 0)
        self.assertEqual(main(["--version", "0.0.1"]), 1)
        with self.assertRaises(ValueError):
            notes("9.9", "# C\n")

    def test_checksums_skip_their_own_file(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            with self.assertRaises(ValueError):
                checksums(folder)
            (folder / "a.zip").write_bytes(b"a")
            (folder / "SHA256SUMS.txt").write_text("velho", encoding="utf-8")
            self.assertEqual(checksums(folder), "ca978112ca1bbdcafac231b39a23dc4da786eff8147c4e72b9807785afee48bb  a.zip\n")


class Workflows(unittest.TestCase):
    def test_stopped_schedule_is_reported(self):
        now = datetime(2026, 12, 22, tzinfo=timezone.utc)
        ok = {"status": "completed", "conclusion": "failure", "created_at": "2026-12-15T00:00:00Z"}
        stuck = {"status": "queued", "conclusion": None, "created_at": "2026-12-21T00:00:00Z"}
        old = dict(ok, created_at="2026-12-07T00:00:00Z")
        self.assertEqual(problems({"a.yml": [stuck, ok]}, now), [])
        self.assertIn("2026-12-07", problems({"a.yml": [stuck, old]}, now)[0])
        self.assertIn("nenhuma", problems({"a.yml": [stuck]}, now)[0])

    def test_actions_are_pinned_by_commit(self):
        for path in (ROOT / ".github" / "workflows").glob("*.yml"):
            for use in re.findall(r"uses:\s*(\S+)", path.read_text(encoding="utf-8")):
                self.assertRegex(use, r"@[0-9a-f]{40}$", path.name)


if __name__ == "__main__":
    unittest.main()
