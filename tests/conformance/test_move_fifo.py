"""`move --if-sha256` on a FIFO, socket or device: refused by its own rule, before any open.

A FIFO has no hash to check, and opening it would wait for a writer. The refusal is `path.not-regular`
(exit 4), and the FIFO is left where it was. Before this rule the same refusal was `io.read-failed`
(exit 1), which told an agent to retry.
"""

import hashlib
import os
import stat
import unittest

from harness import Fixture, run

EMPTY_SHA = hashlib.sha256(b"").hexdigest()


class FifoRefusal(unittest.TestCase):
    def setUp(self):
        self.fx = Fixture()
        os.mkfifo(self.fx.path("queue"))

    def tearDown(self):
        self.fx.cleanup()

    def assert_refused_as_not_regular(self, r):
        self.assertEqual(r.first_rule(), "path.not-regular", r)
        self.assertEqual(r.status, 4, r)
        self.assertNotIn(r.first_rule(), ("io.read-failed", "io.write-failed"))
        self.assertTrue(stat.S_ISFIFO(os.lstat(self.fx.path("queue")).st_mode), "the FIFO was moved or replaced")
        self.assertFalse(os.path.lexists(self.fx.path("queue2")), "the destination was made")

    def test_rename_with_if_sha256_refuses_a_fifo(self):
        r = run("move", "--root", str(self.fx.root), "--if-sha256", EMPTY_SHA, "queue", "queue2")
        self.assert_refused_as_not_regular(r)

    def test_remove_with_if_sha256_refuses_a_fifo(self):
        r = run("move", "--root", str(self.fx.root), "--remove", "--if-sha256", EMPTY_SHA, "queue")
        self.assert_refused_as_not_regular(r)


if __name__ == "__main__":
    unittest.main()
