"""`move` refuses a lock sidecar as PATH (alpibrusl/cancho-tools#99).

A writer holds `<name>.cancho-lock` while it works. Renaming that sidecar lets the next writer lock a new one, so two writers
are inside the lock at once. The request: PATH whose name is a lock sidecar is refused with `path.bad-name`, exit 2, and the
sidecar stays where it is.
"""

import fcntl
import os
import shutil
import tempfile
import unittest

from harness import run


class MoveRefusesSidecar(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="move-sidecar-")
        with open(os.path.join(self.dir, "notes.txt"), "w") as f:
            f.write("first\n")
        self.lock = os.path.join(self.dir, "notes.txt.cancho-lock")
        open(self.lock, "w").close()

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_a_sidecar_as_path_is_refused_and_stays(self):
        r = run("move", "--root", self.dir, "notes.txt.cancho-lock", "old-lock")
        self.assertEqual(r.status, 2, r)
        self.assertEqual(r.first_rule(), "path.bad-name", r)
        self.assertTrue(os.path.exists(self.lock), "the sidecar was renamed")
        self.assertFalse(os.path.exists(os.path.join(self.dir, "old-lock")), "the sidecar was moved")

    def test_a_held_lock_still_refuses_a_write_after_a_refused_move(self):
        held = open(self.lock, "a")
        try:
            fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
            r = run("move", "--root", self.dir, "notes.txt.cancho-lock", "old-lock")
            self.assertEqual(r.status, 2, r)
            self.assertTrue(os.path.exists(self.lock))
            w = run("write", "--root", self.dir, "--if-sha256", "0" * 64, "--stdin", "notes.txt", stdin=b"third\n")
            self.assertEqual(w.first_rule(), "conflict.locked", w)
        finally:
            held.close()


if __name__ == "__main__":
    unittest.main()
