"""`archive`: a malformed pax record is refused as archive.bad-header (exit 8), in list and extract.

A well-formed record (13 path=abcd\n) still names its entry.
"""

import json
import unittest

from harness import Fixture, run


def header(name, size, flag):
    h = bytearray(512)
    h[0:len(name)] = name
    h[100:108] = b"0000644\x00"
    h[108:116] = b"0000000\x00"
    h[116:124] = b"0000000\x00"
    h[124:136] = b"%011o\x00" % size
    h[136:148] = b"00000000000\x00"
    h[148:156] = b" " * 8
    h[156:157] = flag
    h[257:263] = b"ustar\x00"
    h[263:265] = b"00"
    h[148:156] = b"%06o\x00 " % sum(h)
    return bytes(h)


def archive_bytes(pax_body):
    after = b"hello\n"
    out = header(b"PaxHeader", len(pax_body), b"x") + pax_body + bytes(-len(pax_body) % 512)
    out += header(b"f.txt", len(after), b"0") + after + bytes(-len(after) % 512)
    return out + bytes(1024)


def records(result):
    return [json.loads(l) for l in result.stdout.decode().splitlines() if l.strip()]


def rules(result):
    return [r["error"]["rule"] for r in records(result) if r.get("type") == "error"]


class ArchivePax(unittest.TestCase):
    def setUp(self):
        self.fx = Fixture()

    def tearDown(self):
        self.fx.cleanup()

    def go(self, args, pax):
        self.fx.path("m.tar").write_bytes(archive_bytes(pax))
        return run("archive", *args, "m.tar", cwd=self.fx.root)

    def test_malformed_pax_record_is_refused_by_list(self):
        r = self.go(["--op", "list"], b"12 path=abcd")
        self.assertEqual(r.status, 8, r.stdout[:300])
        self.assertEqual(rules(r), ["archive.bad-header"])
        self.assertNotIn("abc", [x.get("path") for x in records(r)])

    def test_malformed_pax_record_is_refused_by_extract(self):
        r = self.go(["--op", "extract", "--dry-run"], b"12 path=abcd")
        self.assertEqual(r.status, 8, r.stdout[:300])
        self.assertEqual(rules(r), ["archive.bad-header"])
        self.assertFalse(any(str(x.get("path", "")).endswith("abc") for x in records(r)))
        self.assertFalse((self.fx.root / "abc").exists())

    def test_pax_record_whose_length_runs_past_the_body_is_refused_by_extract(self):
        r = self.go(["--op", "extract", "--dry-run"], b"99 path=x\n")
        self.assertEqual(r.status, 8, r.stdout[:300])
        self.assertEqual(rules(r), ["archive.bad-header"])

    def test_pax_record_with_newline_still_names_entry(self):
        r = self.go(["--op", "list"], b"13 path=abcd\n")
        self.assertEqual(r.status, 0, r.stdout[:300])
        self.assertIn("abcd", [x.get("path") for x in records(r)])


if __name__ == "__main__":
    unittest.main()
