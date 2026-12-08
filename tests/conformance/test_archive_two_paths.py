"""`archive --op create --as gz|zst` with more than one PATH is refused before any file is read (cancho-tools#85).

The refusal used to come after every PATH had been opened, hashed and reported as a `file` record, and a missing PATH
answered `io.not-found` for an invocation that was never valid. Now it is `args.too-many-operands`, exit 2, with the
error and the end record alone, whether or not the PATHs exist and with or without `--dry-run`. One PATH still works.
"""

import json
import os
import shutil
import tempfile
import unittest

from harness import run


class TwoPaths(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="archive-two-")
        for name, data in (("first.txt", b"first\n"), ("second.txt", b"second\n")):
            with open(os.path.join(self.dir, name), "wb") as f:
                f.write(data)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_two_paths_are_refused_before_any_file_is_reported(self):
        for fmt in ("gz", "zst"):
            for extra in ([], ["--dry-run"]):
                for names in (["first.txt", "second.txt"], ["first.txt", "absent.txt"]):
                    with self.subTest(fmt=fmt, extra=extra, names=names):
                        out = "out.%s" % fmt
                        r = run("archive", "--root", self.dir, "--op", "create", "--as", fmt,
                                *extra, out, *names)
                        lines = [json.loads(l) for l in r.stdout.decode().splitlines()]
                        self.assertEqual(r.status, 2, r)
                        self.assertEqual([l for l in lines if l.get("type") == "file"], [], r)
                        errors = [l["error"] for l in lines if l.get("type") == "error"]
                        self.assertEqual([e["rule"] for e in errors], ["args.too-many-operands"], r)
                        end = lines[-1]
                        self.assertEqual(end.get("type"), "end", r)
                        self.assertFalse(end["ok"], r)
                        self.assertFalse(os.path.exists(os.path.join(self.dir, out)), r)

    def test_one_path_still_compresses(self):
        r = run("archive", "--root", self.dir, "--op", "create", "--as", "gz", "out.gz", "first.txt")
        self.assertEqual(r.status, 0, r)
        self.assertTrue(os.path.exists(os.path.join(self.dir, "out.gz")), r)


if __name__ == "__main__":
    unittest.main()
