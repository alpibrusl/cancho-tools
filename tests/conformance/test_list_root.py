"""`list /` names the root's entries `/NAME`, not `//NAME` (cancho-tools#106).

Checked by running the built binary on the real root: every entry path in NDJSON and every line of
`--format text` begins with exactly one slash.
"""

import unittest

from harness import run


class ListRoot(unittest.TestCase):
    def test_root_entries_have_one_leading_slash_in_ndjson(self):
        r = run("list", "--max-entries", "50", "/")
        entries = [line["path"] for line in r.lines() if line.get("type") == "entry"]
        self.assertTrue(entries, r)
        for path in entries:
            self.assertTrue(path.startswith("/"), path)
            self.assertFalse(path.startswith("//"), path)

    def test_root_entries_have_one_leading_slash_in_text(self):
        r = run("list", "--format", "text", "--max-entries", "50", "/")
        lines = r.stdout.decode("utf-8").splitlines()
        self.assertTrue(lines, r)
        for line in lines:
            self.assertTrue(line.startswith("/"), line)
            self.assertFalse(line.startswith("//"), line)


if __name__ == "__main__":
    unittest.main()
