import fcntl
import os
import unittest

from harness import Fixture, run, sha256


class SidecarIsRefused(unittest.TestCase):
    def setUp(self):
        self.fx = Fixture()
        self.root = str(self.fx.root)
        self.notes = self.fx.path("notes.txt")
        self.sidecar = self.fx.path("notes.txt.cancho-lock")
        self.notes.write_bytes(b"first\n")
        self.sidecar.write_bytes(b"")
        self.held = open(self.sidecar, "a")
        fcntl.flock(self.held, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def tearDown(self):
        self.held.close()
        self.fx.cleanup()

    def test_a_lock_sidecar_is_refused_and_the_held_lock_keeps_holding(self):
        before = os.stat(self.sidecar)
        r = run("write", "--root", self.root, "--if-sha256", sha256(b""),
                "--stdin", "notes.txt.cancho-lock", stdin=b"x")
        self.assertNotEqual(r.status, 0, r)
        self.assertEqual(r.first_rule(), "path.bad-name", r)
        after = os.stat(self.sidecar)
        self.assertEqual(after.st_ino, before.st_ino, "the sidecar was replaced")
        self.assertEqual(after.st_size, 0)
        r2 = run("write", "--root", self.root, "--if-sha256", sha256(b"first\n"),
                 "--stdin", "notes.txt", stdin=b"second\n")
        self.assertEqual(r2.first_rule(), "conflict.locked", r2)
        self.assertEqual(self.notes.read_bytes(), b"first\n")


if __name__ == "__main__":
    unittest.main()
