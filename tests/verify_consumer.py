"""Build the current Git commit as a dependency, outside the engine tree.

Add --browser for the WebGL2 and storage fixture. Use a system temp directory
outside the engine. The engine scripts themselves never edit the source checkout.
"""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import zlib

import test_program as program
from verify_installer import verify_installer
from test_program import ROOT, board, png

def check_share(play, env):
    """A player holds a real key in the window. The agent sees it, takes over and repeats it."""
    def player(*words):
        return subprocess.check_output(["xdotool", *map(str, words)], env=env, text=True, timeout=30).split()

    opened = play(share=True, **{"from": 0})
    assert isinstance(opened, dict), opened
    assert opened["live"]["shared"] and opened["live"]["tick"] == 1, opened["live"]
    window = player("search", "--sync", "--onlyvisible", "--name", "Probe")[-1]
    player("windowfocus", window, "mousemove", 640, 500, "keydown", "d")
    time.sleep(4)
    player("keyup", "d")
    time.sleep(1)
    seen = play(share=True)
    assert isinstance(seen, dict), seen
    events = [e[1:3] for e in seen["live"]["player"]["events"]]
    assert ["key_down", 100] in events and ["key_up", 100] in events, seen["live"]
    assert not seen["live"]["restarted"] and seen["frames"][0]["game"] != opened["frames"][-1]["game"], seen
    # The game went on by itself. Now the agent plays, and a key of the player no longer counts.
    time.sleep(1)
    done = threading.Event()

    def interfere():
        while not done.is_set():
            player("key", "--delay", 5, "a", "click", 1)

    hands = threading.Thread(target=interfere)
    hands.start()
    turn = [{"key": "w", "ticks": 1} for _ in range(15)]
    try:
        took = play(*turn)
        free = play({"ticks": 20})
    finally:
        done.set()
        hands.join()
    assert isinstance(took, dict) and isinstance(free, dict), (took, free)
    assert took["frames"][-1]["game"] != took["frames"][0]["game"], "the agent's own keys count"
    start = took["live"]["from"]
    assert took["live"]["player"]["ticks"] > 0 and "shared" not in took["live"], took["live"]
    repeated = play(*turn, {"ticks": 20}, **{"from": start})
    assert isinstance(repeated, dict), repeated
    assert repeated["live"]["same"] is True, "the player's input repeats exactly"
    assert [repeated["frames"][i]["game"] for i in (-2, -1)] == [took["frames"][-1]["game"], free["frames"][-1]["game"]]


def check_upgrade(program, project, folder):
    """A game moves to a newer engine, and stays on the old one when the new one fails."""
    # A copy, since the engine's own build replaces the library this program has open.
    tool = Path(folder) / "installed"
    tool.mkdir()
    for name in ("blood-3d", "libwgpu_native.so"):
        shutil.copy2(project / "build" / name, tool)
    newer = Path(folder) / "newer"

    def git(where, *words):
        return subprocess.check_output(["git", "-C", where, "-c", "user.name=t", "-c", "user.email=t@example.com", *words], text=True).strip()

    def upgrade(ok):
        ran = subprocess.run([tool / "blood-3d", "upgrade"], cwd=project, text=True, capture_output=True, timeout=1800)
        assert ran.returncode == (0 if ok else 1), (ran.stdout, ran.stderr)
        return json.loads(ran.stdout)

    engine = project / "engine"
    old, origin, lock = git(engine, "rev-parse", "HEAD"), git(engine, "remote", "get-url", "origin"), (project / "package.lock").read_bytes()
    git(project, "add", "game", "engine", "package.lock", "workspace.blood")
    git(project, "commit", "-qm", "Start")
    subprocess.run(["git", "clone", "-q", "--no-local", engine, newer], check=True)
    git(newer, "checkout", "-qB", "main")
    git(newer, "commit", "-q", "--allow-empty", "-m", "Newer")
    git(engine, "remote", "set-url", "origin", f"file://{newer}")
    try:
        moved = upgrade(True)
        assert moved["from"] == old and moved["engine"] == git(newer, "rev-parse", "HEAD") == git(engine, "rev-parse", "HEAD"), moved
        assert moved["engine"] in git(project, "ls-files", "-s", "engine")
        assert "changes" in upgrade(False)["error"]["says"], "an uncommitted engine is not moved again"
        git(project, "commit", "-qam", "Newer engine")
        assert "already" in upgrade(True)["next"]
        # A clone without its submodule: Git in the empty folder would find the game itself.
        bare = Path(folder) / "bare"
        subprocess.run(["git", "clone", "-q", project, bare], check=True)
        before = git(bare, "symbolic-ref", "HEAD")
        ran = subprocess.run([tool / "blood-3d", "upgrade"], cwd=bare, text=True, capture_output=True, timeout=60)
        assert ran.returncode == 1 and "not checked out" in ran.stdout, ran.stdout
        assert git(bare, "symbolic-ref", "HEAD") == before
        (newer / "core/src/json.blood").write_text("broken")
        git(newer, "commit", "-qam", "Broken")
        failed = upgrade(False)["error"]
        assert "check failed" in failed["says"] and "back on" in failed["hint"], failed
        assert git(engine, "rev-parse", "HEAD") == moved["engine"] and git(project, "status", "--porcelain", "-uno") == ""
    finally:
        git(engine, "remote", "set-url", "origin", origin)
        git(engine, "checkout", "-q", "--detach", old)
        (project / "package.lock").write_bytes(lock)
        git(project, "add", "engine", "package.lock")


