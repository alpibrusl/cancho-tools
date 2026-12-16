"""`jsonq --pointer` accepts a pointer whose key holds `|`, and still refuses a jq filter.

A JSON Pointer names a member whose key holds `|` (`/a|b`): that is RFC 6901 syntax and needs no escape. The tool used to
refuse any pointer with a `|` anywhere as a jq filter. Only a string that does not start with `/` is a filter.
"""

import json
import os
import shutil
import tempfile
import unittest

from harness import run


class JsonqPipePointer(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="jsonq-pipe-")
        with open(os.path.join(self.dir, "doc.json"), "w") as f:
            f.write('{"a|b":1,"plain":{"x|y":[10,20]}}')

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def query(self, pointer):
        return run("jsonq", "--root", ".", "--pointer", pointer, "doc.json", cwd=self.dir)

    def test_a_pointer_to_a_key_with_a_pipe_names_the_member(self):
        r = self.query("/a|b")
        self.assertEqual(r.status, 0, r)
        d = r.doc()
        self.assertTrue(d["ok"], d)
        self.assertEqual(d["data"]["value"], 1)

    def test_a_pipe_in_a_nested_key_is_followed(self):
        r = self.query("/plain/x|y/1")
        self.assertEqual(r.status, 0, r)
        self.assertEqual(r.doc()["data"]["value"], 20)

    def test_a_jq_filter_is_still_refused(self):
        for filt in (".a[0]", ".a[0] | length", "| length"):
            with self.subTest(filter=filt):
                r = self.query(filt)
                self.assertEqual(r.status, 2, r)
                self.assertEqual(r.first_rule(), "query.unsupported-syntax", r)


if __name__ == "__main__":
    unittest.main()
