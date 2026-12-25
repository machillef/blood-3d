"""tools/new-game.sh, run in a copy that holds only what it touches."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def copy(tmp_path):
    (tmp_path / "tools").mkdir()
    for name in ("tools/new-game.sh", "tools/build.sh", "workspace.blood"):
        shutil.copy(ROOT / name, tmp_path / name)
    shutil.copytree(ROOT / "games" / "starter", tmp_path / "games" / "starter")
    return tmp_path


def make(copy, *args):
    return subprocess.run([str(copy / "tools" / "new-game.sh"), *args], capture_output=True, text=True)


def test_makes_a_game_with_its_own_names(copy):
    done = make(copy, "moonrunner", "Moon Runner: It's 2!")
    assert done.returncode == 0, done.stderr
    game = copy / "games" / "moonrunner"
    texts = [f.read_text() for f in game.rglob("*") if f.is_file()]
    assert len(texts) == len([f for f in (copy / "games" / "starter").rglob("*") if f.is_file()])
    assert not any("starter" in t.lower() for t in texts)
    assert json.loads((game / "scene.json").read_text())["name"] == "Moon Runner: It's 2!"
    assert '"games/moonrunner", "games/moonrunner/rules", "games/moonrunner/web"' in (copy / "workspace.blood").read_text()
    assert " moonrunner:moonrunner;" in (copy / "tools" / "build.sh").read_text()
    assert make(copy, "moonrunner", "Again").returncode == 1


@pytest.mark.parametrize("args", [(), ("one",), ("Big", "X"), ("../up", "X"), ("std", "X"), ("core", "X"), ("match", "X"), ("starter", "X"), ("fine", 'a"b'), ("fine", "a/b")])
def test_refuses_and_changes_nothing(copy, args):
    before = (copy / "workspace.blood").read_text()
    assert make(copy, *args).returncode == 1
    assert (copy / "workspace.blood").read_text() == before
    assert [d.name for d in (copy / "games").iterdir()] == ["starter"]