def check_trace():
    """Follow a press across a modal, then take the same turn from a held pointer."""
    point = [640, 372]
    start = [dict(key="v", ticks=1), dict(key="Tab", ticks=1), dict(down=point, ticks=2)]
    finish = [dict(up=point, ticks=1), dict(down=point, ticks=1), dict(up=point, ticks=1)]
    omit = [start[-1], finish[0], dict(ticks=2)]
    # The omitted gesture left the valve open. Fill the budget with heat changes before venting.
    overflow = [dict(ticks=32), dict(key="v", ticks=1)]
    inputs = [dict(pointer=point, button=2, ticks=1), dict(move=point, wheel=-120, ticks=1),
              dict(key="Home", ticks=1), dict(pointer=point, ticks=1)]
    calls = [("play", dict(live=True, trace=True, actions=actions, **options))
             for actions, options in [(start, {}), (finish, {}), (finish, {"from": 4}),
                                      (omit, {"from": 2}), (overflow, {}), (inputs, {"compact": True})]]
    # One process timeout covers six rendered turns and two rewinds on software WebGL.
    results = program.mcp(calls, timeout=240)
    for result in results:
        assert not result.get("isError"), result["content"][0]
    first, second, rewind, branch, long_turn, controls = [json.loads(r["content"][0]["text"]) for r in results]
    last, = controls["frames"]
    assert (last["game"]["right"], last["game"]["scroll"], last["game"]["clicks"]) == (1, -120, 2), last
    trace = controls["trace"]
    assert [e["button"] for e in trace["pointers"]] == [2, 2, 0, 0]
    # Both edges arrive before the tick. Only the press caused the game action.
    press, release = trace["pointers"][-2:]
    opened, = [e for e in trace["changes"] if e["field"] == "pressure"]
    assert press["tick"] == release["tick"] and opened["inputId"] == press["id"] == release["pressId"]
    assert [e["code"] for e in controls["trace"]["keys"]] == ["Home", "Home"]
    assert len(json.loads(Path(controls["sequence"]["report"]).read_text())["frames"]) == 5
    a, b = first["trace"], second["trace"]
    assert not second["live"]["restarted"] and rewind["live"]["same"] and rewind["trace"] == b
    assert b["replay"] == {"trace": True, "actions": start + finish}
    assert b["htmlSha256"] == hashlib.sha256(Path("dist/probe.html").read_bytes()).hexdigest()
    assert b["replaySha256"] == second["sequence"]["replay_sha256"] and a["seed"] == "1"
    assert not a["dropped"] and not b["dropped"]
    down, up, pick, release = a["pointers"] + b["pointers"]
    assert (down["type"], down["tick"], down["consumer"], down["gameModal"]) == ("pointerdown", 2, "canvas", "")
    assert (up["type"], up["tick"], up["gameModal"], up["menu"]) == ("pointerup", 4, "valve", "Pressure")
    assert down["focus"] == "#quality" and up["focus"] == "body"
    assert up["captured"] and up["target"] == down["target"] == "#gl" and up["underLabel"] == "Vent"
    assert pick["targetLabel"] == "Vent" and pick["target"] == up["under"]
    assert pick["consumer"] == "hud" and pick["key"] == 118 and pick["defaultPrevented"]
    assert release["consumer"] == "window" and release["target"] == "#gl" and not release["gameModal"]
    assert [(c["tick"], c["accepted"], c["reason"]) for c in a["commands"] + b["commands"]] == [
        (1, False, "already safe"), (6, True, "under pressure")]
    assert [(n["winner"], n["priority"], n["other"], n["outcome"]) for n in a["notices"]] == [
        ("Vent now", 9, "Already safe", "displaced"), ("Vent now", 9, "Energy low", "suppressed")]
    assert [(d["tick"], d["source"], d["recipient"], d["amount"], d["cause"]) for d in a["damage"]] == [
        (3, "coil", "probe", 2, "heat"), (3, "pump", "probe", 3, "surge")]
    press, lift, tab, back = a["keys"]
    assert press["code"] == "KeyV" and lift["pressId"] == press["id"] == a["commands"][0]["inputId"]
    assert tab["code"] == "Tab" and back["pressId"] == tab["id"] and back["target"] == "#quality"
    assert any(f["target"] == "#quality" and f["duringId"] == tab["id"] for f in a["focus"])
    assert up["pressId"] == down["id"] and release["pressId"] == pick["id"]
    assert [d["inputId"] for d in a["damage"]] == ["autonomous", down["id"]]
    assert [n["inputId"] for n in a["notices"]] == [down["id"], "unknown"]
    earlier, heating, closed, cooled = b["changes"]
    assert earlier["inputId"] == heating["inputId"] == down["id"]  # The press is in the preceding call.
    assert heating["tick"] == closed["tick"] == 6 and closed["inputId"] == pick["id"] != down["id"]
    assert closed["parentId"] == b["commands"][0]["id"] and cooled["parentId"] == closed["id"]
    assert cooled["inputId"] == pick["id"] and cooled["after"] == second["frames"][-1]["game"]["heat"]
    c = branch["trace"]
    assert branch["live"]["same"] and branch["frames"][-1]["game"]["pressure"]
    assert c["prefixActions"] == 2 and c["windowActions"] == 3 and c["pointers"][0]["id"] == down["id"]
    assert c["commands"] == [] and c["coverage"]["commands"] == dict(status="complete", count=0, dropped=0)
    partial = long_turn["trace"]
    assert not long_turn["live"]["restarted"] and partial["from"] == c["to"]
    assert not long_turn["frames"][-1]["game"]["pressure"] and partial["commands"] == []
    assert partial["coverage"]["commands"] == dict(status="partial", count=0, dropped=1)
    assert partial["coverage"]["changes"] == dict(status="partial", count=32, dropped=2) and partial["dropped"] == 3
    assert partial["coverage"]["damage"]["status"] == "complete"
    frames = first["frames"]
    assert frames[-1]["banner"] == "Vent now" and [f["game"]["energy"] for f in frames] == [12, 12, 12, 7]
    assert frames[-1]["game"]["pressure"] and not second["frames"][-1]["game"]["pressure"]


