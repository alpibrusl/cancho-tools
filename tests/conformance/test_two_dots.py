"""Two dots together inside a name (`v1..v2.diff`) are an answer, never a trap.

`open_read` and `open_dir` trap on any `..` in a path, a component or not, so `peek a..b` used to end the process with no
output. Opened by its whole name such a path is now `path.dotdot`; everywhere else it is a name like any other. Checked by
running the built binaries:

* a reader's path, a writer's directory, `write --content-file` and every tool's `--root` are refused, exit status 2, and
  the hint names a way that works;
* that way does work: `--root .` with the same path;
* what a writer opens by its leaf is not refused: `write`, `replace` and `move` on `p/a..b` without a root.
"""

import json
import os
import shutil
import tempfile
import unittest

from harness import EVERY, run
from test_rules import WITH_PATH

WRITERS = {"write", "replace", "move"}
NAMES = ("v1..v2", "x..y/plain", "p/v1..v2")


class TwoDots(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="two-dots-")
        self.fresh()

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def fresh(self):
        for name in os.listdir(self.dir):
            shutil.rmtree(os.path.join(self.dir, name)) if os.path.isdir(os.path.join(self.dir, name)) else os.remove(os.path.join(self.dir, name))
        for sub in ("x..y", "p", "d..e", "p/d..e"):
            os.mkdir(os.path.join(self.dir, sub))
        for name in NAMES + ("plain",):
            with open(os.path.join(self.dir, name), "w") as f:
                f.write('"alpha gamma"\n')

    def call(self, tool, *args):
        return run(tool, *args, stdin=b"new\n", cwd=self.dir)

    def refused(self, r, hint):
        self.assertEqual(r.status, 2, r)
        err = json.loads(r.stdout.decode().splitlines()[0])["error"]
        self.assertEqual(err["rule"], "path.dotdot", r)
        self.assertIn("two dots together", err["message"])
        self.assertIn(hint, err["hint"])
        self.assertIsNone(err["repair"], "a repair that would be refused again")

    def test_a_path_is_refused_only_where_it_is_opened_by_name_and_the_hint_works(self):
        for tool, base in WITH_PATH.items():
            names = ("d..e", "p/d..e") if tool == "list" else NAMES
            for name in names:
                if tool == "write":
                    name = name.replace("plain", "fresh").replace("v2", "v3")          # --create wants a new name
                args = [a.replace("X", name) for a in base]
                with self.subTest(tool=tool, name=name):
                    self.fresh()
                    if tool in WRITERS and ".." not in os.path.dirname(name):
                        self.assertEqual(self.call(tool, *args).status, 0)
                    else:
                        self.refused(self.call(tool, *args), "`--root .`")
                    self.fresh()
                    self.assertEqual(self.call(tool, "--root", ".", *args).status, 0)

    def test_the_content_file_is_opened_by_its_whole_name(self):
        self.refused(self.call("write", "--create", "--content-file", "p/v1..v2", "new"), "`--root .`")
        self.assertEqual(self.call("write", "--root", ".", "--create", "--content-file", "p/v1..v2", "new").status, 0)

    def test_a_dotdot_component_gets_no_repair_that_would_be_refused(self):
        r = self.call("peek", "p/../v1..v2")
        err = json.loads(r.stdout)["error"]
        self.assertEqual((r.status, err["rule"], err["repair"]), (2, "path.dotdot", None), r)

    def test_every_root_with_two_dots_together_is_refused(self):
        more = {"archive": ["--op", "list", "plain"], "run": ["--", "true"]}
        for tool in EVERY:
            with self.subTest(tool=tool):
                args = more.get(tool) or [a.replace("X", "plain") for a in WITH_PATH[tool]]
                self.refused(self.call(tool, "--root", "x..y", *args), "without --root")


if __name__ == "__main__":
    unittest.main()
