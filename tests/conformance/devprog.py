"""The programs in dev/, built once per test run and called as a person or CI calls them.

The tests that need a tool with a literal baked in (test_run: `run`'s programs directory; test_variant:
a root; test_mcp and test_agent_first: the MCP server's definitions and its binary directory) used to
import scripts/run_build.py, scripts/variant.py and scripts/mcp.py. Those are cancho programs now
(dev/run_build.cho, dev/variant.cho, dev/mcp.cho); this module builds them with the compiler the
tests use and wraps each call so a refusal is a SystemExit carrying the program's line, as the
Python functions' `sys.exit` was.
"""

import atexit
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import tomllib

from harness import ROOT

# What the committed sources name, and what dev/run_build and dev/mcp replace.
PROGRAMS_DEFAULT = "/opt/cancho-tools/programs"
MCP_DEFAULT_BIN = "/opt/cancho-tools/bin"
# The tools the MCP server lists only when it is built `--with` them.
MCP_OPT_IN = {"run"}
# never listed, asked or not: `token` reads a seed on standard input (dev/mcp.cho, `never_served`; docs/token.md section 5)
MCP_NEVER = {"token"}

_BUILT = {}


def compiler():
    """The compiler's absolute path ($CANCHO, or `cancho` on PATH)."""
    found = shutil.which(os.environ.get("CANCHO", "cancho"))
    if not found:
        sys.exit("needs the compiler: put cancho on PATH or set CANCHO")
    return os.path.abspath(found)


def project():
    with open(ROOT / "cancho.toml", "rb") as f:
        return tomllib.load(f)


def program(name):
    """build/dev/<name>, built once into a temporary directory for this run."""
    if name not in _BUILT:
        if "dir" not in _BUILT:
            _BUILT["dir"] = tempfile.mkdtemp(prefix="dev-programs-")
            atexit.register(shutil.rmtree, _BUILT["dir"], True)
        out = os.path.join(_BUILT["dir"], name)
        lib = sorted(str(p.relative_to(ROOT)) for p in (ROOT / "dev" / "lib").glob("*.cho"))
        contract = sorted(str(p.relative_to(ROOT)) for p in (ROOT / "contract").glob("*.cho"))
        p = subprocess.run([compiler(), "build", "dev/%s.cho" % name, *lib, *contract, "--std", "-o", out],
                           cwd=ROOT, capture_output=True, text=True)
        if p.returncode != 0:
            raise AssertionError("dev/%s did not build:\n%s%s" % (name, p.stdout, p.stderr))
        _BUILT[name] = out
    return _BUILT[name]


def call(name, *args):
    """Run dev/<name> in the repository's root."""
    return subprocess.run([program(name), *args], cwd=ROOT, capture_output=True, text=True)


def checked(name, *args):
    p = call(name, *args)
    if p.returncode != 0:
        sys.exit((p.stderr or p.stdout).strip())
    return p


def run_build(programs, out):
    """`run` with `programs` baked in, built to `out` (dev/run_build)."""
    checked("run_build", "--cancho", compiler(), "--programs", str(programs), "--out", str(out))


def variant(tool, root, out_dir):
    """`tool` with `root` baked in, built to <out_dir>/<tool> (dev/variant): the binary and its labels."""
    p = checked("variant", "--cancho", compiler(), "--tool", tool, "--root", str(root), "--out", str(out_dir))
    answer = json.loads(p.stdout)
    return pathlib.Path(answer["binary"]), answer["authority"]


def _with(with_):
    out = []
    for w in with_:
        out += ["--with", w]
    return out


def mcp_build(build_dir, bin_dir, out, with_=()):
    """The MCP server with `bin_dir` baked in, built to `out` (dev/mcp build)."""
    checked("mcp", "build", "--cancho", compiler(), "--build-dir", str(build_dir), "--bin", str(bin_dir),
            "--out", str(out), *_with(with_))


def mcp_list(build_dir, with_=()):
    """The `tools/list` result dev/mcp writes into the module, as a list of tool definitions."""
    return json.loads(checked("mcp", "--list", "--build-dir", str(build_dir), *_with(with_)).stdout)["tools"]


def mcp_module(build_dir, bin_dir=MCP_DEFAULT_BIN, with_=()):
    """The text of the module dev/mcp generates."""
    return checked("mcp", "--print", "--build-dir", str(build_dir), "--bin", str(bin_dir), *_with(with_)).stdout


def property_of_operand(name):
    """`PATTERN` -> `pattern`, `FILE...` -> `files`: the oracle for the server's property names."""
    base = name.rstrip(".").lower()
    return base + "s" if name.endswith("...") else base
