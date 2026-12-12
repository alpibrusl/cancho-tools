"""`replace` keeps the permission bits of the file it edits (issue 141).

A script keeps its executable bit and a private file stays private after a `replace`, as `sed -i` leaves them.
"""

import os
import unittest

from harness import Fixture, run


class ReplaceKeepsMode(unittest.TestCase):
    def setUp(self):
        self.fx = Fixture()
        build = self.fx.path("build.sh")
        build.write_bytes(b"#!/bin/sh\necho old\n")
        os.chmod(build, 0o755)
        secret = self.fx.path("secret.env")
        secret.write_bytes(b"TOKEN=old\n")
        os.chmod(secret, 0o600)

    def tearDown(self):
        self.fx.cleanup()

    def test_a_replaced_file_keeps_its_mode(self):
        cases = [
            ("build.sh", 0o755, b"#!/bin/sh\necho new\n"),
            ("secret.env", 0o600, b"TOKEN=new\n"),
        ]
        for name, mode, content in cases:
            with self.subTest(name=name):
                r = run("replace", "--root", str(self.fx.root), "--old", "old", "--new", "new", name)
                self.assertEqual(r.status, 0, r)
                self.assertTrue(r.doc()["data"]["changed"], r)
                path = self.fx.path(name)
                self.assertEqual(os.stat(path).st_mode & 0o777, mode)
                self.assertEqual(path.read_bytes(), content)


if __name__ == "__main__":
    unittest.main()
