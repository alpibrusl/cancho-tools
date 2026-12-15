# `token`: make a capability token, with nothing but the seed

> **Status, 2026-12-12: `--op append` and `--op check` built.** Each design was written
> first (cancho `CONTRIBUTING.md`, "How a slice is done") and the code followed; §9 says what the build changed. A
> claim below is either **measured** (and says where), **read** (and names the file), or marked **open**.

## 0. What is being decided

`token` is the twelfth tool, the last place D1 leaves (cancho `docs/agent-toolbox.md`, "Amended: twelve"). It makes a
capability token of alpibrusl/cancho-token one block longer, signed by the seed of the key the last block names. It is
asked for by cancho-os's film C (its `docs/film-c.md`, decisions 1 and 3, 2026-12-12): each agent there is a program on
the owner's Mac with its own seed, and lends on to another agent by appending a block. Until now only Python signed a
token (cancho-os `tests/lend_token.py`); cancho-token's `append` (alpibrusl/cancho-token#2) is the signing, and this is
the tool an agent calls.

| D1 condition | here |
|---|---|
| 1. a stated gain over the incumbent | §1 |
| 2. a versioned schema and a rule catalogue with a fixture per tag | `schemas/token.v1.json`; §4 |
| 3. an authority row the compiler derives, with a person-written ceiling | §5; `tools.toml` `[token]` |
| 4. every error path is a tag; no input reaches a trap | §4, §6 |

## 1. Why, against the incumbent

