"""`skill` describes `--format text` only for a tool that has a `format` flag.

`archive` has no `format` flag, so its skill must not mention `--format` at all. `list` has one, and its skill keeps the sentence about `--format text`.
"""

import unittest

from harness import run

# The skill writes this sentence with the flag in backticks, so the test looks for that form.
SENTENCE = "`--format text` is for a person and is lossy; do not parse it."


def text_of(result):
    out = result.stdout
    if isinstance(out, bytes):
        out = out.decode("utf-8")
    return out


class SkillFormat(unittest.TestCase):
    def test_archive_skill_does_not_mention_format(self):
        r = run("archive", "skill")
        self.assertEqual(r.status, 0)
        self.assertNotIn("--format", text_of(r))

    def test_list_skill_keeps_the_format_sentence(self):
        r = run("list", "skill")
        self.assertEqual(r.status, 0)
        self.assertIn(SENTENCE, text_of(r))


if __name__ == "__main__":
    unittest.main()
