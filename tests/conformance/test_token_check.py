"""`token --op check` (docs/token.md section 8): cancho-os's judge, judged from outside.

Python is the oracle and shares nothing with the tool: each board's `LOG.TXT` is chained here with `hashlib`, as
cancho-os chains it (its docs/permissions.md), and each token in `LENT.TXT` is signed here with `cryptography`, as
cancho-os's `tests/lent_gen.py` signs them. Each case's answer is written by hand beside it:

* two boards whose lent keys wrote what their tokens lend: every link holds, and the links are the ones section 8.3 names;
* a block changed after it was signed, in a record that names it (a board that lied): the signature fails there;
* a block wider than the one before, signed: the signature holds and the width does not;
* a line whose key is not the token's holder; a token LENT.TXT does not hold; a line changed after it was chained;
* a file that is not what its line says, and one that is not there; a token for another board; a first block not
  signed by --owner;
* bad arguments, a LENT.TXT line that is not a token, and a board whose LOG.TXT is not there, each a tag;
* every answer validates against schemas/token.v1.json.
"""

import hashlib
import os
import pathlib
import shutil
import struct
import tempfile
import unittest

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from harness import run, validate  # noqa: E402

HOUR = 3600 * 1000
WHEN = 1795819212000
P4 = "key:00112233aabbccdd"
P5 = "key:8899aabbccddeeff"
READ, WRITE, CREATE = 16, 17, 20


def u16(n): return struct.pack(">H", n)
def u32(n): return struct.pack(">I", n)
def u64(n): return struct.pack(">Q", n)
def b16(b): return u16(len(b)) + b


class Key:
    def __init__(self, name):
        self.sk = Ed25519PrivateKey.from_private_bytes(hashlib.sha256(b"token check test: " + name.encode()).digest())
        self.public = self.sk.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)

    def name(self):
        wire = u32(11) + b"ssh-ed25519" + u32(32) + self.public
        return "key:" + hashlib.sha256(wire).hexdigest()[:16]


OWNER, A5, A4, STRANGER = Key("owner"), Key("a5"), Key("a4"), Key("stranger")


def payload(effects, scope=b"*", expiry=WHEN):
    effects = sorted(effects)
    return bytes(32) + b16(scope) + u32(len(effects)) + b"".join(bytes([k]) + b16(t) for k, t in effects) + u64(expiry)


def chain(root, *links):
    """links: (payload, next key); block 0 signed by `root`, each next by the key the one before named."""
    out, signer = [], root
    for pl, nxt in links:
        out.append(pl + nxt.public + signer.sk.sign(b"cancho-db/token-block/v1\0" + pl + nxt.public))
        signer = nxt
    return u32(len(out)) + b"".join(out)


def id16(tk):
    return hashlib.sha256(b"cancho-db/token/v1\0" + tk).hexdigest()[:16]


class Record:
    """LOG.TXT as cancho-os writes it: each line its number, its fields and the SHA-256 of the chain."""

    def __init__(self):
        self.lines, self.prev = [], "0" * 64

    def add(self, who, role, action, name, written=b"", token=None, skip=0):
        n = len(self.lines) + 1 + skip
        sha = hashlib.sha256(written).hexdigest() if written else "-"
        size = str(len(written)) if written else "-"
        body = f"{n} {1000 + n} {who} {role} {action} {name} - - {size} {sha} -"
        if token is not None:
            body = body[:-2] + f" agent:{n} token:{id16(token)}"
        chained = hashlib.sha256((self.prev + body + " ").encode("latin-1")).hexdigest()
        self.prev = chained
        self.lines.append(body + " " + chained)

    def text(self):
        return "".join(l + "\n" for l in self.lines)


T5 = chain(OWNER, (payload([(READ, b"WORK/*"), (CREATE, b"WORK/OUT/*")]), A5))
T4 = chain(OWNER, (payload([(READ, b"WORK/*"), (CREATE, b"WORK/OUT/*")]), A5),
           (payload([(READ, b"WORK/IN/*"), (READ, b"WORK/OUT/A4/*"), (CREATE, b"WORK/OUT/A4/*")], scope=P4.encode(), expiry=WHEN - HOUR), A4))
RESULT = b"the note asks for what was not lent\n"
SUMMARY = b"from the Pi 4: the note asks for what was not lent\n"


