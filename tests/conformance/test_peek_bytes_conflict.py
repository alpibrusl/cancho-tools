"""`peek --bytes A:B --count-lines` is refused, not silently ignored (cancho-tools#93).

A byte range reads no line structure, so a line count cannot be honoured in bytes mode. The
flag used to be accepted and dropped: exit 0, total_lines null. It must now be refused with
args.conflict (exit 2), and nothing is read. --count-lines with --lines keeps working.
"""

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from harness import run


class BytesCountLines(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="peek-conflict-")
        Path(self.dir, "notes.txt").write_text("one\ntwo\nthree\nfour\n")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_bytes_with_count_lines_is_refused(self):
        r = run("peek", "--root", self.dir, "--bytes", "0:3", "--count-lines", "notes.txt")
        self.assertEqual(r.status, 2, r)
        self.assertEqual(r.first_rule(), "args.conflict", r)
        doc = json.loads(r.stdout.decode().splitlines()[0])
        self.assertFalse(doc["ok"], doc)

    def test_lines_with_count_lines_still_counts(self):
        r = run("peek", "--root", self.dir, "--lines", "1:1", "--count-lines", "notes.txt")
        self.assertEqual(r.status, 0, r)
        doc = json.loads(r.stdout.decode().splitlines()[0])
        self.assertEqual(doc["data"]["total_lines"], 4, doc)


if __name__ == "__main__":
    unittest.main()
