"""`peek --bytes ... --max-bytes 0` is refused (cancho-tools 146).

A zero budget in bytes mode never moves the cursor: `next` is the offset the call started at, so a caller that pages by
`next` repeats the same call forever. The request is refused with args.bad-value, exit 2. Lines mode keeps its answer:
the first line is always returned, so it makes progress.
"""

import unittest

import harness
from harness import run

TEXT = b"abc\ndef\n"


class PeekZeroBudget(unittest.TestCase):
    def setUp(self):
        self.fx = harness.Fixture()
        self.fx.path("f.txt").write_bytes(TEXT)

    def tearDown(self):
        self.fx.cleanup()

    def test_bytes_mode_refuses_a_zero_budget(self):
        r = run("peek", "--root", self.fx.root, "--bytes", "0:", "--max-bytes", "0", "f.txt")
        self.assertEqual(r.status, 2, r)
        self.assertEqual(r.first_rule(), "args.bad-value", r)
        data = r.doc().get("data")
        if isinstance(data, dict):
            self.assertFalse(data.get("truncated") and data.get("next") == {"byte": 0}, r)

    def test_lines_mode_still_makes_progress_on_a_zero_budget(self):
        r = run("peek", "--root", self.fx.root, "--max-bytes", "0", "f.txt")
        self.assertEqual(r.status, 0, r)
        self.assertEqual(r.doc()["data"]["next"], {"line": 2}, r)


if __name__ == "__main__":
    unittest.main()