The incumbent is a script with a crypto library: `lend_token.py` (Python's `cryptography`), or a Biscuit command line
for Biscuit's own format. Both sign whatever they are given. What `token` adds:

* **It refuses what a board would refuse, before anything is sent.** A block wider than one before it (an effect no
  earlier block permits) is `token.wider`, naming the effect; a seed that is not the key the last block names is
  `token.not-last-key`. The script signs both, and the agent learns at the board, from a refusal in the board's record.
* **No file authority at all** (§5): no `fs_read`, no `file_read`, no `file_write`. The seed comes on standard input,
  the token so far as a flag, and the new token goes to standard output. An agent handed `token` can sign and nothing
  else; the script can read any file its user can.
* **The seed is never an argument and never printed**: standard input only (as cancho-os's `ssh --key-in` takes a key),
  and no answer, error or detail quotes a byte of it.
* **One tagged answer** with a schema, as every tool here.

## 2. The command

```
token --op append [--on HEX] --to KEY [--principal KEY] [--scope PATTERN] --until MS|none --seed-in EFFECT...
```

* `--on HEX`: the token so far, in lowercase hexadecimal. Absent: the new token is one block, and the seed is the
  root's (the authority whose key a reader trusts: for cancho-os, an `owner` or `agent` line of the board's `KEYS.TXT`).
* `--to KEY`: the key that signs the next block, the one the holder of the new token proves it has. 64 hex digits, or an
  OpenSSH public key line's first two words (`ssh-ed25519 AAAA...`), as a `.pub` file holds it.
* `--principal KEY`: who may act under the block (cancho-token `docs/spec.md` §3); absent, anyone (32 zero bytes).
* `--scope PATTERN`: where (§2 of the spec); default `*`.
* `--until MS|none`: the expiry, milliseconds since the Unix epoch, or `none`. Required: a lend that never ends is said,
  not defaulted. There is no `--for HOURS`, because a relative time needs the clock, which no default tool holds
  (`tools.toml`); the caller adds.
* `--seed-in`: required, and the only way the seed comes in: standard input holds 64 hex digits (a newline after them
  is allowed) or an **unencrypted** OpenSSH private key (`-----BEGIN OPENSSH PRIVATE KEY-----`, one `ssh-ed25519` key),
  at most 8 KiB.
* `EFFECT...`: one or more, `KIND:TARGET`, KIND a number 0 to 255 and TARGET the pattern, bytes after the first colon.
  A kind is a number because what it means is the reading program's (spec §5): the tool says no program's words. The
  tool sorts them as the spec orders them; the same effect twice is `args.bad-value`.

## 3. The answer

One record and the `end` record, as `hash`:

```json
{"type":"token","token":"<hex>","blocks":2,"id":"<hex>","next_key":"<hex>"}
{"type":"end","tool":"token","schema":"token.v1","ok":true,...}
```

`id` is the id of the whole token (spec §1), the one a board's `LENT.TXT` and record lines name; `next_key` is `--to` as
hex, so a caller can check it named the key it meant.

## 4. The rules

The catalogue's existing tags where they fit (`args.*`, `limit.input-too-large`, `io.read-failed`), and four new ones, each
with a fixture. `limit.input-too-large` (exit 8) is two bounds: standard input past 8 KiB, and a token that would be
longer than 16,384 bytes, the most `--on` takes (detail `limit`: `8192` or `16384`). The second is refused before
anything is printed, so every token `token` prints is one its own `--on` takes back (issue 130; a long `--scope` or
EFFECT target is how a token gets there). Its test is `tests/conformance/token_long.cho`, which runs the built tool
at 16,384 bytes and one byte past.

| tag | exit | when | from cancho-token's `append` |
|---|---|---|---|
| `token.malformed` | 8 | `--on` is not hex, or not one well-formed token with any kind 0 to 255 | -1 |
| `token.not-last-key` | 8 | the seed is not the key `--on`'s last block names (detail: that key, as hex) | -2 |
| `token.wider` | 8 | an effect no block before permits (detail: the effect, `KIND:TARGET`) | -3 |
| `key.unreadable` | 8 | standard input is not a seed as §2 says, or the OpenSSH key is encrypted or not Ed25519 | none |

Exit 8 is the catalogue's "the answer is no" (`contract/rules.cho`, `code_meaning`); 4 is the operating system's or
the tool's own confinement refusing, which none of these is. `append`'s -4 (no room) cannot happen: the tool sizes the output from the input. `token.wider` names the first effect
in the order of §2 that some earlier block does not permit, found by asking `token.effect_denied` with that effect
alone; that the block as a whole is refused is `append`'s own answer.

## 5. Authority

`args`, `heap`, `io_read`, `io_write`, `err_write`: nothing else, so `tools.toml` gets
`[token] allow = ["args", "err_write", "heap", "io_read", "io_write"]`. No clock (§2), no network, no file. It is **never
served over MCP** (`dev/mcp.cho`, `never_served`): a served tool's standard input is the call's, which a model writes,
and a model never holds a seed. An agent's own program runs it, as film C's agents do. Reversibility
is `reversible-cheap`: the tool changes nothing; a token it makes does nothing until a board is shown it, and a board
can take it back.

## 6. Where the signing comes from

`src/token.cho` of cancho-token, at a revision named in one place, as cancho-db names it: CI checks out
alpibrusl/cancho-token at `TOKEN_REV` (`.github/workflows/ci.yml`) into `deps/cancho-token`, and `cancho.toml`'s
`[[bin]] token` lists `deps/cancho-token/src/token.cho` among its sources. Not copied: a copy drifts, and a fix there
would have to be made twice. `deps/` is ignored by git; a local build checks it out the same way
(`scripts/deps.sh`, which reads `TOKEN_REV` from the workflow). The signature itself is `std.ed25519`'s.

## 7. How it is tested

* **Python's `cryptography` verifies what the tool signed**, block by block, under the key the chain expects: a first
  block under the root, a second under the first's `--to`, from seeds given as hex and as OpenSSH files that
  `ssh-keygen` wrote. The expected token is also computed in Python from the same inputs and compared byte for byte
  (Ed25519 is deterministic).
* **A fixture per tag** (§4), and the refusals written by hand: a wider target, a kind the block before lacks, the
  first block's seed on a two-block token, an encrypted key, an RSA key, a token with a byte too many.
* **The seed is never in the answer**: every fixture's standard output and standard error are searched for the seed's
  hex and the key file's base64, and none may hold them.
* **Mutants** of `tools/token/token.cho` (`scripts/token_mutants.py`, as `move_mutants.py`): each must make a test fail.
* The tool joins every gate the others pass (`schemas`, `manifest`, `package`, `mcp`, the site, the conformance
  suite).

## 8. `--op check`, cancho-os's judge (written before the code, 2026-12-12)

Film C's judge (its decision 3) is the same tool, so the twelve stay twelve. It reads what two boards wrote and
answers, link by link, whether each change a lent key made is held by a chain of signed blocks back to the owner's
key, no block wider than the one before. It verifies every signature itself, with cancho-token's `chain_ok`: a judge
that believes the board is not one.

### 8.1 The command

```
token --op check --owner KEY BOARD...
```

* `--owner KEY`: the owner's public key, as `--to` takes one: the root every chain must start at (cancho-os's image key,
  the yes the film walks back to).
