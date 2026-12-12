"""`skill` mentions `--format text` only for a tool that has a `--format` flag (cancho-tools#131, slice 1).

token takes no `--format`, so its skill must not tell the reader about one; seek has it, and its skill keeps the sentence.
"""

import unittest

from harness import run


class SkillFormat(unittest.TestCase):
    def test_token_skill_does_not_mention_format(self):
        r = run("token", "skill")
        self.assertEqual(r.status, 0, r)
        self.assertNotIn(b"--format", r.stdout)

    def test_seek_skill_keeps_the_format_sentence(self):
        r = run("seek", "skill")
        self.assertEqual(r.status, 0, r)
        self.assertIn(b"--format text", r.stdout)


if __name__ == "__main__":
    unittest.main()
