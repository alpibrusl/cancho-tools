"""The programs in dev/ that keep the generated files true: dev/manifest
(the authority manifests and generated/<tool>/built.cho, gate M6),
dev/package (the published contract store, .cancho-vcs) and dev/mcp (the MCP
server's definitions, generated/mcp/tools.cho); and the two that build a tool
with a literal baked in, dev/variant (D14) and dev/run_build (`run`'s programs
directory); and dev/schemas (schemas/) and dev/demo_race (the race's sections
of README.md and docs/reference.md). They replaced scripts/manifest.py,
scripts/package.py, scripts/mcp.py, scripts/variant.py, scripts/run_build.py,
scripts/schemas.py and scripts/demo_race.py and were checked byte for byte
against them before those were removed (the pull requests that added dev/, its
second half, and the third with dev/site, whose test is test_site.py).

Each case runs on a copy of the repository, so nothing here writes to the
checkout: a stale file is caught by --check, a regeneration puts back exactly
the committed bytes, and a TOML construct the reader does not know is refused
with its line instead of being read wrong.
"""

import filecmp
import os
import shutil
import subprocess
import tempfile
import unittest

from harness import BIN, ROOT
import devprog


def compiler():
    found = shutil.which(os.environ.get("CANCHO", "cancho"))
    if not found:
        raise unittest.SkipTest("needs the compiler: put cancho on PATH or set CANCHO")
    return os.path.abspath(found)


def build(cancho, name, out):
    lib = sorted(str(p.relative_to(ROOT)) for p in (ROOT / "dev" / "lib").glob("*.cho"))
    contract = sorted(str(p.relative_to(ROOT)) for p in (ROOT / "contract").glob("*.cho"))
    p = subprocess.run([cancho, "build", "dev/%s.cho" % name, *lib, *contract, "--std", "-o", out], cwd=ROOT, capture_output=True, text=True)
    if p.returncode != 0:
        raise AssertionError("dev/%s did not build:\n%s%s" % (name, p.stdout, p.stderr))


def same_tree(a, b):
    cmp = filecmp.dircmp(a, b, ignore=[])
    if cmp.left_only or cmp.right_only or cmp.funny_files:
        return False
    _, mismatch, errors = filecmp.cmpfiles(a, b, cmp.common_files, shallow=False)
    if mismatch or errors:
        return False
    return all(same_tree(os.path.join(a, d), os.path.join(b, d)) for d in cmp.common_dirs)


