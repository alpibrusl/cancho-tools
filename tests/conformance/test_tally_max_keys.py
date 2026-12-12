"""`tally` says truncated when --max-keys stops the count.

When more distinct keys arrive than --max-keys allows, counting stops and the answer carries limit.too-many-keys. The
data must then say "truncated": true, because the counts are cut short. --top shortening the list still says true, and a
complete count still says false.
"""

import unittest

from harness import run

DATA = b"red\nred\ngreen\nblue\nred\ngreen\n"


class TallyMaxKeys(unittest.TestCase):
    def test_max_keys_that_stops_the_count_is_truncated(self):
        r = run("tally", "--max-keys", "2", stdin=DATA)
        self.assertEqual(r.status, 8, r)
        self.assertEqual(r.first_rule(), "limit.too-many-keys", r)
        self.assertIs(r.doc()["data"]["truncated"], True, r)

    def test_max_keys_that_does_not_stop_the_count_is_not_truncated(self):
        r = run("tally", "--max-keys", "10", stdin=DATA)
        self.assertEqual(r.status, 0, r)
        self.assertIs(r.doc()["data"]["truncated"], False, r)

    def test_top_that_shortens_the_list_is_truncated(self):
        r = run("tally", "--top", "1", stdin=DATA)
        self.assertEqual(r.status, 0, r)
        self.assertIs(r.doc()["data"]["truncated"], True, r)


if __name__ == "__main__":
    unittest.main()
