"""A `path.*` error names a path that is not UTF-8 by its bytes (cancho-tools PR 92).

The detail of every `path.*` refusal names the path it refused. A path that is not UTF-8 used to be written with U+FFFD in
place of each bad byte, so `caf\\xe9/../x` and `caf\\xe8/../x` were named alike. It is now written as text_or_bytes: a string
when it is UTF-8, `{"b64": ...}` with the exact bytes when it is not.

What is checked, by running the built binaries, on every tool that takes a path (the operands of `test_rules.WITH_PATH`) and
on `--root`:

* a path that is not UTF-8 is named as `{"b64": ...}` and the base64 decodes to the bytes given;
* two such paths that differ in one byte are named differently;
* a UTF-8 path is still a plain string.
"""

import base64
import json
import os
import shutil
import tempfile
import unittest

from harness import binary, run_argv
from test_rules import WITH_PATH

BAD = [b"caf\xe9", b"caf\xe8"]  # Latin-1 e-acute and e-grave: not UTF-8, and differ in one byte
GOOD = "café".encode("utf-8")


def detail_path(result):
    err = json.loads(result.stdout.decode("utf-8").splitlines()[0])["error"]  # a streaming tool writes more than one line
    return err["rule"], err["detail"]["path"]


class PathBytes(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="pathbytes-")
        self.root = os.path.join(self.dir, "root").encode()
        os.makedirs(self.root)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def refuse(self, tool, name, rule):
        argv = [binary(tool).encode(), b"--root", self.root] + [a.encode().replace(b"X", name) for a in WITH_PATH[tool]]
        r = run_argv(tool, argv)
        got_rule, path = detail_path(r)
        self.assertEqual((r.status, got_rule), (2, rule), r)
        return path

    def test_a_path_that_is_not_utf8_is_named_by_its_bytes(self):
        for tool in WITH_PATH:
            # an absolute path inside --root is path.absolute; one outside it is path.outside-root, which names no path
            for rule, shape in (("path.dotdot", b"%s/../x"), ("path.absolute", self.root + b"/%s/x")):
                with self.subTest(tool=tool, rule=rule):
                    named = []
                    for stem in BAD:
                        given = shape % stem
                        path = self.refuse(tool, given, rule)
                        self.assertIsInstance(path, dict, "a path that is not UTF-8 is named as {\"b64\": ...}")
                        self.assertEqual(base64.b64decode(path["b64"]), given)
                        named.append(path["b64"])
                    self.assertNotEqual(named[0], named[1], "two paths that differ in one byte are named alike")
                    self.assertEqual(self.refuse(tool, shape % GOOD, rule), (shape % GOOD).decode("utf-8"), "a UTF-8 path is a plain string")

    def test_a_root_that_is_not_utf8_is_named_by_its_bytes(self):
        for tool in WITH_PATH:
            with self.subTest(tool=tool):
                given = BAD[0] + b"/../x"
                argv = [binary(tool).encode(), b"--root", given] + [a.encode().replace(b"X", b"plain.txt") for a in WITH_PATH[tool]]
                r = run_argv(tool, argv)
                rule, path = detail_path(r)
                self.assertEqual((r.status, rule), (2, "path.dotdot"), r)
                self.assertEqual(base64.b64decode(path["b64"]), given)


if __name__ == "__main__":
    unittest.main()