def check_live(program, steps, won, part):
    """One MCP server keeps a game open, shares it with a player and brings it back after a code change."""
    # A screen of its own, so that the shared window never opens on a desktop.
    screen = subprocess.Popen(["Xvfb", "-displayfd", "1", "-screen", "0", "1920x1080x24", "-nolisten", "tcp"],
                              stdout=subprocess.PIPE, text=True)
    env = {**os.environ, "DISPLAY": ":" + screen.stdout.readline().strip(), "B3D_SOFTWARE": "1"}
    env.pop("WAYLAND_DISPLAY", None)
    server = subprocess.Popen([program.PROGRAM, "mcp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env=env)
    ids = iter(range(1, 1000))

    def ask(method, params):
        number = next(ids)
        server.stdin.write(json.dumps({"jsonrpc": "2.0", "id": number, "method": method, "params": params}) + "\n")
        server.stdin.flush()
        # A play call ends within 180 seconds. Killing the server ends the read.
        timer = threading.Timer(240, server.kill)
        timer.start()
        try:
            line = server.stdout.readline()
        finally:
            timer.cancel()
        assert line, f"no answer to {method}"
        answer = json.loads(line)
        assert answer["id"] == number, answer
        return answer["result"]

    def play(*actions, **more):
        result = ask("tools/call", {"name": "play", "arguments": {"live": True, **({"actions": list(actions)} if actions else {}), **more}})
        text = result["content"][0]["text"]
        if result.get("isError"):
            return text
        assert result["content"][1]["mimeType"] == "image/jpeg", text
        return json.loads(text)

    rules = Path("game/rules/play.blood")
    source = rules.read_text()
    page = Path("dist/probe.html")
    built = page.read_bytes()
    try:
        ask("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"}})
        server.stdin.write('{"jsonrpc":"2.0","method":"notifications/initialized"}\n')
        first = play(steps[0])
        assert "trace" not in first and "trace" not in json.loads(Path(first["sequence"]["report"]).read_text())
        assert first["live"] == {"from": 0, "tick": 60, "restarted": True}, first["live"]
        if part != "live":
            check_share(play, env)
        if part == "share":
            return
        if part == "all":
            play(steps[0], **{"from": 0})
        second = play(steps[1])
        assert second["live"] == {"from": 60, "tick": 185, "restarted": False}, second["live"]
        assert second["frames"][0]["game"] == first["frames"][-1]["game"], second
        # The same input in separate calls ends like the input in one call.
        third = play(*steps[2:4])
        assert third["frames"][-1]["tick"] == 435 and third["frames"][-1]["game"] == won, third
        report = json.loads(Path(third["sequence"]["report"]).read_text())
        assert [f["tick"] for f in report["frames"]] == [185, 310, 435]
        assert report["actions"] == steps[:4] and report["from"] == 185, report["actions"]
        checked = ask("tools/call", {"name": "sequence", "arguments": third["sequence"]})
        assert json.loads(checked["content"][0]["text"])["errors"] == 0, checked
        # A mistake costs only its own call.
        assert "Expected one visible button" in play({"click": "No such button", "ticks": 1})
        again = play({"ticks": 1})
        assert again["live"] == {"from": 435, "tick": 436, "restarted": True, "same": True}, again["live"]
        # Back in time, also into changed rules.
        back = play(*steps[2:4], **{"from": 185})
        assert back["live"] == {"from": 185, "tick": 435, "restarted": True, "same": True}, back["live"]
        assert back["frames"][-1]["game"] == won, back
        play({"ticks": 1}, **{"from": 185})
        scene = Path("game/scene.json")
        view = scene.read_bytes()
        moved = json.loads(view)
        moved["sun"] = {**moved.get("sun", {}), "azimuth": 10}
        moved["nodes"].append({"id": "extra", "position": [0, 30, 0], "shape": {"kind": "box"}, "allow": ["floating"]})
        scene.write_text(json.dumps(moved))
        try:
            other = play({"ticks": 1}, **{"from": 185})
        finally:
            scene.write_bytes(view)
        assert other["live"]["same"] is False and other["frames"][0]["game"] == second["frames"][-1]["game"], other
        assert play(*steps[2:4], **{"from": 185})["live"]["same"] is False, "compared with the changed scene"
        speed = re.search(r"const SPEED: f32 = ([0-9.]+)", source)
        assert speed, "the generated game names its speed"
        rules.write_text(source.replace(speed[0], f"const SPEED: f32 = {float(speed[1]) / 2}"))
        changed = play({"ticks": 1}, **{"from": 185})
        assert changed["live"]["same"] is False and changed["frames"][0]["game"] != second["frames"][-1]["game"], changed
        assert "from must be 0 to 186" in play({"ticks": 1}, **{"from": 187})
    finally:
        profiles = list(Path(os.environ.get("TMPDIR", "/tmp")).glob(f"b3d-chrome-{server.pid}-*"))
        # Later checks compare this page with the native program built from the same rules.
        rules.write_text(source)
        page.write_bytes(built)
        server.stdin.close()
        ended = server.wait(20)
        screen.kill()
        screen.communicate()
        assert ended == 0
        assert len(profiles) == 1, profiles
        assert not profiles[0].exists(), "the browser and its profile are gone with the server"


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--browser", nargs="?", const="all", choices=("all", "play", "explore", "live", "share", "trace", "host"),
                    help="add the browser checks, or run one part of them without the headless checks")
