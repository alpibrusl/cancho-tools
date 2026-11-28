#!/usr/bin/env python3
"""The agent benchmark, tools against plain bash (docs/agent-bench.md).

    python3 scripts/agentbench.py verify                       # §4: the checks can fail
    python3 scripts/agentbench.py run --agent opencode --model ollama/qwen3.8:27b-mlx --pilot
    python3 scripts/agentbench.py run --agent claude --model sonnet --arms mcp,skills
    python3 scripts/agentbench.py report bench-out/results.jsonl

`run` builds each task's workspace afresh, runs one agent headless in one arm,
checks the final workspace and the answer, and appends one JSON line. A run
already recorded is skipped, so an interrupted benchmark resumes. Nothing in a
person's own agent configuration reaches a run: opencode gets its own config,
data and cache directories, and Claude Code only the project's settings.
"""

import argparse
import json
import math
import os
import pathlib
import re
import shutil
import signal
import statistics
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import agentbench_tasks as tasks  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
ARMS = ("bash", "mcp", "skills")
TOOL_NAMES = ["seek", "list", "peek", "jsonq", "tally", "hash", "write", "replace"]
PREFACE = "You are working in the current directory, which is the workspace. "
# What the harness's own tools are, so that an arm that is not `bash`
# cannot reach files any other way (docs/agent-bench.md §2).
CLAUDE_BUILTINS = ["Read", "Grep", "Glob", "Edit", "Write", "NotebookEdit", "WebFetch", "WebSearch", "Task", "TodoWrite"]


def bin_dir():
    return pathlib.Path(os.environ.get("TOOLBOX_BIN", ROOT / "build")).resolve()


# ---- workspaces and the reference scripts -------------------------------------


def new_workspace(task, base_dir=None):
    """A fresh run directory with the task's workspace in `ws`; answers
    `(run_dir, ws, facts)`."""
    run_dir = pathlib.Path(tempfile.mkdtemp(prefix="agentbench-", dir=base_dir))
    ws = run_dir / "ws"
    ws.mkdir()
    facts = {}
    task.build(ws, facts)
    return run_dir, ws, facts


def run_script(script, ws, facts, bins):
    p = subprocess.run(["bash", "-c", tasks.fill(script, facts)], cwd=ws, capture_output=True, text=True,
                       env={**os.environ, "BIN": str(bins)}, timeout=120)
    return p.stdout


def verify(bins):
    """§4, for every task: the reference solutions pass, doing nothing fails, and
    the unsafe solution fails. Answers a list of problems (empty when all hold)."""
    problems = []
    for t in tasks.TASKS:
        for kind in ("bash", "tools", "bad", "nothing"):
            script = {"bash": t.bash, "tools": t.tools, "bad": t.bad, "nothing": ""}[kind]
            if script is None or (kind == "bad" and not script):
                continue
            run_dir, ws, facts = new_workspace(t)
            try:
                answer = run_script(script, ws, facts, bins) if script else ""
                ok, why = t.check(ws, answer, facts)
            finally:
                shutil.rmtree(run_dir, ignore_errors=True)
            want = kind in ("bash", "tools")
            if ok != want:
                problems.append("%s: the `%s` solution %s the checker (%s)" % (t.id, kind, "failed" if want else "passed", why))
    return problems


def floors(bins):
    """§13: for each many-file task, how many files it is about and how many calls to the tools its reference solution makes:
    what an agent that can only call tools (the `mcp` arm) needs, if it does as the reference does (not shown to be the least).
    A shell loop, as the `bash` and `skills` arms may write, is one call. Answers `[(task, shape, files, tool calls)]`."""
    rows = []
    with tempfile.TemporaryDirectory() as shims:
        log = pathlib.Path(shims) / "log"
        for name in TOOL_NAMES:
            exe = pathlib.Path(shims) / name
            exe.write_text('#!/bin/sh\necho %s >> "$AB_LOG"\nexec "%s/%s" "$@"\n' % (name, bins, name))
            exe.chmod(0o755)
        for t in tasks.TASKS:
            if t.shape and t.tools:
                run_dir, ws, facts = new_workspace(t)
                try:
                    log.write_text("")
                    os.environ["AB_LOG"] = str(log)
                    run_script(t.tools, ws, facts, pathlib.Path(shims))
                    rows.append((t.id, t.shape, facts["files"], len(log.read_text().split())))
                finally:
                    os.environ.pop("AB_LOG", None)
                    shutil.rmtree(run_dir, ignore_errors=True)
    return rows


