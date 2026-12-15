"""`token --op append` refuses a token longer than 16,384 bytes (issue 130, first slice).

A token over the ceiling that --on enforces must not be printed, because the tool would make tokens its own --on refuses.
Judged from outside, by running the built binary. Keys are fixed hex (no cryptography needed); the seed is 32 bytes of 0x11.
"""

import json
import unittest

from harness import run

KEY = "22" * 32
SEED = "11" * 32


def append(scope):
    return run("token", "--op", "append", "--to", KEY, "--until", "none", "--seed-in",
               "--scope", scope, "16:WORK/*", stdin=SEED.encode())


class TokenLong(unittest.TestCase):
    def test_a_token_over_16384_bytes_is_refused_and_not_printed(self):
        r = append("s" * 20000)
        lines = [json.loads(l) for l in r.stdout.decode("utf-8").splitlines()]
        self.assertEqual([l for l in lines if l.get("type") == "token"], [], r)
        errs = [l for l in lines if l.get("type") == "error"]
        self.assertEqual(len(errs), 1, r)
        self.assertEqual(errs[0]["error"]["rule"], "limit.input-too-large", r)
        self.assertNotEqual(r.status, 0, r)

    def test_an_ordinary_token_is_still_printed(self):
        r = append("s" * 100)
        self.assertEqual(r.status, 0, r)
        types = [json.loads(l).get("type") for l in r.stdout.decode("utf-8").splitlines()]
        self.assertIn("token", types, r)


if __name__ == "__main__":
    unittest.main()
