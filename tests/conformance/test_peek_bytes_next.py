"""`peek --bytes` names where to go on when a range stops before the end of the file (cancho-tools#86).

A byte range that ends before the end of the file answers `next: {"byte": B}`, as a line range answers `{"line": B+1}`;
`next` is null only at the end. A caller following `next` must arrive at the end of the file.
"""

import os
import shutil
import tempfile
import unittest

from harness import run

CONTENT = b"0123456789"


class PeekBytesNext(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="peek-next-")
        with open(os.path.join(self.dir, "ten.bin"), "wb") as f:
            f.write(CONTENT)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def data(self, *args):
        r = run("peek", "--root", self.dir, *args, "ten.bin")
        self.assertEqual(r.status, 0, r)
        return r.doc()["data"]

    def test_a_range_before_the_end_names_its_next_byte(self):
        d = self.data("--bytes", "2:5")
        self.assertEqual(d["text"], "234")
        self.assertEqual(d["eof"], False)
        self.assertEqual(d["next"], {"byte": 5})

    def test_a_range_to_the_end_has_no_next(self):
        d = self.data("--bytes", "2:10")
        self.assertEqual(d["text"], "23456789")
        self.assertEqual(d["eof"], True)
        self.assertIsNone(d["next"])

    def test_following_next_reads_the_whole_file(self):
        got = b""
        at = 0
        steps = 0
        while True:
            d = self.data("--bytes", "%d:%d" % (at, at + 4))
            got += d["text"].encode()
            steps += 1
            self.assertLess(steps, 10, "following next did not reach the end")
            if d["next"] is None:
                break
            at = d["next"]["byte"]
        self.assertEqual(got, CONTENT)


if __name__ == "__main__":
    unittest.main()
