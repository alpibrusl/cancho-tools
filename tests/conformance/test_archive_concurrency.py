"""`archive` is a writer, and says so (cancho-tools#108).

`introspect` and `skill` used to say `archive` is read-only and never writes, because nothing in the
concurrency rule told a writer that is not atomic as a whole apart from a reader. The readers keep
"read-only"; `write`, `replace` and `move` keep "locked"; `archive`, which places files and writes
archives, must say it writes.
"""

import unittest

from harness import introspect, run


class ArchiveConcurrency(unittest.TestCase):
    def test_introspect_does_not_call_archive_read_only(self):
        c = introspect("archive")["guarantees"]["concurrency"]
        self.assertNotIn("read-only", c)
        self.assertNotIn("never writes", c)

    def test_skill_does_not_call_archive_read_only(self):
        text = run("archive", "skill").stdout.decode("utf-8")
        self.assertNotIn("read-only; it never writes", text)
        self.assertIn("- **concurrency**: written", text)

    def test_readers_are_still_read_only(self):
        for tool in ("seek", "peek", "hash", "list", "jsonq", "tally"):
            with self.subTest(tool=tool):
                self.assertIn("read-only", introspect(tool)["guarantees"]["concurrency"])

    def test_writers_are_still_locked(self):
        for tool in ("write", "replace", "move"):
            with self.subTest(tool=tool):
                self.assertIn("locked", introspect(tool)["guarantees"]["concurrency"])


if __name__ == "__main__":
    unittest.main()