args = parser.parse_args()
headless = args.browser in (None, "all")
if not __debug__:
    raise RuntimeError("Run this check with Python assertions enabled")
os.environ.pop("B3D_DIR_ONLY", None)
os.environ.pop("B3D_TARGET", None)
os.environ["BLOOD_NO_VERDICT_CACHE"] = "1"

with tempfile.TemporaryDirectory() as folder:
    project = Path(folder) / "New game"
    # Blood keeps a store per workspace path. Delete this one with its workspace.
    os.environ["BLOOD_DB"] = str(Path(folder) / "store")
    subprocess.run([ROOT / "tools/new-game.sh", "--external", project, "probe", "Probe"], check=True)
    os.chdir(project)

    def run(*cmd):
        subprocess.run(cmd, check=True)

    head = subprocess.check_output(["git", "-C", ROOT, "rev-parse", "HEAD"])
    assert subprocess.check_output(["git", "-C", "engine", "rev-parse", "HEAD"]) == head
    assert subprocess.check_output(["git", "ls-files", "-s", "engine"]).startswith(b"160000 " + head.strip())
    lock = Path("package.lock").read_bytes()
    run("./build.sh", "restore")
    if headless:
        run("./build.sh", "check")
        run("./build.sh", "test")
        # Blood probes the compiler before deciding whether it can reuse native objects.
        for flags in (["-v"], ["-v", "--target=x86_64-unknown-linux-gnu"]):
            subprocess.run(["engine/tools/cc", *flags], check=True, capture_output=True,
                           env={**os.environ, "B3D_CC": os.environ.get("BLOOD_CC", "clang")})
    run("./build.sh", "cli")
    if headless:
        verify_installer(project)
        check_upgrade(program, project, folder)
    program.PROGRAM = "build/blood-3d"

    def call(name, **params):
        result, = program.mcp([(name, params)])
        assert not result.get("isError"), result
        return json.loads(result["content"][0]["text"])

    scene = "game/scene.json"
    if headless:
        # A new client can load the workflows from the binary without installing skill files.
        def rpc(*requests):
            meta = {"io.modelcontextprotocol/protocolVersion": "2026-07-28",
                    "io.modelcontextprotocol/clientCapabilities": {}}
            lines = [json.dumps({"jsonrpc": "2.0", "id": i, "method": method,
                                 "params": {"_meta": meta, **params}})
                     for i, (method, params) in enumerate(requests)]
            result = subprocess.check_output([program.PROGRAM, "mcp"], text=True, timeout=15,
                                             input="\n".join(lines) + "\n")
            answers = [json.loads(line) for line in result.splitlines()]
            assert [a["id"] for a in answers] == list(range(len(requests)))
            return answers

        discover, listing, files, tools = [a["result"] for a in rpc(
            ("server/discover", {}), ("skills/list", {}), ("resources/list", {}), ("tools/list", {}))]
        assert "2026-07-28" in discover["supportedVersions"]
        assert "resources" in discover["capabilities"]
        assert discover["capabilities"]["extensions"]["io.modelcontextprotocol/skills"] == {}
        assert all(r["resultType"] == "complete" and r["cacheScope"] == "public" and r["ttlMs"] >= 0
                   for r in (discover, listing, files, tools))
        names = {item["name"] for item in tools["tools"]}
        workflows = {"game": ("guide", "play", "sequence"), "model": ("inspect", "audit", "filmstrip"),
                     "scene": ("edit", "validate", "render")}
        assert sorted(s["frontmatter"]["name"] for s in listing["skills"]) == sorted(workflows)
        assert {f["uri"] for f in files["resources"]} == {s["uri"] for s in listing["skills"]}
        for entry in listing["skills"]:
            name = entry["frontmatter"]["name"]
            uri = entry["uri"]
            assert uri == f"skill://blood-3d/{name}/SKILL.md"
            get, read = rpc(("skills/get", {"uri": uri}), ("resources/read", {"uri": uri}))
            assert get["result"]["skill"] == entry
            content, = read["result"]["contents"]
            assert content["uri"] == uri and content["mimeType"] == "text/markdown"
            body = content["text"]
            assert body.startswith(f"---\nname: {name}\ndescription: {entry['frontmatter']['description']}\n---\n")
            assert all(tool in names and f"`{tool}`" in body for tool in workflows[name])
            if name == "game":
                assert body.index("`guide`") < body.index("`playEnabled`") < body.index("`play`")
            raw = body.encode()
            assert entry["resources"] == [{"uri": uri, "size": len(raw), "digest": "sha256:" + hashlib.sha256(raw).hexdigest()}]
        for error in rpc(("skills/get", {"uri": "skill://blood-3d/unknown/SKILL.md"}),
                         ("resources/read", {"uri": Path("package.lock").resolve().as_uri()}),
                         ("resources/read", {"uri": "skill://blood-3d/game/../scene/SKILL.md"})):
            assert error["error"]["code"] == -32602
        unsupported, incomplete = rpc(
            ("server/discover", {"_meta": {"io.modelcontextprotocol/protocolVersion": "2099-01-01"}}),
            ("skills/list", {"_meta": {"io.modelcontextprotocol/protocolVersion": "2026-07-28"}}))
        assert unsupported["error"]["code"] == -32022 and incomplete["error"]["code"] == -32602

        guide = call("guide", topic="project")
        assert guide == program.cli("guide", "--topic", "project")
        assert guide["playEnabled"] and guide["sceneLoaded"] and not guide["missing"]
        assert "trace:true" in guide["start"] and "live.from" in guide["start"]
        assert any("standing still loses" in name for name in guide["ruleTests"])
        try:
            Path("package.lock").write_text("Lock { deps: [] }\n")
            stale = call("guide", topic="project")
            assert not stale["playEnabled"] and "package.lock" in stale["start"], stale
            answer, = program.mcp([("play", {"test": "standing still"})])
            assert answer["isError"] and "play_unavailable" in answer["content"][0]["text"]
        finally:
            Path("package.lock").write_bytes(lock)
        for invalid in ({"actions": []}, {"actions": [{"ticks": 1, "eval": "noop"}]},
                        {"actions": [{"ticks": 1, "click": "a", "key": "a"}]},
                        {"actions": [{"ticks": 1, "pointer": [1280, 720]}]},
                        {"keys": "3 a", "at": [2, 1]}, {"script": "../outside.keys", "at": [0, 1]},
                        {"test": "standing still", "keys": "1"}):
            answer, = program.mcp([("play", invalid)])
            assert answer["isError"], answer
        assert call("play", test="not an existing game test")["status"] == "inconclusive"
        selected = call("play", test="standing still loses")
        assert selected["status"] == "passed" and selected["counts"]["executed"] == 1, selected
        # A computer without Clang gets the fix, not an inconclusive test.
        answer, = program.mcp([("play", {"test": "standing still loses"})], env=dict(os.environ, BLOOD_CC="/missing/clang"))
        assert answer["isError"] and "Install the packages clang and lld" in answer["content"][0]["text"], answer
        assert selected["workspace"]["revision"] == head.decode().strip()
        assert selected["workspace"]["lockSha256"] == hashlib.sha256(lock).hexdigest()
        # Reuse the consumer's fresh binary for the headless CLI/MCP regression.
        subprocess.run([ROOT / "tools/build.sh", "test", "core/src/doors_tests.blood", "-k", "program: sequence"],
                       env={**os.environ, "B3D": str(Path(program.PROGRAM).resolve()), "BLOOD_NO_VERDICT_CACHE": "1",
                            # Blood keeps a store per workspace, and this is not the game's.
                            "BLOOD_DB": os.environ["BLOOD_DB"] + "-engine"}, check=True)
        before = Path(scene).read_bytes()
        valid, duplicate = program.mcp([("validate", {"scene": scene}), ("add", {"scene": scene, "id": "hero"})])
        checked = program.cli("validate", scene)
        assert checked["errors"] == checked["warnings"] == 0, checked
        assert checked == json.loads(valid["content"][0]["text"])
        error = program.cli("add", scene, "--id", "hero", ok=False)
        assert error["error"]["code"] == "id_taken" and duplicate["isError"]
        assert error == json.loads(duplicate["content"][0]["text"]) and Path(scene).read_bytes() == before
    # Round-trip a procedural GLB through the public tools and both packages.
    program.cli("open", "build/marker.json", "--new")
    program.cli("add", "build/marker.json", "--id", "marker", "--shape",
                '{"kind":"cylinder","radius":0.24,"height":1.4}', "--material", '{"color":"#278eaf"}')
    program.cli("export", "build/marker.json", "--out", "game/marker.glb")
    assert program.cli("audit", "game/marker.glb")["pass"]
    added = program.cli("add", scene, "--id", "beacon", "--position", "[-6,0,0]",
                        "--shape", '{"kind":"model","file":"marker.glb"}')
    assert added["errors"] == added["warnings"] == 0, added
    if headless:
        # A different, valid GLB at the old relative path would pass validation.
        copy = Path("../copy")
        program.cli("export", scene, "--out", copy / "game/marker.glb")
        (copy / "deep").mkdir()
        link = Path("build/linked")
        link.symlink_to((copy / "deep").resolve())
        original = program.cli("inspect", scene, "--node", "beacon")
        program.cli("save", scene, "--to", copy / "relative.json")
        call("save", scene=scene, to=str(copy.resolve() / "absolute.json"))
        program.cli("save", scene, "--to", link / "linked.json")
        for saved in (copy / "relative.json", copy / "absolute.json", copy / "deep/linked.json"):
            reopened = program.cli("inspect", saved, "--node", "beacon")
            model = Path(reopened["nodes"][0]["shape"]["file"])
            assert not model.is_absolute() and (saved.parent / model).samefile("game/marker.glb"), model
            assert reopened["bounds"] == original["bounds"] and reopened["triangles"] > 0, reopened
    run("./build.sh")
    keys = "60 a, 125 w, 125 d, 125 s"
    won = json.loads(subprocess.check_output(["build/probe", "--keys", keys]))
    assert won["tick"] == 435 and won["game"]["phase"] == "won" and won["game"]["gems"] == 4, won
    run("./build.sh", "web")
    page = Path("dist/probe.html")
    original = page.read_bytes()
    if headless:
        html = Path("dist/probe.html").read_text()
        bundle = json.loads(html.split('id="b3d-bundle">', 1)[1].split("</script>", 1)[0])
        for name, payload in {"game.wasm": bundle["wasm"], **bundle["files"]}.items():
            decoded = base64.b64decode(payload, validate=True)
            data = zlib.decompress(decoded) if bundle["deflate"] else decoded
            assert data == (Path("dist/probe") / name).read_bytes(), name
        wasm = Path("build/probe.wasm").read_bytes()
        assert wasm.startswith(b"\0asm") and Path("dist/probe/game.wasm").read_bytes() == wasm
        assert set(bundle["files"]) == {"scene.json", "art/marker.glb"}
        assert Path("game/marker.glb").read_bytes() == Path("dist/probe/art/marker.glb").read_bytes()

        # A repack must either publish this edit or fail without changing either output.
        marker = Path("game/marker.glb")
        source, model = Path(scene).read_bytes(), marker.read_bytes()

        def outputs():
            return {path: hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
                    for path in Path("dist").rglob("*")}

        def repack(error=None, **env):
            previous = outputs()
            p = subprocess.run(["./build.sh", "web", "--repack"], env={**os.environ, **env},
                               capture_output=True, text=True, timeout=60)
            assert not list(Path("dist").glob(".web-*")), p
            assert not error or outputs() == previous, p
            result = json.loads(p.stdout)
            if error:
                assert p.returncode == 1 and result["error"]["code"] == error, p
                return
            assert p.returncode == 0 and result["mode"] == "repack" and result["directory"] == "dist/probe", p
            if env.get("B3D_DIR_ONLY") == "1":
                assert result["html"] is None and result["htmlSha256"] is None and outputs()[page] == previous[page]
            else:
                assert result["html"] == str(page) and result["htmlSha256"] == outputs()[page]

        # Keep the old mtime and size for an edit. Also add an untracked source.
        for path in map(Path, ("game/rules/play.blood", "game/web/new.blood", "game/web/package.blood",
                               "workspace.blood", "package.lock", "build/probe.wasm", "build/b3d-pack")):
            old = path.read_bytes() if path.exists() else None
            if old is None:
                path.write_text("namespace probe_web\n")
            else:
                times = path.stat()
                path.write_bytes(old[:-1] + bytes([old[-1] ^ 1]))
                os.utime(path, ns=(times.st_atime_ns, times.st_mtime_ns))
            repack("stale_build")
            if old is None:
                path.unlink()
            else:
                path.write_bytes(old)
        repack("stale_build", BLOOD_CPU="changed")
        note = Path("dist/probe/notes.txt")
        note.write_text("keep")
        repack("collision")
        note.unlink()
        marker.unlink()
        repack("no_file")
        board(marker, pbrMetallicRoughness={"baseColorFactor": [1, 0, 0, 1]})
        edited = json.loads(source)
        edited["sun"]["intensity"] = 4.25
        Path(scene).write_text(json.dumps(edited))
        # Deliver the signal after the real rename, before the waiting shell resumes.
        shim = Path("build/mv")
        shim.write_text("""#!/bin/bash
set -e
if [[ ${2##*/} == "$STOP_AT" && $FAULT == fail ]]; then exit 1; fi
command -p mv "$@"
if [[ ${2##*/} == "$STOP_AT" ]]; then kill -s "$FAULT" "$PPID"; fi
""")
        shim.chmod(0o755)
        path = str(shim.parent.resolve()) + os.pathsep + os.environ["PATH"]
        repack("interrupted", PATH=path, STOP_AT="game", FAULT="TERM")
        repack("interrupted", PATH=path, STOP_AT="probe", FAULT="TERM")
        repack("interrupted", PATH=path, STOP_AT="game.html", FAULT="INT")
        repack("publish", PATH=path, STOP_AT="game.html", FAULT="fail")
        repack("interrupted", PATH=path, STOP_AT="game", FAULT="TERM", B3D_DIR_ONLY="1")
        # With no previous generation, rollback must leave both paths absent.
        Path("dist/probe").rename("dist/other")
        page.rename("dist/other.html")
        repack("interrupted", PATH=path, STOP_AT="game", FAULT="TERM")
        repack("interrupted", PATH=path, STOP_AT="game.html", FAULT="HUP")
        repack("publish", PATH=path, STOP_AT="game.html", FAULT="fail")
        Path("dist/other").rename("dist/probe")
        Path("dist/other.html").rename(page)
        repack(B3D_DIR_ONLY="1")
        assert json.loads(Path("dist/probe/scene.json").read_bytes())["sun"]["intensity"] == 4.25
        assert Path("dist/probe/art/marker.glb").read_bytes() == marker.read_bytes() != model
        repack()
        assert page.read_bytes() != original
        fast = outputs()
        run("./build.sh", "web")
        assert outputs() == fast
        Path(scene).write_bytes(source)
        marker.write_bytes(model)
        repack()
        assert page.read_bytes() == original
        assert Path("package.lock").read_bytes() == lock
        run("git", "-C", "engine", "diff", "--exit-code", "HEAD")
    steps = [dict(key=k, ticks=t) for k, t in zip("awds", [60, 125, 125, 125])]
    if args.browser in ("all", "play"):
        run("build/blood-3d", "capture", "dist/probe.html", "build/run",
            "--keys", keys, "--native", "build/probe", "--at", "0,60,185,310,435")
        report = json.loads(Path("build/run/report.json").read_text())
        assert report["htmlSha256"] == hashlib.sha256(original).hexdigest()
        assert report["nativeSha256"] == hashlib.sha256(Path("build/probe").read_bytes()).hexdigest()
        assert report["replaySha256"] == hashlib.sha256(keys.encode()).hexdigest() and report["checkpointSha256"] is None
        assert report["quality"] == "ultra"
        assert report["sceneSizes"] == [[2560, 1440]] * 5, report["sceneSizes"]
        assert report["cameraMatch"] and report["nativeMatch"] and report["frames"][-1]["game"] == won["game"]
        # A stale standalone page must never be replayed, even when the game sources are unchanged.
        page.write_bytes(b"stale")
        played = call("play", keys=keys, at=[0, 60, 185, 310, 435], inspect="hero", pairs=True, cue="phase",
                      panel={"name": "menu", "when": "won", "contains": "Victory"})
        assert played["input"] == "script" and played["frames"][-1]["game"] == won["game"], played
        assert played["sequence"]["html_sha256"] == hashlib.sha256(page.read_bytes()).hexdigest()
        assert played["sequence"]["replay_sha256"] == report["replaySha256"]
        played["sequence"]["actors"]["signal"] = {"node": "hero", "field": "phase", "when": "play"}
        reviewed = call("sequence", **played["sequence"])
        assert reviewed["errors"] == 0 and reviewed["actors"]["samples"] == 5, reviewed
        assert reviewed["actors"]["cue"]["weakest"]["changedPixels"] > 0, reviewed
        assert reviewed["actors"]["signal"]["least"]["matched"] > 0, reviewed
        steps += [dict(click="Play again", ticks=1), dict(move=[640, 360], ticks=1),
                  dict(pointer=[640, 360], ticks=1)]
        live = program.cli("play", "--actions", json.dumps(steps), "--trace")
        assert all(live["trace"][k] == "unknown" for k in ("seed", "commands", "notices", "damage"))
        assert live["trace"]["coverage"]["commands"]["status"] == "unknown"
        assert live["input"] == "page" and live["frames"][4]["game"] == won["game"], live
        assert any(c["name"].startswith("Play again") and not c["disabled"] for c in live["frames"][4]["controls"])
        assert live["frames"][5]["game"]["phase"] == "play" and live["frames"][5]["game"]["gems"] == 0
        assert live["frames"][-1]["recipient"] == "gl", live
        assert live["sequence"]["report"] != played["sequence"]["report"]
        preview, = program.mcp([("sequence", {**live["sequence"], "preview": 435})])
        assert preview["content"][1]["mimeType"] == "image/jpeg", preview["content"][0]
        # A state-only replay over an old directory must not endorse stale pictures.
        shutil.copytree("build/run", "build/before")
        compare = [sys.executable, "engine/tools/compare-frames.py", "build/before", "build/run", "--limit", "0"]
        run(*compare, "--matched")
        for key, other in [("replaySha256", "a" * 64), ("checkpointSha256", "c" * 64),
                           ("renderer", "other"), ("quality", "low"), ("sceneSizes", [[640, 360]] * 5)]:
            Path("build/run/report.json").write_text(json.dumps(report | {key: other}))
            failed = subprocess.run([*compare, "--matched", "--art"], capture_output=True, text=True)
            assert failed.returncode and f"matching {key}" in failed.stderr, failed
        # A changed sprite layer can leave the 3D pose and game state untouched.
        report["frames"][1]["sprite_hash"] = "0123456789abcdef"
        Path("build/run/report.json").write_text(json.dumps(report))
        failed = subprocess.run(compare, capture_output=True, text=True)
        assert failed.returncode and "frame 1 has a different sprite hash" in failed.stderr, failed
        run("build/blood-3d", "capture", "dist/probe.html", "build/run",
            "--keys", keys, "--states", "--at", "0,60,185,310,435", "--motion", "reduced", "--quality", "medium", "--native", "build/probe")
        reduced = json.loads(Path("build/run/report.json").read_text())
        assert reduced["quality"] == "medium"
        assert reduced["motion"] == "reduced" and reduced["nativeMatch"] and reduced["cameraMatch"]
        assert all(f["reducedMotion"] for f in reduced["frames"])
        assert [f["game"] for f in reduced["frames"]] == [f["game"] for f in report["frames"]]
        failed = subprocess.run(compare, capture_output=True, text=True)
        assert failed.returncode and "was not captured in this run" in failed.stderr, failed
    if args.browser in ("all", "explore"):
        retry = call("play", actions=[{"ticks": 300}], explore={"steps": 1}, states=True,
                     progress={"click": "Play again", "field": "phase", "from": "lost", "to": "play", "within": 4})
        assert retry["states"] and "sequence" not in retry and not list(Path(retry["report"]).parent.rglob("*.png"))
        assert [f["game"]["phase"] for f in retry["frames"]] == ["play", "lost", "play"], retry
        assert retry["replay"]["actions"][1] == {"click": "Play again", "ticks": 1}, retry
        assert "phase" in retry["frames"][2]["transition"]["fields"], retry
        check = retry["progress"]
        assert check["status"] == "met" and check["input"]["firstTick"] == 301 and not check["idle"]["reached"], check
        # Find the restart without supplying the label. A fresh replay must
        # agree with the walk on the three selected game-state samples.
        found = call("play", actions=[{"ticks": 300}], states=True,
                     explore={"goal": {"phase": "play"}, "steps": 1, "budget": 1, "adaptive": True})
        assert found["search"]["status"] == "met" and found["search"]["reproduced"], found
        compared = call("sequence", report=found["report"], compare={"report": retry["report"], "fields": ["phase"]})
        assert compared["samples"] == 3 and compared["differentSamples"] == 0, compared
        # Deliberately ask for the wrong contract. The change must happen
        # on input and remain absent in the independent idle control.
        diagnosed = call("play", actions=[{"ticks": 300}], states=True,
                         explore={"diagnose": True, "steps": 1, "budget": 1},
                         progress={"click": "Play again", "field": "phase", "stable": True, "within": 1})
        assert diagnosed["diagnosis"]["status"] == "contractViolation", diagnosed
        assert diagnosed["diagnosis"]["reproduced"] and not diagnosed["progress"]["idle"]["changed"], diagnosed
    if args.browser in ("all", "live", "share"):
        check_live(program, steps, won["game"], args.browser)
    if args.browser in ("all", "trace", "host"):
        # Only consumer files change. Keep the ordinary hosts and the engine pin.
        shutil.copy(ROOT / "tests/probe.blood", "game/rules/play.blood")
        ink = png(8, 8, lambda x, y: (36, 16, 8) if (x+y) % 2 else (175, 39, 9))
        board("game/ink.glb", [ink], pbrMetallicRoughness={"baseColorTexture": {"index": 0}})
        scene = dict(blood3d=1, name="Probe", camera=dict(eye=[0, 8, 9], target=[0, 0, 0], fov=42, aperture=.2),
                     sun=dict(size=3, intensity=4), floor=dict(show=True, height=-.5),
                     environment=dict(probe=1, haze=.018, clouds=.7, contact=1, bloom=1, look="filmic"),
                     lights=[dict(id="lamp", position=[0, 1.6, 0], intensity=25, range=6, color="#ff9528")],
                     nodes=[
                         dict(id="deck", shape=dict(kind="plane", size=[12, 8]), material=dict(color="#a39d84"),
                              reflection_box=dict(center=[0, 2, 0], size=[16, 6, 12])),
                         dict(id="block", position=[-2, .75, 0], shape=dict(kind="box", size=[1, 1.5, 1])),
                         dict(id="sphere", position=[-3, .4, -1], shape=dict(kind="sphere", radius=.4),
                              material=dict(color="#246672", silhouette="#ffee77")),
                         dict(id="pool", position=[4.5, .02, 0], shape=dict(kind="plane", size=[3, 6]),
                              material=dict(color="#14495b", roughness=.18, mirror_y=0, water=dict(filter="#398eaf"))),
                         dict(id="card", hidden=True, shape=dict(kind="model", file="ink.glb")),
                     ])
        Path("game/scene.json").write_text(json.dumps(scene))
        run("./build.sh", "web")
        if args.browser != "host":
            check_trace()
        if args.browser != "trace":
            ran = subprocess.run([ROOT / "tools/build.sh", "test", "--json", "core/src/host_tests.blood", "--tag", "probe", "--timeout", "600"],
                                 cwd=ROOT, text=True, stdout=subprocess.PIPE,
                                 env={**os.environ, "BLOOD_DB": str(Path(folder) / "tests"), "B3D": str(Path(program.PROGRAM).resolve()),
                                      "B3D_PROBE_PAGE": str(Path("dist/probe.html").resolve())})
            assert ran.returncode == 0 and json.loads(ran.stdout)["passed"] == 1, ran.stdout