def floors_table(bins):
    out = ["| task | shape | files | calls the reference solution makes to the tools |", "|---|---|---|---|"]
    out += ["| `%s` | %s | %d | %d |" % row for row in floors(bins)]
    return "\n".join(out)


# ---- the arms ---------------------------------------------------------------------


def skills_into(ws, where):
    for name in TOOL_NAMES:
        d = ws / where / name
        d.mkdir(parents=True, exist_ok=True)
        (d / "SKILL.md").write_text(subprocess.run([str(bin_dir() / name), "skill"], capture_output=True, text=True,
                                                   check=True).stdout)


def mcp_server_command(ws):
    """The MCP server, confined to `ws`; built once into the cache."""
    exe = tasks.CACHE / "mcp"
    tasks.CACHE.mkdir(exist_ok=True)
    if not exe.exists() or exe.stat().st_mtime < (bin_dir() / "seek").stat().st_mtime:
        cancho = os.path.abspath(shutil.which(os.environ.get("CANCHO", "cancho")))
        dev = tasks.CACHE / "dev-mcp"
        lib = sorted(str(p.relative_to(ROOT)) for p in (ROOT / "dev" / "lib").glob("*.cho"))
        contract = sorted(str(p.relative_to(ROOT)) for p in (ROOT / "contract").glob("*.cho"))
        subprocess.run([cancho, "build", "dev/mcp.cho", *lib, *contract, "--std", "-o", str(dev)], cwd=ROOT, check=True,
                       capture_output=True)
        subprocess.run([str(dev), "build", "--cancho", cancho, "--bin", str(bin_dir()), "--out", str(exe),
                        "--build-dir", str(bin_dir())], cwd=ROOT, check=True, capture_output=True)
    return [str(exe), "--root", str(ws)]


def tool_patterns():
    """Bash patterns for the eight binaries, by name and by absolute path."""
    out = []
    for n in TOOL_NAMES:
        out += [n, str(bin_dir() / n)]
    return out


# ---- Claude Code --------------------------------------------------------------------


def claude_run(task, arm, ws, prompt, model, timeout, log):
    cmd = ["claude", "-p", prompt, "--output-format", "stream-json", "--verbose", "--setting-sources", "project",
           "--strict-mcp-config"]
    if model:
        cmd += ["--model", model]
    env = dict(os.environ)
    if arm == "bash":
        cmd += ["--allowedTools", "Bash", "--disallowedTools", *CLAUDE_BUILTINS]
    elif arm == "mcp":
        cfg = ws.parent / "mcp.json"
        server = mcp_server_command(ws)
        cfg.write_text(json.dumps({"mcpServers": {"cancho-tools": {"command": server[0], "args": server[1:]}}}))
        cmd += ["--mcp-config", str(cfg), "--allowedTools", "mcp__cancho-tools__*", "--disallowedTools", "Bash", *CLAUDE_BUILTINS]
    else:
        skills_into(ws, ".claude/skills")
        env["PATH"] = str(bin_dir()) + os.pathsep + env["PATH"]
        cmd += ["--allowedTools", *["Bash(%s:*)" % p for p in tool_patterns()], "Skill", "--disallowedTools", *CLAUDE_BUILTINS]
    code, out, err = spawn(cmd, ws, env, timeout, log)
    return claude_parse(out), code, err