class CheckTest(unittest.TestCase):
    def setUp(self):
        self.dir = pathlib.Path(tempfile.mkdtemp(prefix="token-check-"))

    def tearDown(self):
        shutil.rmtree(self.dir)

    def board(self, name, record, tokens, files):
        d = self.dir / name
        d.mkdir()
        (d / "LOG.TXT").write_text(record.text(), encoding="latin-1")
        (d / "LENT.TXT").write_text("".join(t.hex() + "\n" for t in tokens))
        for path, data in files.items():
            (d / path).parent.mkdir(parents=True, exist_ok=True)
            (d / path).write_bytes(data)
        return str(d)

    def two_boards(self, t4=T4, a4_written=RESULT, a4_file=RESULT, who=None, p4_tokens=None):
        r4 = Record()
        r4.add(OWNER.name(), "owner", "lend", "LENT.TXT", written=T5.hex().encode())
        r4.add(A4.name(), "agent", "read", "WORK/IN/NOTE.TXT", token=t4)
        r4.add(who or A4.name(), "agent", "write", "WORK/OUT/A4/RESULT.TXT", written=a4_written, token=t4)
        r4.add(A4.name(), "agent", "refused-read", "BOOT.TXT", token=t4)
        r5 = Record()
        r5.add(OWNER.name(), "owner", "lend", "LENT.TXT", written=T5.hex().encode())
        r5.add(A5.name(), "agent", "write", "WORK/OUT/SUMMARY.TXT", written=SUMMARY, token=T5)
        p4 = self.board("p4", r4, p4_tokens if p4_tokens is not None else [T5, t4], {"WORK/OUT/A4/RESULT.TXT": a4_file})
        p5 = self.board("p5", r5, [T5], {"WORK/OUT/SUMMARY.TXT": SUMMARY})
        return [f"{P5}:{p5}", f"{P4}:{p4}"], r4

    def check(self, *boards, owner=OWNER):
        r = run("token", "--op", "check", "--owner", owner.public.hex(), *boards)
        self.assertEqual(validate(r), [], r)
        return r

    def links(self, r):
        return [l for l in r.lines() if l["type"] == "link"]

    def failing(self, r):
        self.assertEqual(r.status, 8, r)
        self.assertEqual(r.first_rule(), "token.fails", r)
        return [l for l in self.links(r) if not l["holds"]]

    # ---- what holds

    def test_two_boards_whose_keys_did_what_was_lent_hold_link_by_link(self):
        boards, _ = self.two_boards()
        r = self.check(*boards)
        self.assertEqual(r.status, 0, r)
        got = [(l["board"], l["claim"]) + ((l["block"],) if l["claim"] == "block" else ()) for l in self.links(r)]
        self.assertEqual(got, [
            (P5, "record"), (P5, "line"), (P5, "root"), (P5, "block", 0), (P5, "file"),
            (P4, "record"), (P4, "line"), (P4, "root"), (P4, "block", 0), (P4, "block", 1), (P4, "file"),
        ])
        self.assertTrue(all(l["holds"] for l in self.links(r)), r)
        line = [l for l in self.links(r) if l["claim"] == "line" and l["board"] == P4][0]
        self.assertEqual((line["line"], line["key"], line["action"], line["path"], line["token"]),
                         (3, A4.name(), "write", "WORK/OUT/A4/RESULT.TXT", id16(T4)))
        blocks = [l for l in self.links(r) if l["claim"] == "block" and l["board"] == P4]
        self.assertEqual([b["key"] for b in blocks], [OWNER.name(), A5.name()])
        self.assertEqual(r.lines()[-1]["links"], 11)

    # ---- what does not

    def test_a_block_changed_after_it_was_signed_fails_at_its_signature(self):
        # A4's block says write: where A5 signed create: (the same length); the record names the changed token, as a
        # board that lied would
        changed = T4.replace(bytes([CREATE]) + b16(b"WORK/OUT/A4/*"), bytes([WRITE]) + b16(b"WORK/OUT/A4/*"))
        self.assertNotEqual(changed, T4)
        boards, _ = self.two_boards(t4=changed)
        bad = self.failing(self.check(*boards))
        # the line too: as it now reads, A4's block lends write: and not the create: the owner's block lends
        self.assertEqual([(l["claim"], l.get("block")) for l in bad], [("line", None), ("block", 1)])
        self.assertIn("signature", bad[1]["why"])

    def test_the_owners_block_changed_fails_at_the_root(self):
        changed = T4.replace(bytes([CREATE]) + b16(b"WORK/OUT/*"), bytes([WRITE]) + b16(b"WORK/OUT/*"))
        boards, _ = self.two_boards(t4=changed)
        bad = self.failing(self.check(*boards))
        self.assertEqual([(l["claim"], l.get("block")) for l in bad], [("line", None), ("root", None), ("block", 0), ("block", 1)])
        self.assertIn("not judged", bad[2]["why"])

    def test_a_block_wider_than_the_one_before_fails_though_signed(self):
        wide = chain(OWNER, (payload([(READ, b"WORK/*"), (CREATE, b"WORK/OUT/*")]), A5),
                     (payload([(READ, b"WORK/IN/*"), (WRITE, b"WORK/*")], scope=P4.encode()), A4))
        boards, _ = self.two_boards(t4=wide)
        bad = self.failing(self.check(*boards))
        claims = [(l["claim"], l.get("block")) for l in bad]
        self.assertIn(("block", 1), claims)
        block = [l for l in bad if l["claim"] == "block"][0]
        self.assertIn("17:WORK/*", block["why"])

    def test_a_line_whose_key_is_not_the_tokens_holder_fails(self):
        boards, _ = self.two_boards(who=A5.name())
        bad = self.failing(self.check(*boards))
        self.assertEqual([l["claim"] for l in bad], ["line"])
        self.assertIn("lent to", bad[0]["why"])

    def test_a_token_lent_txt_does_not_hold_fails(self):
        boards, _ = self.two_boards(p4_tokens=[T5])
        bad = self.failing(self.check(*boards))
        self.assertEqual([l["claim"] for l in bad], ["line"])
        self.assertIn("LENT.TXT holds no token", bad[0]["why"])

    def test_a_record_line_changed_after_it_was_chained_fails_from_that_line(self):
        boards, r4 = self.two_boards()
        log = pathlib.Path(boards[1].split(":", 2)[2]) / "LOG.TXT"
        lines = log.read_text(encoding="latin-1").split("\n")
        lines[3] = lines[3].replace(" refused-read BOOT.TXT ", " read BOOT.TXT ")
        log.write_text("\n".join(lines), encoding="latin-1")
        bad = self.failing(self.check(*boards))
        self.assertEqual([(l["board"], l["claim"], l.get("line")) for l in bad], [(P4, "record", 4)])

    def test_a_record_cut_short_fails_at_its_last_line(self):
        boards, _ = self.two_boards()
        log = pathlib.Path(boards[1].split(":", 2)[2]) / "LOG.TXT"
        log.write_bytes(log.read_bytes()[:-1])
        bad = self.failing(self.check(*boards))
        self.assertEqual([(l["board"], l["claim"], l.get("line")) for l in bad], [(P4, "record", 4)])

    def test_a_third_block_wider_than_the_second_fails_though_within_the_first(self):
        t3 = chain(OWNER, (payload([(READ, b"WORK/*"), (CREATE, b"WORK/OUT/*")]), A5),
                   (payload([(CREATE, b"WORK/OUT/A4/*")]), A4),
                   (payload([(CREATE, b"WORK/OUT/*")]), STRANGER))
        r4 = Record()
        r4.add(STRANGER.name(), "agent", "write", "WORK/OUT/A4/X.TXT", written=RESULT, token=t3)
        p4 = self.board("p4", r4, [t3], {"WORK/OUT/A4/X.TXT": RESULT})
        bad = self.failing(self.check(f"{P4}:{p4}"))
        self.assertEqual([(l["claim"], l.get("block")) for l in bad], [("block", 2)])
        self.assertIn("20:WORK/OUT/*", bad[0]["why"])

    def test_a_line_numbered_out_of_turn_fails_though_chained(self):
        # the chain has no key: whoever drops a line can chain the rest again, but not keep the numbers in turn
        r5 = Record()
        r5.add(OWNER.name(), "owner", "lend", "LENT.TXT", written=T5.hex().encode())
        r5.add(A5.name(), "agent", "write", "WORK/OUT/SUMMARY.TXT", written=SUMMARY, token=T5, skip=1)
        p5 = self.board("p5", r5, [T5], {"WORK/OUT/SUMMARY.TXT": SUMMARY})
        bad = self.failing(self.check(f"{P5}:{p5}"))
        self.assertEqual([(l["claim"], l.get("line")) for l in bad], [("record", 2)])

    def test_a_file_that_is_not_what_its_line_says_fails(self):
        boards, _ = self.two_boards(a4_file=b"something else\n")
        bad = self.failing(self.check(*boards))
        self.assertEqual([(l["claim"], l["path"]) for l in bad], [("file", "WORK/OUT/A4/RESULT.TXT")])

    def test_a_file_not_in_the_boards_copy_fails(self):
        boards, _ = self.two_boards()
        os.remove(pathlib.Path(boards[0].split(":", 2)[2]) / "WORK/OUT/SUMMARY.TXT")
        bad = self.failing(self.check(*boards))
        self.assertEqual([(l["board"], l["claim"]) for l in bad], [(P5, "file")])
        self.assertIn("not in the board's copy", bad[0]["why"])

    def test_a_name_that_climbs_out_of_the_copy_is_not_opened(self):
        # `WORK/OUT/*` matches it as a pattern, so the line holds; the judge does not open what is outside the copy
        r5 = Record()
        r5.add(A5.name(), "agent", "write", "WORK/OUT/../../../ESCAPE.TXT", written=SUMMARY, token=T5)
        p5 = self.board("p5", r5, [T5], {})
        (self.dir / "ESCAPE.TXT").write_bytes(SUMMARY)
        bad = self.failing(self.check(f"{P5}:{p5}"))
        self.assertEqual([l["claim"] for l in bad], ["file"])
        self.assertIn("outside", bad[0]["why"])

    def test_a_token_for_another_board_fails_at_its_block(self):
        boards, _ = self.two_boards()
        # the Pi 4's copy judged as if it were the Pi 5's: A4's block is scoped to the Pi 4
        bad = self.failing(self.check(P5 + ":" + boards[1].split(":", 2)[2]))
        self.assertEqual([(l["claim"], l.get("block")) for l in bad], [("block", 1)])
        self.assertIn("scope", bad[0]["why"])

    def test_a_first_block_not_signed_by_the_owner_fails_at_the_root(self):
        boards, _ = self.two_boards()
        bad = self.failing(self.check(*boards, owner=STRANGER))
        self.assertEqual({l["claim"] for l in bad}, {"root", "block"})
        self.assertEqual(len([l for l in bad if l["claim"] == "root"]), 2)

    # ---- refusals

    def test_bad_arguments_are_refused(self):
        boards, _ = self.two_boards()
        r = run("token", "--op", "check", *boards)
        self.assertEqual((r.status, r.first_rule()), (2, "args.required-flag"), r)
        r = run("token", "--op", "check", "--owner", OWNER.public.hex(), "pi4:" + boards[1].split(":", 2)[2])
        self.assertEqual((r.status, r.first_rule()), (2, "args.bad-value"), r)
        r = run("token", "--op", "check", "--owner", OWNER.public.hex(), "--until", "none", *boards)
        self.assertEqual((r.status, r.first_rule()), (2, "args.unexpected-value"), r)
        r = run("token", "--op", "check", "--owner", "not a key", *boards)
        self.assertEqual((r.status, r.first_rule()), (2, "args.bad-value"), r)
        r = run("token", "--op", "check", "--owner", OWNER.public.hex())
        self.assertEqual((r.status, r.first_rule()), (2, "args.missing-operand"), r)
        r = run("token", "--op", "append", "--owner", OWNER.public.hex(), "--to", A5.public.hex(), "--until", "none", "--seed-in", "16:X")
        self.assertEqual((r.status, r.first_rule()), (2, "args.unexpected-value"), r)
        for got in (r,):
            self.assertEqual(validate(got), [], got)

    def test_a_lent_txt_line_that_is_not_a_token_is_said(self):
        boards, _ = self.two_boards()
        lent = pathlib.Path(boards[1].split(":", 2)[2]) / "LENT.TXT"
        lent.write_text(lent.read_text() + "00ff\n")
        r = self.check(*boards)
        self.assertEqual((r.status, r.first_rule()), (8, "token.malformed"), r)

    def test_a_board_whose_record_is_not_there_is_refused(self):
        boards, _ = self.two_boards()
        os.remove(pathlib.Path(boards[1].split(":", 2)[2]) / "LOG.TXT")
        r = self.check(*boards)
        self.assertEqual((r.status, r.first_rule()), (3, "io.not-found"), r)


if __name__ == "__main__":
    unittest.main()
