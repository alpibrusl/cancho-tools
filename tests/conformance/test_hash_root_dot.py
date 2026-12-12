"""path.absolute, not path.outside-root, for an absolute operand under a relative --root (issue 129).

With `--root .` the root is the relative spelling ".", so no absolute path starts with it. An absolute path inside the
working directory is therefore refused as "absolute where a path relative to --root is wanted" (path.absolute, exit 2),
not as "not under --root" (path.outside-root, exit 4). The program cannot read the working directory, so it gives no
repair for that refusal.
"""

import unittest

from harness import Fixture, run


class HashRootDot(unittest.TestCase):
    def setUp(self):
        self.fx = Fixture()
        (self.fx.root / "file.txt").write_bytes(b"hello\n")

    def tearDown(self):
        self.fx.cleanup()

    def test_absolute_path_under_relative_root_is_path_absolute(self):
        target = str(self.fx.root / "file.txt")
        r = run("hash", "--root", ".", target, cwd=self.fx.root)
        self.assertEqual(r.status, 2, r.stdout[:300])
        self.assertEqual(r.first_rule(), "path.absolute", r.stdout[:300])
        self.assertNotIn("path.outside-root", [e["rule"] for e in r.errors()])


if __name__ == "__main__":
    unittest.main()
