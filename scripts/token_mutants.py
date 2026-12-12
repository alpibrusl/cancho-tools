#!/usr/bin/env python3
"""Mutation check of `token` (docs/token.md section 7): each mutant is tools/token/token.cho or keys.cho with one
deliberate defect, rebuilt, and run against `test_token`. A mutant is killed when a test fails. The file is restored
after every mutant, whatever happens.

    python3 scripts/token_mutants.py [name-substring ...]

Run where the pinned compiler is (`cancho` on PATH, or CANCHO), with deps/cancho-token checked out (scripts/deps.sh)
and Python's `cryptography` and `jsonschema`. Exit status 1 if one survives.
"""
import os
import pathlib
import signal
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools" / "token" / "token.cho"
KEYS = ROOT / "tools" / "token" / "keys.cho"
COMPILER = os.environ.get("CANCHO", "cancho")

# (file, name, the text replaced, its replacement): each `old` occurs exactly once in its file.
MUTANTS = [
    # keys.cho: reading what the tool is given
    (KEYS, "uppercase hex is read as a seed", "    if c >= 'a' && c <= 'f' {\n        return c - 'a' + 10;\n    }\n    return 0 - 1;", "    if c >= 'a' && c <= 'f' {\n        return c - 'a' + 10;\n    }\n    if c >= 'A' && c <= 'F' {\n        return c - 'A' + 10;\n    }\n    return 0 - 1;"),
    (KEYS, "hex is written with uppercase digits", 'let digits = "0123456789abcdef";', 'let digits = "0123456789ABCDEF";'),
    (KEYS, "a base64 digit is read one off", "        return c - 'a' + 26;", "        return c - 'a' + 25;"),
    (KEYS, "base64's padding is ignored", "    let size = n / 4 * 3 - pad;", "    let size = n / 4 * 3;"),
    (KEYS, "a public key blob of any type", '    if e1 < 0 || !string_is(blob, 0, "ssh-ed25519") {', "    if e1 < 0 {"),
    (KEYS, "a .pub line's comment is read as base64", "    while end < len(text) && int_of(text[end]) != ' ' && int_of(text[end]) != '\\n' {", "    while end < len(text) && int_of(text[end]) != '\\n' {"),
    (KEYS, "an encrypted key is read", '    if !string_is(data, cipher, "none") {\n        return encrypted();', '    if false {\n        return encrypted();'),
    (KEYS, "a key that is not Ed25519 is unreadable, not named", '    if !string_is(block, 8, "ssh-ed25519") {\n        return not_ed25519();', '    if !string_is(block, 8, "ssh-ed25519") {\n        return unreadable();'),
    (KEYS, "the private key's public half is not checked", "        if !bytes.equal(derived, block[pub_end + 36..pub_end + 68]) || !bytes.equal(derived, block[kind_end + 4..kind_end + 36]) {", "        if false {"),
    (KEYS, "the file's own public key is not checked", "        if ed25519_blob(data[public + 4..private], outer) != 0 || !bytes.equal(derived, outer) {", "        if false {"),
    (KEYS, "the seed is taken from the wrong half", "    let seed = block[pub_end + 4..pub_end + 36];", "    let seed = block[pub_end + 36..pub_end + 68];"),
    (KEYS, "no newline is allowed after a hex seed", "    if n > 0 && int_of(input[n - 1]) == '\\n' {\n        n = n - 1;", "    if false {\n        n = n - 1;"),
    (KEYS, "bytes after the private section are read", "    if private < 0 || string_end(data, private) != len(data) {", "    if private < 0 || string_end(data, private) < 0 {"),
    (KEYS, "a key file with no end line is read", "    if !ended {\n        return unreadable();\n    }\n    // decoded", "    // decoded"),
    (KEYS, "a kind past 255", "    if i == 0 || i == len(text) || v > 255 {", "    if i == 0 || i == len(text) || v > 256 {"),
    (KEYS, "a kind with a leading zero", "        if c < '0' || c > '9' || i >= 3 || i == 1 && v == 0 {", "        if c < '0' || c > '9' || i >= 3 {"),
    (KEYS, "effects ordered by target before kind", "    if ka != kb {\n        return ka - kb;\n    }", "    if ka != kb && false {\n        return ka - kb;\n    }"),
    (KEYS, "a prefix ordered after what it prefixes", "    return len(a) - len(b);\n}\n\n// `--until`", "    return len(b) - len(a);\n}\n\n// `--until`"),
    (KEYS, "no expiry is not the largest time", "        out[1] = 4294967295;\n        return 0;", "        out[1] = 0;\n        return 0;"),
    (KEYS, "the expiry's halves swapped", "    out[0] = v / 4294967296;\n    out[1] = v % 4294967296;", "    out[1] = v / 4294967296;\n    out[0] = v % 4294967296;"),
    (KEYS, "an expiry with a leading zero", "|| len(text) > 1 && int_of(text[0]) == '0' {", "{"),
    # token.cho: what the tool does with it
    (TOOL, "--to is not required", '    if !cli.has(parsed, table, "to") {\n        e = problem(', '    if false {\n        e = problem('),
    (TOOL, "--until is not required", '    if !cli.has(parsed, table, "until") {\n        e = problem(', '    if false {\n        e = problem('),
    (TOOL, "--seed-in is not required", '    if !cli.has(parsed, table, "seed-in") {\n        e = problem(', '    if false {\n        e = problem('),
    (TOOL, "--op is not required", '    if !cli.has(parsed, table, "op") {\n        e = problem(', '    if false {\n        e = problem('),
    (TOOL, "no effect is needed", "    if cli.operand_count(parsed) == 0 {\n        e = problem(", "    if false {\n        e = problem("),
    (TOOL, "a bad --to is accepted", 'if cli.has(parsed, table, "to") && keys.public_key(cli.text(args, parsed, table, "to"), to) != 0 {', 'if false {'),
    (TOOL, "a bad --until is accepted", 'if cli.has(parsed, table, "until") && keys.until(cli.text(args, parsed, table, "until"), expiry) != 0 {', 'if false {'),
    (TOOL, "the principal is left out", "let pn = token.payload(principal, scope,", "let pn = token.payload(to[0..0], scope,"),
    (TOOL, "a bad kind is accepted", "            if kinds[k] < 0 {\n                e = problem(", "            if false {\n                e = problem("),
    (TOOL, "a repeated effect is signed", "                if c == 0 {\n                    which[0] = order[j];\n                    return 0 - 1;\n                }", "                if c == 0 {\n                    which[0] = order[j];\n                }"),
    (TOOL, "the effects are not sorted", "            if c > 0 {\n                let t = order[j];", "            if c > 0 && false {\n                let t = order[j];"),
    (TOOL, "a target's length is written short", "        enc[at + 2] = byte_of(len(target) % 256);", "        enc[at + 2] = byte_of(len(target) % 256 - 1);"),
    (TOOL, "--on is not decoded", "            if on_len < 4 || !token.decode(on[0..on_len], 0, 255) {", "            if on_len < 0 {"),
    (TOOL, "too much input is read as a seed", "            if got < 0 {\n                have_seed = false;", "            if got < 0 - 1 {\n                have_seed = false;"),
    (TOOL, "an encrypted key is called unreadable", "                    if s == keys.encrypted() {", "                    if s == 99 {"),
    (TOOL, "the not-last-key refusal names no key", "keys.hex(on[at..at + 32], last);", "at;"),
    (TOOL, "a wider block names the wrong effect", "        if token.effect_denied(tk, enc, at, 1) {\n            return at;", "        if token.effect_denied(tk, enc, at, 1) || true {\n            return at;"),
    (TOOL, "the id is of the first block only", "token.prefix_id(tk, token.blocks(tk), id);", "token.prefix_id(tk, 1, id);"),
    (TOOL, "next_key is the first block's", "        let at = token.last_next_key(tk);\n        let next", "        let at = token.last_next_key(tk[0..len(tk)]) * 0 + 4 + len(tk) - len(tk) + 0;\n        let next"),
    (TOOL, "the seed is printed", 'w = json.put_string(heap, w, "token");\n        w = json.put_key(heap, w, "token");', 'w = json.put_string(heap, w, "token");\n        w = json.put_key(heap, w, "token");\n        w = json.put_string(heap, w, "x");\n        w = json.put_key(heap, w, "seed");'),
]

