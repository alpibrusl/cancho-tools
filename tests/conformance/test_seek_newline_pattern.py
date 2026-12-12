"""`seek` refuses a PATTERN that holds a newline (cancho-tools#138, first bullet).

seek searches one line at a time, so a PATTERN with a newline in it can never match. Such a PATTERN is refused with
`args.bad-value` (exit 2) before any file is read: the stream is one error record and the `end` record, with ok false.
A PATTERN without a newline searches as before.
"""

import unittest

from harness import Fixture, run


class NewlinePattern(unittest.TestCase):
    def setUp(self):
        self.fx = Fixture()
        self.fx.path("notes.txt").write_bytes(b"first line\nsecond line\n")

    def tearDown(self):
        self.fx.cleanup()

    def test_a_pattern_with_a_newline_is_refused_before_any_file_is_read(self):
        r = run("seek", "--root", self.fx.root, "line\nsecond", "notes.txt", cwd=self.fx.root)
        self.assertEqual(r.status, 2, r)
        self.assertEqual(r.first_rule(), "args.bad-value", r)
        errs = r.errors()
        self.assertTrue(errs[0]["hint"], "the hint is empty: %r" % errs[0])
        lines = r.lines()
        self.assertFalse(any(x.get("type") in ("file", "match") for x in lines), r)
        end = lines[-1]
        self.assertEqual(end["type"], "end", r)
        self.assertFalse(end["ok"], r)

    def test_a_pattern_without_a_newline_still_searches(self):
        r = run("seek", "--root", self.fx.root, "line", "notes.txt", cwd=self.fx.root)
        self.assertEqual(r.status, 0, r)
        matches = [x for x in r.lines() if x.get("type") == "match"]
        self.assertEqual(len(matches), 2, r)
        self.assertEqual(r.first_rule(), None, r)


if __name__ == "__main__":
    unittest.main()
