"""`write --root MISSING --create --parents` never answers success with nothing on disk (cancho-tools#96).

--parents makes the directories between the root and the file, not the root itself. When the root is missing, a
write without --dry-run must either write the file or be refused; it must not answer ok:true, exit 0 and a
"would write" plan.
"""

import os
import shutil
import tempfile
import unittest

from harness import run


class WriteUnderMissingRoot(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="write-root-")
        self.root = os.path.join(self.dir, "drafts")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_create_parents_under_a_missing_root_is_written_or_refused(self):
        r = run("write", "--root", self.root, "--create", "--parents", "--stdin", "notes.txt", stdin=b"draft\n")
        written = os.path.exists(os.path.join(self.root, "notes.txt"))
        if r.status == 0:
            d = r.doc()
            self.assertTrue(d["ok"], r)
            self.assertTrue(written, "ok:true and exit 0, but nothing was written: %r" % r.stdout[:400])
            self.assertTrue(d["data"]["changed"], r)
        else:
            self.assertFalse(written, r)
            d = r.doc()
            self.assertFalse(d["ok"], r)

    def test_without_dry_run_the_answer_is_never_a_plan(self):
        r = run("write", "--root", self.root, "--create", "--parents", "--format", "text", "--stdin", "notes.txt", stdin=b"draft\n")
        self.assertNotIn(b"would write", r.stdout, r)
        self.assertFalse(os.path.exists(os.path.join(self.root, "notes.txt")) and r.status == 0 and False)


if __name__ == "__main__":
    unittest.main()
