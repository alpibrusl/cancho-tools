"""jsonq's depth cap is its own rule, limit.nesting-too-deep (exit 8), not parse.json.

A valid document nested deeper than the cap is refused with the tool's own tag; a genuine syntax error stays parse.json; the cap is declared by introspect.
"""

import unittest

from harness import introspect, run, validate


def nested(n):
    return b"[" * n + b"]" * n


class NestingDepth(unittest.TestCase):
    def test_too_deep_is_its_own_rule(self):
        r = run("jsonq", "--type", stdin=nested(129))
        self.assertEqual(r.status, 8, r)
        self.assertEqual(r.first_rule(), "limit.nesting-too-deep", r)
        self.assertFalse(r.doc()["ok"])
        self.assertNotIn("fix the document", r.errors()[0]["hint"])
        self.assertEqual(validate(r), [])

    def test_the_cap_itself_still_works(self):
        r = run("jsonq", "--type", stdin=nested(128))
        self.assertEqual(r.status, 0, r)
        self.assertEqual(r.doc()["data"]["kind"], "array", r)
        self.assertEqual(validate(r), [])

    def test_a_syntax_error_is_still_parse_json(self):
        r = run("jsonq", stdin=b"[1,]")
        self.assertEqual(r.status, 8, r)
        self.assertEqual(r.first_rule(), "parse.json", r)
        self.assertEqual(validate(r), [])

    def test_introspect_declares_the_cap(self):
        limits = {l["name"]: l for l in introspect("jsonq")["limits"]}
        self.assertIn("json-depth", limits)
        self.assertEqual(limits["json-depth"]["default"], 128)


if __name__ == "__main__":
    unittest.main()
