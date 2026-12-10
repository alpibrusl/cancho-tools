"""`seek --require-match` with no match says what to do (cancho-tools#94).

The `precondition.no-match` error must carry a non-empty hint, in the JSON record and in `--format text`, where the
error is followed by a `  hint: ` line. The exit status (8) and the stream's end record are unchanged.
"""

import os
import shutil
import tempfile
import unittest

from harness import run


class NoMatchHint(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="nomatch-")
        with open(os.path.join(self.dir, "menu.txt"), "w") as f:
            f.write("soup\nbread\n")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_the_json_error_has_a_hint(self):
        r = run("seek", "--root", self.dir, "--require-match", "cheese", "menu.txt", cwd=self.dir)
        self.assertEqual(r.status, 8)
        errs = [x["error"] for x in r.lines() if x.get("type") == "error"]
        self.assertEqual(len(errs), 1)
        self.assertEqual(errs[0]["rule"], "precondition.no-match")
        self.assertTrue(errs[0]["hint"], "the hint is empty: %r" % errs[0])
        end = r.lines()[-1]
        self.assertEqual(end["type"], "end")
        self.assertFalse(end["ok"])

    def test_text_mode_prints_the_hint_under_the_error(self):
        r = run("seek", "--root", self.dir, "--require-match", "--format", "text", "cheese", "menu.txt", cwd=self.dir)
        self.assertEqual(r.status, 8)
        lines = r.stderr.decode("utf-8").splitlines()
        self.assertTrue(lines and lines[0].startswith("seek: precondition.no-match: "), repr(lines))
        self.assertTrue(any(l.startswith("  hint: ") and len(l) > len("  hint: ") for l in lines), repr(lines))


if __name__ == "__main__":
    unittest.main()
