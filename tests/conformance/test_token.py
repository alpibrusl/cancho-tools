"""`token` (docs/token.md): a capability token one block longer, judged from outside.

Python's `cryptography` is the oracle, and shares nothing with the tool: for every token the tool makes, the test
computes the token it should be from the same inputs (Ed25519 is deterministic) and requires the same bytes, then
verifies each block's signature under the key the chain expects (cancho-token docs/spec.md section 1). Each refusal is
written by hand below, with its tag. Keys are made by `ssh-keygen`, as an agent's are.

* a first block, from a seed given as hex and as an OpenSSH key file, is the one Python signs;
* a second block, signed by the first one's next key, chains to the root;
* the effects are put in the spec's order whatever order they are given in;
* a wider block, a kind the block before lacks, the wrong key's seed, an encrypted key, an RSA key, a token that is
  not one, a repeated effect and a bad flag are each a tag, and nothing is printed but the refusal;
* no answer, error or standard error holds the seed, as hex or as the key file's base64;
* every answer validates against schemas/token.v1.json.
"""

import base64
import hashlib
import os
import pathlib
import shutil
import struct
import subprocess
import tempfile
import unittest

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from harness import run, validate  # noqa: E402

NONE = 2 ** 64 - 1
WHEN = 1795819212000


def u16(n): return struct.pack(">H", n)
def u32(n): return struct.pack(">I", n)
def u64(n): return struct.pack(">Q", n)
def b16(b): return u16(len(b)) + b


def payload(effects, principal=bytes(32), scope=b"*", expiry=NONE):
    effects = sorted(effects)
    return principal + b16(scope) + u32(len(effects)) + b"".join(bytes([k]) + b16(t) for k, t in effects) + u64(expiry)


def block(pl, nxt, signer):
    return pl + nxt + signer.sign(b"cancho-db/token-block/v1\0" + pl + nxt)


def tid(blocks):
    return hashlib.sha256(b"cancho-db/token/v1\0" + u32(len(blocks)) + b"".join(blocks)).hexdigest()


class Key:
    """An Ed25519 key `ssh-keygen` wrote: its file, its `.pub` line, its seed and its public key."""

    def __init__(self, folder, name, passphrase="", comment=""):
        self.file = folder / name
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", passphrase, "-C", comment, "-f", str(self.file)], check=True)
        self.text = self.file.read_bytes()
        self.line = (folder / (name + ".pub")).read_text().strip()
        self.public = base64.b64decode(self.line.split()[1])[-32:]
        if passphrase == "":
            sk = serialization.load_ssh_private_key(self.text, password=None)
            self.sk = sk
            self.seed = sk.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw,
                                         serialization.NoEncryption())


def effects_of(words):
    out = []
    for w in words:
        k, t = w.split(":", 1)
        out.append((int(k), t.encode()))
    return out


def chain_holds(tk, root):
    """Every block's signature under the key the chain expects, and nothing after the last: the spec, read again."""
    n = struct.unpack(">I", tk[:4])[0]
    at, key = 4, root
    for _ in range(n):
        p = at + 32
        p += 2 + struct.unpack(">H", tk[p:p + 2])[0]
        ne = struct.unpack(">I", tk[p:p + 4])[0]
        p += 4
        for _ in range(ne):
            p += 3 + struct.unpack(">H", tk[p + 1:p + 3])[0]
        pe = p + 8
        Ed25519PublicKey.from_public_bytes(key).verify(tk[pe + 32:pe + 96], b"cancho-db/token-block/v1\0" + tk[at:pe + 32])
        key = tk[pe:pe + 32]
        at = pe + 96
    return at == len(tk)


class TokenTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = pathlib.Path(tempfile.mkdtemp(prefix="token-test-"))
        cls.root = Key(cls.dir, "root")
        cls.a5 = Key(cls.dir, "a5")
        cls.a4 = Key(cls.dir, "a4")
        cls.locked = Key(cls.dir, "locked", passphrase="not empty")
        rsa = cls.dir / "rsa"
        subprocess.run(["ssh-keygen", "-q", "-t", "rsa", "-b", "2048", "-N", "", "-C", "", "-f", str(rsa)], check=True)
        cls.rsa = rsa.read_bytes()
        cls.lend = ["16:WORK/*", "20:WORK/OUT/*"]
        cls.first = block(payload(effects_of(cls.lend), expiry=WHEN), cls.a5.public, cls.root.sk)
        cls.first_hex = (u32(1) + cls.first).hex()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir)

    def token(self, *args, stdin=b""):
        r = run("token", "--op", "append", *args, stdin=stdin)
        self.assertEqual(validate(r), [], r)
        for secret in self.secrets():
            self.assertNotIn(secret, r.stdout + r.stderr, "the seed was printed: %r" % (r,))
        return r

    def secrets(self):
        out = []
        for k in (self.root, self.a5, self.a4):
            out.append(k.seed.hex().encode())
            out.append(base64.b64encode(k.seed))
            body = b"".join(l for l in k.text.splitlines() if not l.startswith(b"-----"))
            out.append(body[40:80])
        return out

    def made(self, r):
        self.assertEqual(r.status, 0, r)
        lines = r.lines()
        self.assertEqual([l["type"] for l in lines], ["token", "end"], r)
        return lines[0]

    def refused(self, r, rule):
        self.assertEqual(r.status, 8 if not rule.startswith("args.") else 2, r)
        self.assertEqual(r.first_rule(), rule, r)
        self.assertNotIn("token", [l["type"] for l in r.lines()], r)

    # ---- tokens that are made

    def test_a_first_block_from_a_key_file_is_the_one_python_signs(self):
        r = self.token("--to", self.a5.line, "--until", WHEN, "--seed-in", *self.lend, stdin=self.root.text)
        got = self.made(r)
        self.assertEqual(got["token"], self.first_hex)
        self.assertEqual(got["blocks"], 1)
        self.assertEqual(got["id"], tid([self.first]))
        self.assertEqual(got["next_key"], self.a5.public.hex())
        self.assertTrue(chain_holds(bytes.fromhex(got["token"]), self.root.public))

    def test_a_seed_as_hex_and_a_key_as_hex_make_the_same_token(self):
        for stdin in (self.root.seed.hex().encode(), self.root.seed.hex().encode() + b"\n",
                      self.root.seed.hex().encode() + b"\r\n"):
            r = self.token("--to", self.a5.public.hex(), "--until", WHEN, "--seed-in", *self.lend, stdin=stdin)
            self.assertEqual(self.made(r)["token"], self.first_hex)

    def test_the_effects_are_put_in_order(self):
        r = self.token("--to", self.a5.line, "--until", WHEN, "--seed-in", *reversed(self.lend), stdin=self.root.text)
        self.assertEqual(self.made(r)["token"], self.first_hex)

    def test_a_second_block_by_the_first_blocks_key_chains_to_the_root(self):
        r = self.token("--on", self.first_hex, "--to", self.a4.line, "--scope", "pi4", "--until", WHEN - 3600000,
                       "--seed-in", "16:WORK/IN/*", stdin=self.a5.text)
        got = self.made(r)
        second = block(payload([(16, b"WORK/IN/*")], scope=b"pi4", expiry=WHEN - 3600000), self.a4.public, self.a5.sk)
        self.assertEqual(got["token"], (u32(2) + self.first + second).hex())
        self.assertEqual(got["blocks"], 2)
        self.assertEqual(got["id"], tid([self.first, second]))
        self.assertTrue(chain_holds(bytes.fromhex(got["token"]), self.root.public))

    def test_a_prefix_goes_before_what_it_prefixes(self):
        words = ["16:WORK/IN/*", "16:WORK/IN/", "16:WORK/"]
        r = self.token("--on", self.first_hex, "--to", self.a4.line, "--until", "none", "--seed-in", *words,
                       stdin=self.a5.text)
        second = block(payload(effects_of(words)), self.a4.public, self.a5.sk)
        self.assertEqual(self.made(r)["token"], (u32(2) + self.first + second).hex())

    def test_a_principal_and_no_expiry(self):
        r = self.token("--to", self.a5.line, "--principal", self.a4.line, "--until", "none", "--seed-in", "0:x",
                       stdin=self.root.text)
        want = block(payload([(0, b"x")], principal=self.a4.public), self.a5.public, self.root.sk)
        self.assertEqual(self.made(r)["token"], (u32(1) + want).hex())

    def test_as_wide_and_narrower_are_made(self):
        for words in (["16:WORK/*"], ["16:WORK/IN/*", "20:WORK/OUT/A"], ["16:WORK/"]):
            r = self.token("--on", self.first_hex, "--to", self.a4.line, "--until", "none", "--seed-in", *words,
                           stdin=self.a5.text)
            self.assertTrue(chain_holds(bytes.fromhex(self.made(r)["token"]), self.root.public), words)

    # ---- refusals, each written by hand

    def test_a_wider_block_is_refused_and_named(self):
        cases = [(["17:WORK/*"], "17:WORK/*"),                    # a kind the block before lacks
                 (["16:*"], "16:*"),                              # a wider target
                 (["16:WORK"], "16:WORK"),                        # WORK is not under WORK/*
                 (["16:WORK/IN/*", "20:DOCS/*"], "20:DOCS/*")]    # one of two
        for words, named in cases:
            r = self.token("--on", self.first_hex, "--to", self.a4.line, "--until", "none", "--seed-in", *words,
                           stdin=self.a5.text)
            self.refused(r, "token.wider")
            self.assertEqual(r.errors()[0]["detail"]["effect"], named, words)

    def test_the_seed_of_another_key_is_refused(self):
        for k in (self.root, self.a4):
            r = self.token("--on", self.first_hex, "--to", self.a4.line, "--until", "none", "--seed-in", "16:WORK/*",
                           stdin=k.text)
            self.refused(r, "token.not-last-key")
            self.assertEqual(r.errors()[0]["detail"]["key"], self.a5.public.hex())

    def test_a_seed_that_is_not_one_is_refused(self):
        for stdin, said in ((self.locked.text, "encrypted"), (self.rsa, "not ssh-ed25519"), (b"", "unreadable"),
                            (b"0" * 63, "unreadable"), (b"G" * 64, "unreadable"), (self.root.text[:200], "unreadable"),
                            (self.root.seed.hex().upper().encode(), "unreadable")):
            r = self.token("--to", self.a5.line, "--until", "none", "--seed-in", "16:x", stdin=stdin)
            self.refused(r, "key.unreadable")
            self.assertEqual(r.errors()[0]["detail"]["input"], said)

    def test_key_files_with_comments_of_every_length(self):
        # the comment's length moves the base64's padding through none, one and two `=`
        for c in range(1, 7):
            k = Key(self.dir, "commented%d" % c, comment="c" * c)
            r = self.token("--to", k.line, "--until", WHEN, "--seed-in", *self.lend, stdin=k.text)
            want = block(payload(effects_of(self.lend), expiry=WHEN), k.public, k.sk)
            self.assertEqual(self.made(r)["token"], (u32(1) + want).hex(), c)
            self.assertTrue(k.line.endswith(" " + "c" * c))

    def test_a_key_file_altered_or_cut_is_refused(self):
        lines = self.root.text.splitlines(keepends=True)
        body = base64.b64decode(b"".join(l.strip() for l in lines[1:-1]))
        def wrap(data):
            b = base64.b64encode(data)
            return lines[0] + b"".join(b[i:i + 70] + b"\n" for i in range(0, len(b), 70)) + lines[-1]
        at = body.rindex(self.root.public)            # the public key again, at the end of the private section's 64 bytes
        changed = bytearray(body)
        changed[at] ^= 1
        first = body.index(self.root.public)          # the public key blob, before the private section
        other = bytearray(body)
        other[first] ^= 1
        for stdin in (wrap(bytes(changed)), wrap(bytes(other)), wrap(body + b"\0\0\0"), b"".join(lines[:-1]),
                      wrap(body[:-1])):
            r = self.token("--to", self.a5.line, "--until", "none", "--seed-in", "16:x", stdin=stdin)
            self.refused(r, "key.unreadable")
        r = self.token("--to", self.a5.line, "--until", WHEN, "--seed-in", *self.lend, stdin=wrap(body))
        self.assertEqual(self.made(r)["token"], self.first_hex)

    def test_a_key_that_says_ed25519_and_is_not_is_refused(self):
        def line(blob):
            return "ssh-ed25519 " + base64.b64encode(blob).decode()
        for blob in (b16(b"") + b"", struct.pack(">I", 7) + b"ssh-rsa" + struct.pack(">I", 32) + bytes(32),
                     struct.pack(">I", 11) + b"ssh-ed25519" + struct.pack(">I", 31) + bytes(31),
                     struct.pack(">I", 11) + b"ssh-ed25519" + struct.pack(">I", 32) + bytes(33)):
            r = self.token("--to", line(blob), "--until", "none", "--seed-in", "16:x", stdin=self.root.text)
            self.refused(r, "args.bad-value")

    def test_too_much_input_is_refused(self):
        r = self.token("--to", self.a5.line, "--until", "none", "--seed-in", "16:x", stdin=b"0" * 9000)
        self.refused(r, "limit.input-too-large")

    def test_a_token_that_is_not_one_is_refused(self):
        for on in (self.first_hex + "00", self.first_hex[:-2], "zz", self.first_hex.upper(), "00000000",
                   "00000003" + self.first_hex[8:]):
            r = self.token("--on", on, "--to", self.a4.line, "--until", "none", "--seed-in", "16:WORK/*",
                           stdin=self.a5.text)
            self.refused(r, "token.malformed")

    def test_a_token_that_is_not_one_is_refused_before_the_seed_is_read(self):
        r = self.token("--on", self.first_hex + "00", "--to", self.a4.line, "--until", "none", "--seed-in", "16:WORK/*",
                       stdin=b"not a seed")
        self.refused(r, "token.malformed")
        self.assertEqual(len(r.errors()), 1, r)

    def test_bad_arguments_are_refused_before_standard_input_is_read(self):
        cases = [(["--to", "abc", "--until", "none", "--seed-in", "16:x"], "args.bad-value"),
                 (["--to", "ssh-rsa AAAA", "--until", "none", "--seed-in", "16:x"], "args.bad-value"),
                 (["--to", self.a5.line, "--until", "soon", "--seed-in", "16:x"], "args.bad-value"),
                 (["--to", self.a5.line, "--until", "0123", "--seed-in", "16:x"], "args.bad-value"),
                 (["--to", self.a5.line, "--until", "none", "--seed-in", "256:x"], "args.bad-value"),
                 (["--to", self.a5.line, "--until", "none", "--seed-in", "016:x"], "args.bad-value"),
                 (["--to", self.a5.line, "--until", "none", "--seed-in", "x"], "args.bad-value"),
                 (["--to", self.a5.line, "--until", "none", "--seed-in", "16:x", "16:x"], "args.bad-value"),
                 (["--to", self.a5.line, "--until", "none", "16:x"], "args.required-flag"),
                 (["--to", self.a5.line, "--seed-in", "16:x"], "args.required-flag"),
                 (["--until", "none", "--seed-in", "16:x"], "args.required-flag"),
                 (["--to", self.a5.line, "--until", "none", "--seed-in"], "args.missing-operand")]
        for args, rule in cases:
            r = self.token(*args, stdin=self.root.text)
            self.refused(r, rule)

    def test_no_op_is_refused(self):
        r = run("token", "--to", self.a5.line, "--until", "none", "--seed-in", "16:x", stdin=self.root.text)
        self.assertEqual(validate(r), [], r)
        self.refused(r, "args.required-flag")


if __name__ == "__main__":
    unittest.main()
