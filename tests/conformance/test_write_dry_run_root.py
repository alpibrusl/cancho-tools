"""`write --dry-run --create --parents` under a missing --root refuses as the real write does (cancho-tools issue 133).

--parents makes the directories between the root and the file, never the root itself. A dry run must therefore refuse a
missing root with io.not-found, exit 3, and plan nothing; under an existing root it still plans the create (exit 9).
"""

import os
import shutil
import unittest

from harness import Fixture, run


class WriteDryRunUnderRoot(unittest.TestCase):
    def setUp(self):
        self.fixture = Fixture()
        self.root = self.fixture.dir / "drafts"

    def tearDown(self):
        self.fixture.cleanup()

    def test_dry_run_under_a_missing_root_is_refused_as_the_write_is(self):
        self.assertFalse(os.path.isdir(self.root))
        r = run("write", "--root", str(self.root), "--create", "--parents", "--dry-run", "--stdin", "d/f.txt", stdin=b"x")
        self.assertEqual(r.status, 3, r)
        self.assertEqual(r.first_rule(), "io.not-found", r)
        d = r.doc()
        self.assertFalse(d.get("planned_actions"), r)
        self.assertFalse(os.path.isdir(self.root), "the dry run made the root")

    def test_dry_run_under_an_existing_root_still_plans_the_create(self):
        os.mkdir(self.root)
        r = run("write", "--root", str(self.root), "--create", "--parents", "--dry-run", "--stdin", "d/f.txt", stdin=b"x")
        self.assertEqual(r.status, 9, r)
        d = r.doc()
        self.assertTrue(d["dry_run"], r)
        actions = d["planned_actions"]
        self.assertEqual(len(actions), 1, r)
        self.assertEqual(actions[0]["op"], "create", r)
        self.assertEqual(actions[0]["path"], "d/f.txt", r)
        self.assertFalse(os.path.exists(os.path.join(self.root, "d")), "the dry run made a directory")


if __name__ == "__main__":
    unittest.main()