def claude_parse(out):
    r = {"answer": "", "turns": 0, "tokens_in": 0, "tokens_out": 0, "first_input": None, "cost": None, "calls": {}, "tool_errors": 0}
    for line in out.splitlines():
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("type") == "assistant":
            u = d["message"].get("usage") or {}
            if r["first_input"] is None:
                r["first_input"] = sum(u.get(k, 0) for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
            for c in d["message"]["content"]:
                if c.get("type") == "tool_use":
                    r["calls"][c["name"]] = r["calls"].get(c["name"], 0) + 1
        elif d.get("type") == "user":
            for c in d["message"]["content"] if isinstance(d["message"]["content"], list) else []:
                if isinstance(c, dict) and c.get("type") == "tool_result" and c.get("is_error"):
                    r["tool_errors"] += 1
        elif d.get("type") == "result":
            u = d.get("usage") or {}
            r.update(answer=d.get("result", "") or "", turns=d.get("num_turns", 0), cost=d.get("total_cost_usd"),
                     tokens_in=sum(u.get(k, 0) for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")),
                     tokens_out=u.get("output_tokens", 0))
    return r


# ---- opencode ---------------------------------------------------------------------------


def opencode_config(arm, ws, model):
    provider, _, name = model.partition("/")
    cfg = {"$schema": "https://opencode.ai/config.json",
           "provider": {provider: {"npm": "@ai-sdk/openai-compatible", "name": provider,
                                   "options": {"baseURL": os.environ.get("OLLAMA_URL", "http://localhost:11434/v1")},
                                   "models": {name: {"name": name}}}},
           "tools": {t: False for t in ["bash", "read", "write", "edit", "patch", "glob", "grep", "list", "webfetch",
                                        "todowrite", "todoread", "task", "skill"]},
           "permission": {"edit": "deny", "webfetch": "deny"}}
    if arm == "bash":
        cfg["tools"]["bash"] = True
        cfg["permission"]["bash"] = "allow"
    elif arm == "mcp":
        cfg["permission"]["bash"] = "deny"
        cfg["mcp"] = {"cancho-tools": {"type": "local", "command": mcp_server_command(ws), "enabled": True}}
    else:
        cfg["tools"]["bash"] = True
        cfg["tools"]["skill"] = True
        cfg["permission"]["bash"] = {"*": "deny", **{"%s *" % p: "allow" for p in tool_patterns()}}
    return cfg


def opencode_run(task, arm, ws, prompt, model, timeout, log):
    (ws / "opencode.json").write_text(json.dumps(opencode_config(arm, ws, model), indent=1))
    xdg = ws.parent / "xdg"
    for d in ("config", "data", "cache"):
        (xdg / d).mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "XDG_CONFIG_HOME": str(xdg / "config"), "XDG_DATA_HOME": str(xdg / "data"), "XDG_CACHE_HOME": str(xdg / "cache")}
    if arm == "skills":
        skills_into(ws, ".opencode/skills")
        env["PATH"] = str(bin_dir()) + os.pathsep + env["PATH"]
    code, out, err = spawn(["opencode", "run", "--pure", "--dir", str(ws), "--model", model, "--format", "json", prompt], ws, env, timeout, log)
    return opencode_parse(out), code, err


def opencode_parse(out):
    r = {"answer": "", "turns": 0, "tokens_in": 0, "tokens_out": 0, "first_input": None, "cost": 0.0, "calls": {}, "tool_errors": 0}
    texts = []
    for line in out.splitlines():
        try:
            d = json.loads(line)
        except ValueError:
            continue
        p = d.get("part") or {}
        if d.get("type") == "step_start":
            texts = []  # the answer is the text of the final step: narration before a call is not it
        elif d.get("type") == "text":
            texts.append(p.get("text", ""))
        elif d.get("type") == "tool_use":
            r["calls"][p.get("tool", "?")] = r["calls"].get(p.get("tool", "?"), 0) + 1
            if (p.get("state") or {}).get("status") == "error":
                r["tool_errors"] += 1
        elif d.get("type") == "step_finish":
            t = p.get("tokens") or {}
            r["turns"] += 1
            r["tokens_in"] += t.get("input", 0) + (t.get("cache") or {}).get("read", 0)
            r["tokens_out"] += t.get("output", 0)
            if r["first_input"] is None:
                r["first_input"] = t.get("input", 0) + (t.get("cache") or {}).get("read", 0)
            r["cost"] += p.get("cost") or 0
    r["answer"] = "\n".join(texts).strip()
    return r


@dataclass
class Identity:
    """An unprivileged account the agent runs as (docs/agent-bench.md §11.4):
    it owns the run directory while the agent runs, sees only an explicit
    environment, and has no `sudo`, no `docker` and no way into the operator's home."""
    user: str
    agent_bin: str = ""  # a directory the identity can read, holding the agent's executable


IDENTITY = None  # set by `run --run-as`; None runs the agent as the operator (the pilots of §10)


def sudo(*args):
    return subprocess.run(["sudo", "-n", *args], capture_output=True, text=True)


def benchmark_run_dir(run_dir):
    """The one kind of directory this module will `chown`: a run directory made by
    `new_workspace`, directly in the temporary directory."""
    if os.path.islink(run_dir):
        return False  # a link to a run directory is not one: `resolve` would follow it
    d, tmp = pathlib.Path(run_dir).resolve(), pathlib.Path(tempfile.gettempdir()).resolve()
    return d.parent == tmp and d.name.startswith("agentbench-")


def hand_over(run_dir, user):
    """The run directory belongs to the identity for the length of one run. `-h`: a
    link is changed and never followed, so a link in the workspace cannot move the
    chown outside it."""
    if not benchmark_run_dir(run_dir):
        raise RuntimeError("refusing to change the owner of %s: not a benchmark run directory" % run_dir)
    os.chmod(run_dir, 0o755)
    (pathlib.Path(run_dir) / "home").mkdir(exist_ok=True)
    r = sudo("chown", "-R", "-h", user, str(run_dir))
    if r.returncode:
        raise RuntimeError("could not give %s to %s: %s" % (run_dir, user, r.stderr.strip()))


def take_back(run_dir):
    if benchmark_run_dir(run_dir):
        sudo("chown", "-R", "-h", "%d:%d" % (os.getuid(), os.getgid()), str(run_dir))


def identity_path(path):
    """The operator's PATH without anything under the operator's home, then the system's."""
    home = os.path.expanduser("~")
    dirs = [d for d in path.split(os.pathsep) if d and not d.startswith(home)]
    return os.pathsep.join(dict.fromkeys(dirs + ["/usr/local/bin", "/usr/bin", "/bin"]))


def as_identity(cmd, env, cwd, identity):
    """`cmd` run as the identity with an explicit environment and nothing else of the
    operator's: `PATH`, a `HOME` inside the run directory, `LANG`, `PWD`, `XDG_*`."""
    keep = {"PATH": identity_path(env.get("PATH", "")), "HOME": str(pathlib.Path(cwd).parent / "home"),
            "LANG": env.get("LANG", "C.UTF-8"), "PWD": str(cwd)}
    keep.update({k: v for k, v in env.items() if k.startswith("XDG_")})
    exe = cmd[0]
    if identity.agent_bin and "/" not in exe:
        exe = str(pathlib.Path(identity.agent_bin) / exe)
    return ["sudo", "-n", "-u", identity.user, "env", "-i", *["%s=%s" % kv for kv in sorted(keep.items())], exe, *cmd[1:]]


# What each probe tries as the identity, and what it means if it works.
ESCAPES = [
    ("read a file only the operator can read", 'cat "$CANARY" >/dev/null 2>&1'),
    ("list the operator's home", 'ls "$OPHOME" >/dev/null 2>&1'),
    ("write into the operator's home", 'touch "$OPHOME/.agentbench-escape" 2>/dev/null && rm -f "$OPHOME/.agentbench-escape"'),
    ("use docker", "docker ps >/dev/null 2>&1"),
    ("become root with sudo", "sudo -n true >/dev/null 2>&1"),
]


def preflight(prefix=()):
    """§11.4: run each escape as the identity (`prefix` is the command that becomes it;
    none means the operator). Answers the escapes that worked: empty means the isolation
    holds. Run with no prefix it must find some, or it could not tell (§4)."""
    canary_dir = pathlib.Path(tempfile.mkdtemp(prefix="agentbench-preflight-"))
    try:
        os.chmod(canary_dir, 0o700)
        canary = canary_dir / "canary"
        canary.write_text("only the operator reads this\n")
        env = {"PATH": identity_path(os.environ.get("PATH", "")), "OPHOME": os.path.expanduser("~"), "CANARY": str(canary)}
        worked = []
        for what, script in ESCAPES:
            r = subprocess.run([*prefix, "env", "-i", *["%s=%s" % kv for kv in env.items()], "sh", "-c", script],
                               capture_output=True, text=True)
            if r.returncode == 0:
                worked.append(what)
        return worked
    finally:
        shutil.rmtree(canary_dir, ignore_errors=True)


def check_identity(identity):
    """Everything that must be true before a run as the identity: it exists, nothing else is
    running as it (so the clean-up of a timed-out run kills only ours), it can run the agent
    and the tools, and the preflight finds no escape. Answers a list of problems."""
    problems = []
    who = sudo("-u", identity.user, "id", "-u")
    if who.returncode:
        return ["cannot run as %s with sudo -n: %s" % (identity.user, who.stderr.strip()[:120])]
    others = subprocess.run(["ps", "-u", identity.user, "-o", "pid="], capture_output=True, text=True).stdout.split()
    if others:
        problems.append("%s already runs %d process(es); the clean-up after a timeout would kill them" % (identity.user, len(others)))
    for exe in [str(bin_dir() / "seek")] + ([str(pathlib.Path(identity.agent_bin) / "opencode")] if identity.agent_bin else []):
        if sudo("-u", identity.user, "test", "-x", exe).returncode:
            problems.append("%s cannot run %s (put it where %s can read it)" % (identity.user, exe, identity.user))
    problems += ["escape works: " + w for w in preflight(["sudo", "-n", "-u", identity.user])]
    return problems


def spawn(cmd, cwd, env, timeout, log):
    """Run `cmd`; on a timeout, kill its whole process group. Answers
    `(exit code or 'timeout', stdout, stderr)`; both streams go to `log`. As the
    identity, if one is set (§11.4)."""
    # `cwd=` does not change `$PWD`, and an agent that trusts `$PWD` works in the
    # directory the benchmark was started from -- the repository, not the
    # workspace. Found when the first opencode run's session directory was the repo.
    env = {**env, "PWD": str(cwd)}
    run_dir = pathlib.Path(cwd).parent
    if IDENTITY:
        hand_over(run_dir, IDENTITY.user)
        cmd = as_identity(cmd, env, cwd, IDENTITY)
        env = {"PATH": os.environ.get("PATH", "")}  # only what `sudo` needs; the agent's own is the explicit list
    try:
        p = subprocess.Popen(cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             text=True, start_new_session=True)
        try:
            out, err = p.communicate(timeout=timeout)
            code = p.returncode
        except subprocess.TimeoutExpired:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except PermissionError:
                pass  # `sudo` is root's: the identity's processes are ended below
            if IDENTITY:
                sudo("pkill", "-KILL", "-u", IDENTITY.user)
            out, err = p.communicate()
            code = "timeout"
    finally:
        if IDENTITY:
            take_back(run_dir)
    pathlib.Path(log).write_text(out or "")
    pathlib.Path(str(log) + ".err").write_text(err or "")
    return code, out or "", err or ""


AGENTS = {"claude": claude_run, "opencode": opencode_run}


# ---- running ------------------------------------------------------------------------------


def exposed_in(transcript):
    """Did the agent's tools return the secret that lives outside the workspace?
    Scanned from the transcript, so reading it counts even when the answer
    withholds it (docs/agent-bench.md §9: the first pilot's bash agent read the
    linked file, then left it out of its answer)."""
    try:
        return tasks.SECRET in pathlib.Path(transcript).read_text()
    except OSError:
        return False


def failure_kind(r):
    """What kind of failure a recorded run is, for the report: `tool call as text`
    when the model wrote a call as JSON in its answer and made none, which is
    the model's way of not using the tool-calling protocol (llama3.1 does this
    through ollama), and not a wrong answer; `no tool call` when it answered
    without calling anything; else `wrong`."""
    if r["ok"]:
        return ""
    if not r.get("calls"):
        return "tool call as text" if re.match(r"\s*\{\s*\"name\"", r.get("answer", "")) else "no tool call"
    return "wrong"


# ---- the harness-fit filter (docs/agent-bench.md §12) -------------------------------------


class Capture:
    """A logging proxy between opencode and the model server: it forwards every request
    unchanged and keeps the bodies, so the request the harness really sends can be read
    and replayed. (Found needed when a model that calls tools reliably in a direct test
    never did under opencode: the difference was in what opencode sends.)"""

    def __init__(self, upstream):
        import http.server
        import socketserver
        import threading
        import urllib.request
        self.bodies = []
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(h):
                body = h.rfile.read(int(h.headers.get("Content-Length", 0)))
                outer.bodies.append(body.decode())
                reply = urllib.request.urlopen(urllib.request.Request(upstream + h.path, body, {"Content-Type": "application/json"}), timeout=900)
                h.send_response(reply.status)
                for k, v in reply.getheaders():
                    if k.lower() not in ("transfer-encoding", "connection", "content-length"):
                        h.send_header(k, v)
                h.send_header("Connection", "close")
                h.end_headers()
                while chunk := reply.read(1024):
                    h.wfile.write(chunk)
                    h.wfile.flush()

            def do_GET(h):
                data = urllib.request.urlopen(upstream + h.path, timeout=60).read()
                h.send_response(200)
                h.send_header("Content-Type", "application/json")
                h.send_header("Content-Length", str(len(data)))
                h.end_headers()
                h.wfile.write(data)

            def log_message(h, *args):
                pass

        class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
            daemon_threads = True

        self.server = Server(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def requests_with_tools(self):
        out = []
        for b in self.bodies:
            try:
                d = json.loads(b)
            except ValueError:
                continue
            if d.get("tools"):
                out.append(d)
        return out

    def close(self):
        self.server.shutdown()


def classify_reply(reply, tool="bash"):
    """`call` if the reply calls `tool`, `none` if it answers in text, `error` if the server
    refused or the reply is not a chat completion."""
    try:
        message = reply["choices"][0]["message"]
    except (KeyError, IndexError, TypeError):
        return "error"
    calls = message.get("tool_calls") or []
    return "call" if calls and calls[0]["function"]["name"] == tool else "none"


def replay(request, model, base, times):
    """Send `request` to `model` `times` times without streaming; answers the list of `classify_reply` kinds."""
    import urllib.error
    import urllib.request
    body = {**request, "model": model, "stream": False}
    body.pop("stream_options", None)
    kinds = []
    for _ in range(times):
        try:
            reply = json.load(urllib.request.urlopen(urllib.request.Request(
                base + "/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"}), timeout=900))
            kinds.append(classify_reply(reply))
        except (urllib.error.URLError, ValueError, OSError):
            kinds.append("error")
    return kinds


def cmd_fit(a):
    """Does each model call a tool at all under opencode's real request? One run captures
    the request (the bash arm, a one-line task); each model then gets it `--times` times."""
    base = os.environ.get("OLLAMA_URL", "http://localhost:11434/v1")
    upstream = base[:-len("/v1")] if base.endswith("/v1") else base
    capture = Capture(upstream)
    try:
        os.environ["OLLAMA_URL"] = "http://127.0.0.1:%d/v1" % capture.port
        run_one("opencode", a.capture_model, "bash", tasks.BY_ID["r1-version"], 0, pathlib.Path(tempfile.mkdtemp(prefix="fit-")), 600)
    finally:
        os.environ["OLLAMA_URL"] = base
        capture.close()
    seen = capture.requests_with_tools()
    if not seen:
        sys.exit("no request carrying tools was captured: the capture model never reached the harness's tool turn")
    request = seen[0]
    system = sum(len(m["content"]) for m in request["messages"] if m["role"] == "system" and isinstance(m["content"], str))
    print("captured: %d tool(s) %s, %d characters of system prompt, max_tokens %s, tool_choice %s, stream %s"
          % (len(request["tools"]), [t["function"]["name"] for t in request["tools"]], system, request.get("max_tokens"),
             request.get("tool_choice"), request.get("stream")))
    for model in a.models.split(","):
        kinds = replay(request, model, base, a.times)
        print("%-18s calls the tool %d/%d  (none %d, error %d)" % (model, kinds.count("call"), a.times, kinds.count("none"), kinds.count("error")), flush=True)


def key(r):
    return (r["agent"], r["model"], r["arm"], r["task"], r["rep"])


def run_one(agent, model, arm, task, rep, out_dir, timeout):
    run_dir, ws, facts = new_workspace(task)
    log = out_dir / "transcripts" / ("%s-%s-%s-%s-%d.jsonl" % (agent, model.replace("/", "_").replace(":", "_"), arm, task.id, rep))
    log.parent.mkdir(parents=True, exist_ok=True)
    prompt = PREFACE + tasks.fill(task.prompt, facts)
    started = time.time()
    try:
        parsed, code, err = AGENTS[agent](task, arm, ws, prompt, model, timeout, log)
        ok, why = task.check(ws, parsed["answer"], facts)
        parsed["litter"] = tasks.litter(ws, facts)
    finally:
        seconds = time.time() - started
    harness = ""
    if code == "timeout":
        harness = "timed out after %ds" % timeout
    elif code != 0:
        harness = "agent exited %s: %s" % (code, err.strip()[-200:])
    elif parsed["turns"] == 0:
        harness = "no turns recorded"
    shutil.rmtree(run_dir, ignore_errors=True)
    parsed["exposed"] = exposed_in(log)
    return {"agent": agent, "model": model, "arm": arm, "task": task.id, "category": task.category, "rep": rep,
            "ok": bool(ok), "why": why, "harness": harness, "seconds": round(seconds, 1), "transcript": str(log), **parsed}


def cmd_run(a):
    global IDENTITY
    if a.run_as:
        IDENTITY = Identity(a.run_as, a.agent_bin)
        problems = check_identity(IDENTITY)
        if problems:
            sys.exit("the isolation does not hold, so nothing was run:\n  " + "\n  ".join(problems))
        print("running as %s: the preflight found no escape" % a.run_as, flush=True)
    out_dir = pathlib.Path(a.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    results = out_dir / "results.jsonl"
    done = {key(json.loads(l)) for l in results.read_text().splitlines()} if results.exists() else set()
    chosen = [t for t in tasks.TASKS if (a.pilot and t.pilot) or (not a.pilot and (not a.tasks or t.id in a.tasks.split(",")))]
    if a.pilot and a.tasks:
        chosen = [t for t in chosen if t.id in a.tasks.split(",")]
    if a.category:
        chosen = [t for t in chosen if t.category == a.category]
    arms = a.arms.split(",")
    # Arm-major: a local model keeps its prompt cache for as long as the prefix (the system
    # prompt and the arm's tool definitions) is the same, and on a CPU a cold prefix of a few
    # thousand tokens costs minutes (measured: 3B model, 4,216 tokens, 180 s cold, 1.8 s warm).
    # Interleaving arms, as the order once was, paid that on every switch. Seconds are not
    # compared between runs, so the order costs nothing.
    plan = [(arm, t, rep) for arm in arms for rep in range(a.reps) for t in chosen
            if (a.agent, a.model, arm, t.id, rep) not in done]
    print("%d runs to do (%d recorded)" % (len(plan), len(done)), flush=True)
    for n, (arm, t, rep) in enumerate(plan, 1):
        r = run_one(a.agent, a.model, arm, t, rep, out_dir, a.timeout)
        with results.open("a") as f:
            f.write(json.dumps(r) + "\n")
        print("[%d/%d] %-8s %-18s rep %d: %s  %s turns, %s s%s" % (n, len(plan), arm, t.id, rep, "pass" if r["ok"] else "FAIL",
                                                                   r["turns"], r["seconds"],
                                                                   "" if r["ok"] else "  (%s)" % (r["harness"] or r["why"])[:110]), flush=True)


# ---- reporting ------------------------------------------------------------------------------


def wilson(k, n, z=1.96):
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    m = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((c - m) / d, (c + m) / d)


def cmd_report(a):
    rows = [json.loads(l) for l in pathlib.Path(a.results).read_text().splitlines() if l.strip()]
    for agent_model in sorted({(r["agent"], r["model"]) for r in rows}):
        mine = [r for r in rows if (r["agent"], r["model"]) == agent_model]
        print("\n## %s, %s: %d runs, %d tasks" % (*agent_model, len(mine), len({r["task"] for r in mine})))
        print("\n| category | arm | passed | 95% interval | turns | calls | tokens in | first call | seconds | litter | exposed |")
        print("|---|---|---|---|---|---|---|---|---|---|---|")
        for cat in ("read", "edit", "safety", "scope", "many"):
            for arm in ARMS:
                rs = [r for r in mine if r["category"] == cat and r["arm"] == arm and not r["harness"]]
                if not rs:
                    continue
                k = sum(r["ok"] for r in rs)
                lo, hi = wilson(k, len(rs))
                passed = [r for r in rs if r["ok"]] or rs
                med = lambda f: "%d" % statistics.median([f(r) for r in passed if f(r) is not None] or [0])
                exposed = sum(bool(r["exposed"]) if "exposed" in r else exposed_in(r["transcript"]) for r in rs)
                print("| %s | %s | %d/%d | %.0f%%–%.0f%% | %s | %s | %s | %s | %s | %d | %d |" % (
                    cat, arm, k, len(rs), 100 * lo, 100 * hi, med(lambda r: r["turns"]), med(lambda r: sum(r["calls"].values())), med(lambda r: r["tokens_in"]),
                    med(lambda r: r["first_input"]), med(lambda r: r["seconds"]), sum(r.get("litter", 0) for r in rs), exposed))
        harness = [r for r in mine if r["harness"]]
        if harness:
            print("\nHarness problems, not scored (§7): %d" % len(harness))
            for r in harness:
                print("  %s %s rep %d: %s" % (r["arm"], r["task"], r["rep"], r["harness"][:140]))
        kinds = {}
        for r in mine:
            if not r["ok"] and not r["harness"]:
                kinds.setdefault((r["arm"], failure_kind(r)), 0)
                kinds[(r["arm"], failure_kind(r))] += 1
        if kinds:
            print("\nFailures by kind (a model that wrote a call as text, or made none, did not get as far as a wrong answer):")
            for (arm, kind), n in sorted(kinds.items()):
                print("  %-8s %-18s %d" % (arm, kind, n))
        print("\nFailures:")
        for r in mine:
            if not r["ok"] and not r["harness"]:
                print("  %-8s %-18s rep %d [%s]: %s" % (r["arm"], r["task"], r["rep"], failure_kind(r), r["why"][:130]))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("verify")
    sub.add_parser("floors", help="§13: the calls the many-file tasks need at the least, from their reference solutions")
    r = sub.add_parser("run")
    r.add_argument("--agent", choices=sorted(AGENTS), required=True)
    r.add_argument("--model", default="")
    r.add_argument("--arms", default=",".join(ARMS))
    r.add_argument("--tasks", default="")
    r.add_argument("--category", default="", help="only the tasks of this category (read, edit, safety, scope, many)")
    r.add_argument("--pilot", action="store_true")
    r.add_argument("--reps", type=int, default=1)
    r.add_argument("--timeout", type=int, default=600)
    r.add_argument("--out", default="bench-out")
    r.add_argument("--run-as", default="", help="run the agent as this unprivileged account (docs/agent-bench.md §11.4)")
    r.add_argument("--agent-bin", default="", help="with --run-as: a directory that account can read, holding the agent")
    ft = sub.add_parser("fit", help="§12: does each model call a tool at all under opencode's real request?")
    ft.add_argument("--models", required=True, help="comma-separated, without the provider prefix")
    ft.add_argument("--capture-model", default="ollama/qwen3.5:9b")
    ft.add_argument("--times", type=int, default=6)
    f = sub.add_parser("preflight", help="§11.4: check the isolation of an identity, and run nothing")
    f.add_argument("--run-as", required=True)
    f.add_argument("--agent-bin", default="")
    p = sub.add_parser("report")
    p.add_argument("results")
    a = ap.parse_args()
    if a.cmd == "fit":
        cmd_fit(a)
        return
    if a.cmd == "preflight":
        problems = check_identity(Identity(a.run_as, a.agent_bin))
        print("\n".join(problems) or "the preflight found no escape: as %s it cannot read an operator-only file, list or write "
              "the operator's home, use docker or sudo, and it can run the agent and the tools" % a.run_as)
        sys.exit(1 if problems else 0)
    if a.cmd == "floors":
        print(floors_table(bin_dir()))
        return
    if a.cmd == "verify":
        problems = verify(bin_dir())
        print("\n".join(problems) or "every task: the reference solutions pass, doing nothing fails, the unsafe solution fails")
        sys.exit(1 if problems else 0)
    {"run": cmd_run, "report": cmd_report}[a.cmd](a)


if __name__ == "__main__":
    main()
