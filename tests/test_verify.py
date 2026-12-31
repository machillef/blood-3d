"""Check repository scope and the diff selector without compiling."""
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class Scope(unittest.TestCase):
    def test_engine_and_example_packages(self):
        # New games normally live in external workspaces. See AGENTS.md for exceptions.
        games = "starter lamplighter sunstone sunfin tempest studio anim_sandbox".split()
        packages = {"core", "app", "cli", "web", "pack", "studio"}
        packages.update(f"games/{game}{part}" for game in games for part in ("", "/rules", "/web"))
        workspace = (ROOT / "workspace.blood").read_text()
        self.assertCountEqual(re.findall(r'"([^"]+)"', workspace.split("members:", 1)[1]), packages)
        # The native build also discovers games outside the member list.
        self.assertCountEqual((p.parent.name for p in ROOT.glob("games/*/package.blood")), games)

    def test_toolchain_pins_agree(self):
        pin = re.search(r'toolchain: "([^"]+)"', (ROOT / "workspace.blood").read_text())[1]
        self.assertIn(f'toolchain: "{pin}"', (ROOT / "tests/quality/workspace.blood").read_text())
        for name in ("ci", "release"):
            self.assertIn(f"  BLOOD: {pin}", (ROOT / f".github/workflows/{name}.yml").read_text().splitlines())


class Selection(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        for name in ("tools", "app", "web", "games/starter", "docs"):
            (self.root / name).mkdir(parents=True)
        shutil.copy(ROOT / "tools/verify", self.root / "tools")
        (self.root / "app/main.blood").touch()
        (self.root / "web/host.js").touch()
        self.git("init", "-q", "-b", "main")
        self.git("add", ".")
        self.commit()
        self.git("switch", "-qc", "edit")

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.root, check=True)

    def commit(self):
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                 "-c", "commit.gpgsign=false", "commit", "-qm", "fixture")

    def plan(self):
        return subprocess.check_output(["tools/verify", "--changed", "main", "--plan"],
                                       cwd=self.root, text=True).strip()

    def test_union_includes_branch_index_worktree_and_untracked_changes(self):
        self.git("mv", "web/host.js", "docs/old.js")
        self.commit()
        self.assertEqual(self.plan(), "Selected: smoke")
        (self.root / "games/starter/scene.json").touch()
        self.git("add", "games")
        (self.root / "app/main.blood").unlink()
        self.assertEqual(self.plan(), "Selected: app games replay smoke template")
        (self.root / "new\ninput").touch()
        self.assertEqual(self.plan(), "Selected: blood model replay selection smoke template")

    def test_docs_only_and_unknown_base(self):
        (self.root / "docs/guide.md").touch()
        self.assertEqual(self.plan(), "Selected: none (no code changes)")
        run = subprocess.run(["tools/verify", "--changed", "missing", "--plan"],
                             cwd=self.root, capture_output=True)
        self.assertNotEqual(run.returncode, 0)

    def test_web_edit_rejects_a_stale_page_before_browser_startup(self):
        build = self.root / "tools/build-web.sh"
        build.write_text('#!/bin/sh\necho \'{"html":"dist/starter.html","htmlSha256":"stale"}\'\n')
        build.chmod(0o755)
        (self.root / ".gitignore").write_text("dist/\n")
        self.git("add", "tools", ".gitignore")
        self.commit()
        (self.root / "dist").mkdir()
        (self.root / "dist/starter.html").write_text("previous build")
        (self.root / "web/host.js").write_text("changed")
        run = subprocess.run(["tools/verify", "--changed", "HEAD"], cwd=self.root, capture_output=True, text=True)
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("offline Starter page", run.stderr)

    def test_fast_leaves_out_tests_that_need_a_built_program(self):
        build = self.root / "tools/build.sh"
        build.write_text('#!/bin/sh\necho "$@" > words\n')
        build.chmod(0o755)
        subprocess.run(["tools/verify", "--fast", "core/"], cwd=self.root, capture_output=True)
        self.assertEqual((self.root / "words").read_text(), "test --json core/ --skip-tag program\n")

    def test_studio_paths_select_studio_check(self):
        (self.root / "studio/ui").mkdir(parents=True)
        (self.root / "studio/src").mkdir()
        (self.root / "tests").mkdir(exist_ok=True)
        studio_paths = (
            "studio/ui/studio.js",
            "tools/blood-studio.sh",
            "studio/src/browser_tests.blood",
            "tools/anim-studio.sh",
            "tests/test_anim_studio.py",
        )
        for rel in studio_paths:
            path = self.root / rel
            path.write_text("x\n")
            self.assertEqual(self.plan(), "Selected: studio", f"Wrong selection for {rel}")
            path.unlink()


if __name__ == "__main__":
    unittest.main()
