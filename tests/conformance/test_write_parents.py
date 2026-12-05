"""`write --create --parents` makes the directories above the file, and nothing else does (cancho-tools#79).

An agent that holds only these tools cannot make a directory, so a file under one nobody made was a refusal
with no step after it. The gates:

* without `--parents` a missing directory is still refused (`io.not-found`), nothing is made, and the refusal
  names the flag;
* with it the directories are made beneath the root, the file is written, and a second call is the idempotent
  answer;
* `--dry-run` makes nothing and plans the create;
* a file or a link where a directory is needed is refused, and nothing is made past the root through the link;
* `--parents` is for `--create` only;
* every answer is valid against `write.v1`, which is unchanged.
"""

import os
import unittest

from harness import Fixture, run, validate


class Parents(unittest.TestCase):
    def setUp(self):
        self.fx = Fixture()
        self.addCleanup(self.fx.cleanup)

    def write(self, *args, stdin=b"new\n"):
        r = run("write", "--root", self.fx.root, *args, stdin=stdin, cwd=self.fx.dir)
        self.assertEqual(validate(r), [], r)
        return r

    def test_without_the_flag_a_missing_directory_is_refused_and_the_refusal_names_the_flag(self):
        r = self.write("--create", "--stdin", "new/dir/f.txt")
        self.assertEqual(r.first_rule(), "io.not-found", r)
        self.assertIn("--parents", r.errors()[0]["hint"])
        self.assertFalse((self.fx.root / "new").exists())

    def test_with_the_flag_the_directories_are_made_and_the_file_written(self):
        r = self.write("--create", "--parents", "--stdin", "new/dir/f.txt")
        self.assertEqual(r.status, 0, r)
        d = r.doc()["data"]
        self.assertTrue(d["changed"] and d["created"])
        self.assertTrue((self.fx.root / "new" / "dir").is_dir())
        self.assertEqual((self.fx.root / "new" / "dir" / "f.txt").read_bytes(), b"new\n")
        again = self.write("--create", "--parents", "--stdin", "new/dir/f.txt")
        self.assertEqual(again.status, 0, again)
        self.assertFalse(again.doc()["data"]["changed"])

    def test_a_directory_that_is_there_is_used_as_it_is(self):
        r = self.write("--create", "--parents", "--stdin", "sub/deeper/f.txt")
        self.assertEqual(r.status, 0, r)
        self.assertEqual((self.fx.root / "sub" / "inner.txt").read_bytes(), b"inner gamma\n")
        self.assertTrue((self.fx.root / "sub" / "deeper" / "f.txt").is_file())

    def test_a_file_at_the_top_needs_no_directory(self):
        r = self.write("--create", "--parents", "--stdin", "top.txt")
        self.assertEqual(r.status, 0, r)

    def test_a_dry_run_makes_nothing_and_plans_the_create(self):
        r = self.write("--create", "--parents", "--dry-run", "--stdin", "new/dir/f.txt")
        self.assertEqual(r.status, 9, r)
        actions = r.doc()["planned_actions"]
        self.assertEqual([a["op"] for a in actions], ["create"])
        self.assertEqual(actions[0]["diff"][0]["added"], ["new\n"])
        self.assertFalse((self.fx.root / "new").exists())

    def test_a_file_where_a_directory_is_needed_is_refused(self):
        r = self.write("--create", "--parents", "--stdin", "plain.txt/under/f.txt")
        self.assertEqual(r.first_rule(), "io.not-a-directory", r)
        self.assertEqual((self.fx.root / "plain.txt").read_bytes(), b"alpha\nbeta gamma\nGAMMA delta\nepsilon\n")

    def test_no_directory_is_made_through_a_link_that_leaves_the_root(self):
        r = self.write("--create", "--parents", "--stdin", "dirlink/made/f.txt")
        self.assertNotEqual(r.status, 0, r)
        self.assertEqual(sorted(os.listdir(self.fx.dir / "outside")), ["secret.txt"])

    def test_the_flag_is_for_create_only(self):
        r = self.write("--parents", "--if-sha256", "0" * 64, "--stdin", "new/dir/f.txt")
        self.assertEqual(r.first_rule(), "args.conflict", r)
        self.assertFalse((self.fx.root / "new").exists())

    def test_a_path_that_leaves_the_root_is_refused_before_anything_is_made(self):
        r = self.write("--create", "--parents", "--stdin", "../escaped/f.txt")
        self.assertEqual(r.first_rule(), "path.dotdot", r)
        self.assertFalse((self.fx.dir / "escaped").exists())


if __name__ == "__main__":
    unittest.main()
