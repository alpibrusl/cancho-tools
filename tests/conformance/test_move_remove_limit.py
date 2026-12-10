"""`move --remove` names the limit it has, not the one of a plain move (cancho-tools#100).

A removal renames the file to its tombstone, `.NAME.removed-HASH8`, 18 bytes longer than the name, and the tombstone is
locked as well. So `--remove` takes names of up to 225 bytes, and a name of 226 to 243 bytes is refused. The refusal used to
say the name was too long to lock and that move takes names of up to 243 bytes, which is true of a plain move and false of
the name refused. It must name the tombstone as the cause and give the length --remove accepts.
"""

import hashlib
import os
import shutil
import tempfile
import unittest

from harness import run


class MoveRemoveLimit(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="move-remove-")
        self.root = os.path.join(self.dir, "root")
        os.makedirs(self.root)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def make(self, n):
        name = "r" * n
        data = b"old draft\n"
        with open(os.path.join(self.root, name), "wb") as f:
            f.write(data)
        return name, hashlib.sha256(data).hexdigest()

    def test_a_name_of_226_bytes_is_refused_and_the_refusal_names_the_tombstone(self):
        name, digest = self.make(226)
        r = run("move", "--root", self.root, "--remove", "--if-sha256", digest, name)
        self.assertEqual(r.status, 2, r)
        err = r.doc()["error"]
        self.assertEqual(err["rule"], "path.too-long", r)
        self.assertIn("tombstone", err["message"], r)
        self.assertIn("225", err["message"], r)

    def test_a_name_of_225_bytes_is_removed(self):
        name, digest = self.make(225)
        r = run("move", "--root", self.root, "--remove", "--if-sha256", digest, name)
        self.assertEqual(r.status, 0, r)
        self.assertTrue(r.doc()["data"]["changed"], r)


if __name__ == "__main__":
    unittest.main()
