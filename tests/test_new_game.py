"""tools/new-game.sh, run in a copy that holds only what it touches."""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class NewGame(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.copy = Path(folder.name)
        (self.copy / "tools").mkdir()
        for name in ("tools/new-game.sh", "tools/new-game.blood", "tools/build.sh", "workspace.blood"):
            shutil.copy(ROOT / name, self.copy / name)
        shutil.copytree(ROOT / "games" / "starter", self.copy / "games" / "starter")

    def make(self, *args):
        return subprocess.run([str(self.copy / "tools" / "new-game.sh"), *args], capture_output=True, text=True)

    def test_makes_a_game_with_its_own_names(self):
        title = "Moon Runner: It's a starter 2!"
        done = self.make("moonrunner", title)
        self.assertEqual(done.returncode, 0, done.stderr)
        game = self.copy / "games" / "moonrunner"
        texts = [f.read_text() for f in game.rglob("*") if f.is_file()]
        self.assertEqual(len(texts), len([f for f in (self.copy / "games" / "starter").rglob("*") if f.is_file()]))
        self.assertFalse(any("starter" in t.replace(title, "").lower() for t in texts))
        self.assertEqual(json.loads((game / "scene.json").read_text())["name"], title)
        self.assertIn('"games/moonrunner", "games/moonrunner/rules", "games/moonrunner/web"', (self.copy / "workspace.blood").read_text())
        self.assertEqual((self.copy / "tools/build.sh").read_bytes(), (ROOT / "tools/build.sh").read_bytes())
        self.assertEqual(self.make("moonrunner", "Again").returncode, 1)

    def test_external_refuses_engine_and_nonempty_projects(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        target = Path(folder.name)
        (target / "notes").write_text("keep")
        for path in (self.copy / "inside", target):
            result = self.make("--external", path, "skier", "Skier")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("empty directory outside", result.stderr)
            self.assertFalse((path / "engine").exists())
        self.assertEqual((target / "notes").read_text(), "keep")
        subprocess.run(["git", "init", "-q", target], check=True)
        subprocess.run(["git", "-C", target, "add", "notes"], check=True)
        (target / "notes").unlink()
        result = self.make("--external", target, "skier", "Skier")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("empty index", result.stderr)
        self.assertFalse((target / "engine").exists())

    def test_refuses_and_changes_nothing(self):
        before = (self.copy / "workspace.blood").read_text()
        for args in [(), ("one",), ("Big", "X"), ("../up", "X"), ("std", "X"), ("core", "X"), ("match", "X"), ("starter", "X"), ("fine", 'a"b'), ("fine", "a/b")]:
            with self.subTest(args=args):
                self.assertEqual(self.make(*args).returncode, 1)
                self.assertEqual((self.copy / "workspace.blood").read_text(), before)
                self.assertEqual([d.name for d in (self.copy / "games").iterdir()], ["starter"])


if __name__ == "__main__":
    unittest.main()
