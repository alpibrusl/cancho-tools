"""`seek --max-count 0 --require-match` reports a match that exists (cancho-tools#139).

With --max-count 0 the first match hits the cap before it is counted, so `found` stays 0. The require-match refusal must
use `truncated` as well: a file that contains the pattern is never `precondition.no-match`. A pattern that is absent still
exits 8 with that rule.
"""

import unittest

from harness import Fixture, run


class MaxCountZeroRequireMatch(unittest.TestCase):
    def setUp(self):
        self.fx = Fixture()
        self.fx.path("menu.txt").write_bytes(b"soup\nbread\n")

    def tearDown(self):
        self.fx.cleanup()

    def test_a_present_pattern_is_not_reported_as_no_match(self):
        root = str(self.fx.root)
        r = run("seek", "--root", root, "-m", "0", "--require-match", "bread", "menu.txt", cwd=root)
        self.assertNotEqual(r.status, 8, r)
        for line in r.lines():
            if line.get("type") == "error":
                self.assertNotEqual(line["error"]["rule"], "precondition.no-match", r)
        end = r.lines()[-1]
        self.assertEqual(end["type"], "end")
        self.assertTrue(end["truncated"], r)

    def test_an_absent_pattern_is_still_no_match(self):
        root = str(self.fx.root)
        r = run("seek", "--root", root, "-m", "0", "--require-match", "cheese", "menu.txt", cwd=root)
        self.assertEqual(r.status, 8, r)
        self.assertEqual(r.first_rule(), "precondition.no-match", r)


if __name__ == "__main__":
    unittest.main()