* `BOARD`: `key:HEX16:DIR`, a board's name as its `lend` says it (`key:` and sixteen hex digits, its host key's) and a
  directory holding what was copied off that board: `LOG.TXT`, `LENT.TXT`, and every file the record says a lent key
  changed, at the path the record names. One or more.
* The `DIR`s are opened as given. A name the record gives is refused if it starts with `/` or has a `..`.

### 8.2 What it reads

cancho-os's files, as cancho-os writes them; this is the one op of the tool that knows a program's words, and it says
so in its usage:

* **`LOG.TXT`** (cancho-os `docs/permissions.md`): one line each, fields split by a space; the last is the SHA-256, in
  hex, of the one before's last field (64 zeros for the first), the line's other fields and a space. Fields 2 (who),
  4 (action), 5 and 6 (names), 9 (the SHA-256 of what was written) and, on a lent key's line of thirteen, 11
  (`token:` and the first sixteen hex digits of the token's id).
* **`LENT.TXT`** (cancho-os `docs/lending.md` section 14): one token a line, in hex.
* The kinds that change a file, by action, as cancho-os's `tests/checklent.py` reads them: `write`, `put` and `copy`
  are 17, 18, 20 or 21; `append` 17, 18 or 21; `remove` and `mkdir` 17 or 18; `rename` 17, 18 or 22.

### 8.3 What it answers

One record a link, then the `end` record. A link is one of:

| `claim` | holds when |
|---|---|
| `record` | every line of the board's `LOG.TXT` follows from the one before (its chain, and its number), and the last is finished; one a board |
| `line` | a line a lent key made that changed a file: `LENT.TXT` holds the token it names; the token's holder (its last block's `next_key`, named as the record names a key) is the line's key; and for some kind of its action, every block permits that kind on the line's name (`rename`: both names) |
| `file` | the file at the name the last line that wrote it names is, in `DIR`, what that line says (its SHA-256) |
| `block` | block `i` of a token a `line` named: its signature verifies under the key the chain expects (`--owner` for the first, then each block's `next_key`), its scope admits the board, and every effect it names is permitted by the blocks before it |
| `root` | the token's first block is signed by `--owner` |

Each record has `board`, `claim`, `holds` (true or false) and what it is about (`line`, `path`, `key`, `token`,
`block`); one that does not hold has `why`. A key is named as the record names one: `key:` and the first eight bytes,
in hex, of the SHA-256 of its SSH wire form. A `line` names the `token` whose `block` and `root` records follow, once a
token. A block after one whose signature fails is not judged, and says so.

Not judged, and said in the design rather than guessed at: **times** (a record line carries the board's uptime, not the
date; the board checked expiry when it took the token and at each session) and **taking back** (`lend --no` is a line
of the record, and the board refuses a token taken back; the judge reports the line, as `checklent.py` does). A line a
refusal, a read, `lend` or `lend --no` made needs no effect and is not a link.

### 8.4 The rules

`token.fails` (exit 8), one error record when any link does not hold: detail `links`, how many. `token.malformed` when
`LENT.TXT` holds a line that is not one well-formed token. `io.*` as the catalogue's, for a `DIR` or file not there.
`args.bad-value` for a `BOARD` not `key:HEX16:DIR`. `--op check` takes no `--on`, `--to`, `--principal`, `--scope`,
`--until` or `--seed-in`, and `--op append` no `--owner`: each is `args.unexpected-value`.

### 8.5 Authority

The row gains `fs_read("")`, `dir_read` and `file_read`: one binary does both ops. Still no write, clock or network; the
seed is still read only by `append`, and the tool is still never served over MCP (§5). `--op check` reads no standard
input.

### 8.6 How it is tested

* **Python is the oracle**: `tests/conformance/test_token_check.py` writes records and `LENT.TXT` as cancho-os does (each
  line chained with `hashlib`, each token signed with `cryptography`), and holds every answer to what was written by
  hand: a chain that holds; a block widened after signing (its signature then wrong); a block wider than the one before,
  signed (the signature right, the width not); a line whose key is not the token's holder; a line changed after it was
  chained; a file that is not what its line says; a token for another board; a first block not signed by `--owner`.
* **Mutants** of the check (`scripts/token_mutants.py`, extended): each must make a test fail.
* **On two boards**: cancho-os's `film-c.sh` runs it on what both kernels wrote (cancho-os `docs/film-c.md` 5.4).

## 9. What the build changed and measured

* **The authority is the design's** (measured, `build/dev/manifest`): `args, err_write, heap, io_read, io_write`, the
  `[token]` row exactly.
* **Never served over MCP** (§5) was not in the first draft: the MCP gate listed `token` with a `stdin` property, which
  is where a model would have written the seed. `dev/mcp.cho` now has `never_served`, and `test_mcp` holds it.
* **An OpenSSH key file is read strictly**: the private section must end the file, and the file's own public key, the
  private section's and the 64 bytes' second half must all be the seed's key. A key file whose outer public key had been
  changed was accepted until a test changed it (`test_a_key_file_altered_or_cut_is_refused`).
* **Exit 8 for all four new tags**, not 4 (§4).
* **Tests** (measured, `tests/conformance/test_token.py`): 18, Python's `cryptography` computing every expected token
  byte for byte and verifying every chain; keys with comments of one to six bytes, so the base64 runs through no, one
  and two `=`. **Mutants** (`scripts/token_mutants.py`): 41 of 41 killed. One survived on the way: a malformed `--on`
  was refused by `append` anyway, so the tool's own earlier check is kept for what it adds, a refusal before the seed
  is read, which a test now says.
* `token.cho` and `keys.cho` are 395 and 409 lines.

### 9.1 `--op check` (built 2026-12-12)

* **The authority is §8.5's** (measured): `args, dir_read, err_write, file_read, fs_read(""), heap, io_read,
  io_write`, the `[token]` row exactly.
* **A widened block in `LENT.TXT` fails at the line, not at the block.** A token's id is the hash of its bytes, so a
  record that names the token as it was signed names none `LENT.TXT` holds. A block fails at its signature only when the
  record names the changed token, as a board that lied would write it; `test_a_block_changed_after_it_was_signed...`
  writes such a record.
* **The chain has no key**, so whoever drops a line can chain the rest again; the line numbers are what then fail. A
  mutant that skipped the number check survived until a test numbered a line out of turn.
* **A record cut short** (its last line with no newline) fails at that line; a mutant that took it survived until a
  test cut one.
* **A name that climbs out of the copy** (`WORK/OUT/../../../ESCAPE.TXT`, which `WORK/OUT/*` matches as a pattern) is
  a `file` that fails and is never opened.
* **Tests** (measured, `tests/conformance/test_token_check.py`): 18. **Mutants**: 65 of 65 killed, 24 of them the
  check's. One was equivalent and was replaced: judging block `i` against blocks `0..i` instead of `0..i-1` changes
  nothing, since a block always permits its own effects; it is now "against the first block only", which a three-block
  token kills.
* `check.cho` is 842 lines; `token.cho` 498.
