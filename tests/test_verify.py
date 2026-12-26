"""Selection and evidence checks without a browser or compiler."""
import os
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest

verify = runpy.run_path(str(Path(__file__).resolve().parents[1] / "tools/verify"))
select = verify["select"]


class Verification(unittest.TestCase):
    def test_arcane_assets_and_shared_runtime(self):
        asset = select(["games/arcane/art/hero.glb"])
        self.assertEqual(asset["games"], ["arcane"])
        self.assertTrue(asset["gaps"])
        self.assertFalse(asset["native"])
        for path in ["web/host/host.js", "core/src/play.blood", "pack/src/main.blood", "package.lock"]:
            plan = select([path])
            self.assertEqual(set(plan["games"]), set(verify["GAMES"]))
        self.assertTrue(select(["core/src/play.blood"])["native"])
        self.assertTrue(select(["web/src/shader.blood"])["renderer"])

    def test_unrelated_checks_do_not_hide_a_gap(self):
        plan = select(["games/arcane/rules/tables.blood", "tests/test_program.py"])
        self.assertTrue(any("games/arcane" in g for g in plan["gaps"]))
        unknown = select(["games/new/web/main.blood"])
        self.assertTrue(unknown["gaps"])
        self.assertTrue(unknown["native"] and unknown["renderer"])
        self.assertEqual(set(unknown["games"]), set(verify["GAMES"]))
        self.assertTrue(select(["unknown.ini"])["gaps"])
        self.assertEqual(select(["README.md"])["games"], [])
        self.assertTrue(select(["tests/removed.py"])["gaps"])
        changed = ["games/arcane/verify.mjs", "games/arcane/golden/road.png"]
        self.assertEqual(select(changed)["review_expectations"], changed)

    def test_diff_and_inputs_include_dirty_files_and_renames(self):
        with tempfile.TemporaryDirectory() as temp:
            self.addCleanup(os.chdir, Path.cwd())
            os.chdir(temp)
            def git(*args):
                subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.org",
                                "-c", "commit.gpgsign=false", *args], check=True)
            git("init", "-q")
            Path("old").write_text("one")
            Path("dirty").write_text("before")
            git("add", ".")
            git("commit", "-qm", "base")
            git("mv", "old", "new")
            git("commit", "-qm", "rename")
            before = verify["fingerprint"]()
            Path("staged").touch()
            git("add", "staged")
            Path("dirty").write_text("after")
            Path("new asset").touch()
            self.assertEqual(verify["changes"]("HEAD^"), ["dirty", "new", "new asset", "old", "staged"])
            self.assertNotEqual(verify["fingerprint"](), before)
            after = verify["fingerprint"]()
            Path("new asset").write_text("different")
            self.assertNotEqual(verify["fingerprint"](), after)