originals = {TOOL: TOOL.read_text(), KEYS: KEYS.read_text()}


def restore(*_):
    for f, text in originals.items():
        f.write_text(text)


def build_and_test():
    b = subprocess.run([COMPILER, "build", "--bin", "token"], cwd=ROOT, capture_output=True, text=True)
    if b.returncode:
        return "does not build", b.stderr.strip()[:140]
    p = subprocess.run([sys.executable, "-W", "ignore", "-m", "unittest", "test_token"], cwd=ROOT / "tests" / "conformance",
                       capture_output=True, text=True, timeout=900)
    failed = sorted({l.split(" ")[1] for l in (p.stdout + p.stderr).splitlines() if l.startswith(("FAIL:", "ERROR:"))})
    return ("killed" if p.returncode else "SURVIVED"), ", ".join(failed[:3])


def main():
    signal.signal(signal.SIGTERM, lambda *a: (restore(), sys.exit(143)))
    wanted = sys.argv[1:]
    chosen = [m for m in MUTANTS if not wanted or any(w in m[1] for w in wanted)]
    verdict, _ = build_and_test()
    print("unmutated:", "pass" if verdict == "SURVIVED" else verdict, flush=True)
    if verdict != "SURVIVED":
        return 1
    survivors = []
    for f, name, old, new in chosen:
        if originals[f].count(old) != 1:
            print("!! %s: the site occurs %d times" % (name, originals[f].count(old)))
            return 1
        try:
            f.write_text(originals[f].replace(old, new, 1))
            verdict, why = build_and_test()
        finally:
            restore()
        print("%-9s %s  [%s]" % (verdict, name, why), flush=True)
        if verdict != "killed":
            survivors.append(name)
    assert all(f.read_text() == t for f, t in originals.items())
    # build/token is the last mutant's: build the unmutated one again
    subprocess.run([COMPILER, "build", "--bin", "token"], cwd=ROOT, capture_output=True, check=True)
    print("%d of %d killed" % (len(chosen) - len(survivors), len(chosen)))
    return 1 if survivors else 0


if __name__ == "__main__":
    sys.exit(main())
