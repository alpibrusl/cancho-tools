# cancho-tools, as a product

Decisions only. How each thing is built is in `docs/` and the README. Where this file and the README differ, the README
is right and this file is to be mended.

**Status: a draft for the board** (2026-12-07). The intents' order below is proposed; the board confirms or reorders it,
and Forge works only on what is confirmed.

## What it is for

Small tools that agents and scripts can rely on, in place of `grep`, `ls`, `sed -n`, `jq`, `sort | uniq -c`,
`sha256sum`, a careful `cp`/`mv` and `tar`. Each answers JSON against a published schema, refuses with a tag, and has an
authority row checked per binary (README, "Why these tools").

## Whom it serves first

Agents that read and change files:
- the stage agents of cancho-forge, through the MCP server;
- the programs of cancho-os, which builds the tools into its kernel at a pinned commit (`TOOLS_REF` in its CI);
- any agent runtime given the MCP server.

## What it will not do

The README's "What it cannot do" is the list; these lines are the decisions behind it.
- **No delete:** a removal is a rename to a tombstone that can be undone.
- **No network in a tool.** A network tier would be another project, with its own authority ceiling.
- **No process, clock or network authority** in any tool but `run`, which is opt-in and says it is
  irreversible-consequential.
- **Every answer stays JSON against its schema;** a change to a schema is a change for the board.
- **No claim that agents do better with these tools** until the agent-in-the-loop evaluation is run (issues #9, #58).

## Intents, in the board's order *(proposed)*

1. **Keep main green and the pins current.**
   - CI on main stays green.
   - The compiler pin (`cancho.toml`, 0.1.1 today) moves when a newer release passes the gate.
   - cancho-os's `TOOLS_REF` is offered the new commit when a change it uses lands (a `draft` there).
2. **Make room for the builder.** `tools/archive/archive.cho` is 2,449 lines. Forge's builder refuses any change that grows
   a file over 2,000 lines, so two defects of R-19 (cancho-forge `docs/request-writer.md`) could not be fixed. Split it by
   concern, with behaviour and tests unchanged.
3. **Bulk and glob operations, and a compact skill** (issue #59): agents that use only MCP need 150 or more calls for a bulk
   edit.
4. **`seek` over a directory** (the README's "takes named files, not a directory").
5. **The agent-in-the-loop evaluation** (issues #9, #58). It spends money on hosted models, so each run of it is the
   board's, and Forge prepares it, not runs it.

## What Forge needs to know to work here

- **The gate is CI's** (`.github/workflows/ci.yml`):
  - `cancho fmt --check`, `cancho build` and `cancho test`;
  - then the generated files checked (`schemas`, `manifest`, `demo_race`, `package` and `mcp`, each with `--check`).
- **The compiler** is the release named in `cancho.toml`.
- **Each tool's answers** are compared with the incumbent's on the same input (`tests/conformance/`). A new answer is
  believed when another implementation agrees.
