"""Exercise the real diff selector without compiling or launching a browser."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


class Selection(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        for name in ("tools", "app", "web", "games/starter", "docs"):
            (self.root / name).mkdir(parents=True)
        shutil.copy(Path(__file__).resolve().parents[1] / "tools/verify", self.root / "tools")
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

    def test_studio_paths_select_studio_check(self):
        (self.root / "studio/ui").mkdir(parents=True)
        (self.root / "tests").mkdir(exist_ok=True)
        studio_paths = (
            "studio/ui/studio.js",
            "tools/blood-studio.sh",
            "tools/anim-studio.sh",
            "tests/test_studio_ui.py",
            "tests/test_anim_studio.py",
            "tests/verify_studio_smoke.mjs",
        )
        for rel in studio_paths:
            path = self.root / rel
            path.write_text("x\n")
            self.assertEqual(self.plan(), "Selected: studio", f"Wrong selection for {rel}")
            path.unlink()


if __name__ == "__main__":
    unittest.main()
