# `token`: make a capability token, with nothing but the seed

> **Status, 2026-12-12: `--op append` built.** The design was written first (cancho `CONTRIBUTING.md`, "How a slice is
> done") and the code followed; §9 says what the build changed, and the sections above were corrected in place. §8 is
> `--op check`, cancho-os's judge, designed here only so the tool's shape holds both; it is built in its own slice. A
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

The catalogue's existing tags where they fit (`args.*`, `limit.input-too-large` past 8 KiB of input, `io.read-failed`),
and four new ones, each with a fixture:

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

## 8. Later: `--op check`, cancho-os's judge

Film C's judge (its decision 3) is the same tool, so the twelve stay twelve: `token --op check --keys KEYS.TXT LOG.TXT
LENT.TXT...` reads files (so it adds `fs_read`, `dir_read` and `file_read` to the row, and is a reader still) and
answers one record per link, from a changed file to its record line, the token that line names, and the token's
blocks to the root line of `KEYS.TXT`, each `holds` or `fails`, with the signatures verified here by `token.chain_ok`:
a judge that believes the board is not one. Its design is written when it is built, against the files film C's boards
write.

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
