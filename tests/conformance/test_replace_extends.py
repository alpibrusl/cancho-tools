"""`replace` is idempotent when `--new` contains `--old` (cancho-tools#97).

A retried replace whose answer was lost must not change the file again. With `--old v1 --new v1.1`, the first run
writes `v1.1`; the second run finds `v1` inside the `v1.1` it wrote, and used to replace it again (`v1.1.1`), answering
`changed: true`. The second run must answer `changed: false`, exit 0, and leave the file as the first run left it.
"""

import os
import shutil
import tempfile
import unittest

from harness import run


class ReplaceExtends(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="replace-extends-")
        with open(os.path.join(self.dir, "release.txt"), "w") as f:
            f.write("version = v1\nname = demo\n")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def call(self):
        return run("replace", "--root", self.dir, "--old", "v1", "--new", "v1.1", "release.txt")

    def read(self):
        with open(os.path.join(self.dir, "release.txt")) as f:
            return f.read()

    def test_a_retried_extending_replace_changes_nothing(self):
        first = self.call()
        self.assertEqual(first.status, 0, first)
        self.assertTrue(first.doc()["data"]["changed"], first)
        after_first = self.read()
        self.assertEqual(after_first, "version = v1.1\nname = demo\n")

        second = self.call()
        self.assertEqual(second.status, 0, second)
        self.assertFalse(second.doc()["data"]["changed"], second)
        self.assertEqual(self.read(), after_first)

    def test_a_word_that_is_not_yet_extended_is_still_replaced(self):
        with open(os.path.join(self.dir, "release.txt"), "w") as f:
            f.write("version = v1 and v2\n")
        r = self.call()
        self.assertEqual(r.status, 0, r)
        self.assertTrue(r.doc()["data"]["changed"], r)
        self.assertEqual(self.read(), "version = v1.1 and v2\n")


if __name__ == "__main__":
    unittest.main()
