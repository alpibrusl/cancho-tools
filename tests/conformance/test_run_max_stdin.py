"""`run --max-stdin N` without `--stdin` is refused before the program starts (cancho-tools issue 134).

The flag bounds the standard input that `--stdin` passes. Given alone it used to do nothing and say nothing: the program
started, received no input, and the answer was ok. It is now `args.conflict` (exit 2), with a hint that names `--stdin`,
and the program is not run.
"""

import unittest

from harness import run, validate


class MaxStdinNeedsStdin(unittest.TestCase):
    def test_max_stdin_without_stdin_is_refused_and_the_program_does_not_run(self):
        r = run("run", "--max-stdin", "5", "--", "args", "x", stdin=b"payload")
        self.assertEqual(r.status, 2, r)
        d = r.doc()
        self.assertFalse(d["ok"], r)
        self.assertEqual(r.first_rule(), "args.conflict", r)
        self.assertIn("--stdin", r.errors()[0]["hint"])
        self.assertNotIn(b"[x]", r.stdout, "the program ran")
        self.assertEqual(validate(r), [])


if __name__ == "__main__":
    unittest.main()