class Dev(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cancho = compiler()
        cls.tmp = tempfile.TemporaryDirectory()
        cls.manifest = os.path.join(cls.tmp.name, "manifest")
        cls.package = os.path.join(cls.tmp.name, "package")
        build(cls.cancho, "manifest", cls.manifest)
        build(cls.cancho, "package", cls.package)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def copy(self):
        where = tempfile.mkdtemp(dir=self.tmp.name)
        repo = os.path.join(where, "repo")
        shutil.copytree(ROOT, repo, ignore=shutil.ignore_patterns(".git", "build", "bench-out", "__pycache__"))
        return repo

    def run_in(self, repo, program, *args):
        return subprocess.run([program, "--cancho", self.cancho, *args], cwd=repo, capture_output=True, text=True)

    def test_manifest_catches_a_stale_record_and_regenerates_the_committed_bytes(self):
        repo = self.copy()
        record = os.path.join(repo, "manifests", "seek.authority.json")
        with open(record, "rb") as f:
            committed = f.read()
        with open(record, "wb") as f:
            f.write(b'{"stale": true}\n')
        p = self.run_in(repo, self.manifest, "--check")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("FAIL seek: manifests/seek.authority.json is not the compiler's report", p.stdout)
        p = self.run_in(repo, self.manifest)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        with open(record, "rb") as f:
            self.assertEqual(f.read(), committed)
        p = self.run_in(repo, self.manifest, "--check")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def test_manifest_refuses_toml_it_does_not_read_with_the_line(self):
        repo = self.copy()
        path = os.path.join(repo, "tools.toml")
        with open(path) as f:
            text = f.read()
        with open(path, "w") as f:
            f.write("ratio = 1.5\n" + text)
        p = self.run_in(repo, self.manifest, "--check")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("tools.toml: line 1:", p.stderr)
        self.assertIn("does not read", p.stderr)
        with open(path, "w") as f:
            f.write(text.replace("[seek]\n", "[seek]\nmax = 1\nmax = 2\n", 1))
        p = self.run_in(repo, self.manifest, "--check")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("a key given twice", p.stderr)

    def test_package_catches_a_changed_byte_and_regenerates_the_committed_store(self):
        repo = self.copy()
        store = os.path.join(repo, ".cancho-vcs")
        pristine = os.path.join(os.path.dirname(repo), "pristine")
        shutil.copytree(store, pristine)
        one = None
        for top, _dirs, files in os.walk(store):
            if files:
                one = os.path.join(top, sorted(files)[0])
                break
        with open(one, "ab") as f:
            f.write(b"x")
        p = self.run_in(repo, self.package, "--check")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("is not what `vcs publish --dir contract` writes", p.stderr)
        p = self.run_in(repo, self.package)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertTrue(same_tree(store, pristine))
        self.assertFalse(os.path.exists(os.path.join(repo, ".cancho-vcs.fresh")))
        p = self.run_in(repo, self.package, "--check")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertFalse(os.path.exists(os.path.join(repo, ".cancho-vcs.fresh")))

    def test_mcp_catches_stale_definitions_and_regenerates_the_committed_bytes(self):
        repo = self.copy()
        mcp = devprog.program("mcp")
        generated = os.path.join(repo, "generated", "mcp", "tools.cho")
        with open(generated, "rb") as f:
            committed = f.read()
        with open(generated, "wb") as f:
            f.write(committed.replace(b"pub fn count()", b"pub fn count( )", 1))
        p = subprocess.run([mcp, "--check", "--build-dir", str(BIN)], cwd=repo, capture_output=True, text=True)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("generated/mcp/tools.cho is not what introspect says", p.stderr)
        p = subprocess.run([mcp, "--build-dir", str(BIN)], cwd=repo, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        with open(generated, "rb") as f:
            self.assertEqual(f.read(), committed)
        p = subprocess.run([mcp, "--check", "--build-dir", str(BIN)], cwd=repo, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def test_schemas_catch_a_changed_byte_and_regenerate_the_committed_files(self):
        repo = self.copy()
        schemas = devprog.program("schemas")
        path = os.path.join(repo, "schemas", "tally.v1.json")
        with open(path, "rb") as f:
            committed = f.read()
        with open(path, "wb") as f:
            f.write(committed.replace(b'"minimum": 0', b'"minimum": 1', 1))
        p = subprocess.run([schemas, "--check"], cwd=repo, capture_output=True, text=True)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertEqual(p.stdout, "stale schemas (run build/dev/schemas): schemas/tally.v1.json\n")
        p = subprocess.run([schemas], cwd=repo, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        with open(path, "rb") as f:
            self.assertEqual(f.read(), committed)
        p = subprocess.run([schemas, "--check"], cwd=repo, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def test_demo_race_catches_a_stale_section_and_rewrites_it(self):
        repo = self.copy()
        demo = devprog.program("demo_race")
        build = str(BIN.resolve())
        readme = os.path.join(repo, "README.md")
        with open(readme, "rb") as f:
            committed = f.read()
        with open(readme, "wb") as f:
            f.write(committed.replace(b"# exit status 5", b"# exit status 6", 1))
        p = subprocess.run([demo, "--build", build, "--check"], cwd=repo, capture_output=True, text=True)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("README.md's generated section is not what the script prints", p.stderr)
        p = subprocess.run([demo, "--build", build, "--update-readme"], cwd=repo, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        with open(readme, "rb") as f:
            self.assertEqual(f.read(), committed)
        p = subprocess.run([demo, "--build", build, "--check"], cwd=repo, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertFalse(os.path.exists(os.path.join(repo, "build", ".demo-race.tmp")))
        p = subprocess.run([demo, "--build", "build", "--check"], cwd=repo, capture_output=True, text=True)
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertIn("usage:", p.stderr)

    def test_the_bakers_refuse_a_directory_that_is_not_absolute_and_normal(self):
        for bad in ["relative/dir", "/", "/a/../b", '/a"b', "/a/./b", "/a/", "///a"]:
            p = devprog.call("variant", "--cancho", self.cancho, "--tool", "seek", "--root", bad, "--out", self.tmp.name)
            self.assertEqual(p.returncode, 1, (bad, p.stdout + p.stderr))
            self.assertIn("variant: --root must be an absolute, normalised directory other than /", p.stderr)
            p = devprog.call("run_build", "--cancho", self.cancho, "--programs", bad, "--out", os.path.join(self.tmp.name, "never"))
            self.assertEqual(p.returncode, 1, (bad, p.stdout + p.stderr))
            self.assertIn("run_build: --programs must be an absolute, normalised directory other than /", p.stderr)
        for bad in ["relative/dir", "/", '/a"b', "/a/./b"]:
            p = devprog.call("mcp", "build", "--cancho", self.cancho, "--bin", bad, "--out", os.path.join(self.tmp.name, "never"))
            self.assertEqual(p.returncode, 1, (bad, p.stdout + p.stderr))
            self.assertIn("mcp: --bin must be an absolute, normalised directory other than /", p.stderr)

    def test_run_build_refuses_a_source_that_does_not_name_the_default(self):
        repo = self.copy()
        source = os.path.join(repo, "tools", "run", "run.cho")
        with open(source) as f:
            text = f.read()
        with open(source, "w") as f:
            f.write(text.replace(devprog.PROGRAMS_DEFAULT, "/elsewhere"))
        p = subprocess.run([devprog.program("run_build"), "--cancho", self.cancho, "--programs", "/srv/p",
                            "--out", os.path.join(repo, "run")], cwd=repo, capture_output=True, text=True)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("run_build: the source does not name /opt/cancho-tools/programs; nothing to bake", p.stderr)
        self.assertFalse(os.path.exists(os.path.join(repo, ".run.src")))

    def test_both_refuse_a_compiler_that_is_not_an_absolute_path(self):
        for program in (self.manifest, self.package):
            p = subprocess.run([program, "--cancho", "cancho", "--check"], cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
            self.assertIn("usage:", p.stderr)


if __name__ == "__main__":
    unittest.main()
