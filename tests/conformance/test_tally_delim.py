"""`tally --delim` without `--field` is refused, not silently ignored (cancho-tools#105).

`--delim` only means something with `--field`. Given alone it used to be accepted and dropped, and a caller who
forgot `--field` got a confident count of whole lines. It is now refused with exit 2 and an `args.*` rule naming
`--delim`, and `--field N --delim D` still counts fields as before.
"""

import json
import unittest

from harness import run

DATA = b"red,1\nred,2\nblue,3\n"


class TallyDelim(unittest.TestCase):
    def test_delim_without_field_is_refused(self):
        r = run("tally", "--delim", ",", stdin=DATA)
        self.assertEqual(r.status, 2, r)
        errs = r.errors()
        self.assertTrue(errs, r)
        self.assertTrue(errs[0]["rule"].startswith("args."), errs[0])
        self.assertIn("--delim", json.dumps(errs[0]))

    def test_field_with_delim_still_counts_fields(self):
        r = run("tally", "--field", "1", "--delim", ",", stdin=DATA)
        self.assertEqual(r.status, 0, r)
        self.assertEqual(r.doc()["data"]["total"], 3, r)
        self.assertEqual(r.doc()["data"]["distinct"], 2, r)


if __name__ == "__main__":
    unittest.main()
