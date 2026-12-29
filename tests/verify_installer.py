"""Exercise the packaged installer and actual stdio launches in a disposable game."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tomllib


def verify_installer(project, browser):
    data = project.parent / "private data"
    binary = project / "build/blood-3d"
    env = dict(os.environ, XDG_DATA_HOME=str(data), B3D_PLAY_ROOT=str(project))

    def install(*args, ok=True, answer=""):
        p = subprocess.run([binary, "install-mcp", *args], input=answer,
                           text=True, capture_output=True, env=env, timeout=35)
        assert p.returncode == (0 if ok else 1), (p.stdout, p.stderr)
        return p.stdout + p.stderr

    def request(name, **args):
        return json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                           "params": {"name": name, "arguments": args}}) + "\n"

    def command():
        return json.loads(Path("opencode.json").read_text())["mcp"]["servers"]["blood-3d"]["command"]

    def calls(*requests, timeout=20):
        p = subprocess.run(command(), env=env, input="".join(requests), text=True,
                           capture_output=True, timeout=timeout, check=True)
        answers = [json.loads(line)["result"] for line in p.stdout.splitlines()]
        assert len(answers) == len(requests)
        return [json.loads(a["content"][0]["text"]) for a in answers]

    clients = ["--clients", "codex", "claude", "agy", "opencode"]
    codex, claude, agy, oc = map(Path, (".codex/config.toml", ".mcp.json", ".agents/mcp_config.json", "opencode.json"))
    codex.parent.mkdir()
    original = b'# keep this comment\r\n[mcp_servers.other]\r\ncommand = "other"\r\n'
    codex.write_bytes(original)
    claude.write_text('{"mcpServers":{"blood-3d":{}}}')
    assert "Existing" in install(*clients, "--yes", ok=False)
    assert not data.exists() and codex.read_bytes() == original
    claude.unlink()
    install(*clients, "--dry-run")
    assert "Cancelled" in install(*clients, answer="n\n")
    assert not data.exists() and not oc.exists()
    agy.parent.symlink_to(project.parent)
    assert "symlink" in install(*clients, "--yes", ok=False)
    agy.parent.unlink()
    install(*clients, "--yes")
    install("--check")
    installed = command()
    # A missing bundle must never fall back to a server in the checkout.
    staged = Path(installed[2]).parent / "libwgpu_native.so"
    staged.rename(staged.with_suffix(".away"))
    install("--check", ok=False)
    staged.with_suffix(".away").rename(staged)
    # A failed preflight for a permission upgrade preserves the active install.
    Path("game/scene.json").rename("game/backup.json")
    Path("game/scene.json").symlink_to("backup.json")
    install(*clients, "--write", "game", "--yes", ok=False)
    Path("game/scene.json").unlink()
    Path("game/backup.json").rename("game/scene.json")
    assert command() == installed
    install("--check")
    servers = tomllib.loads(codex.read_text())["mcp_servers"]
    assert servers["other"]["command"] == "other"
    for entry in [servers["blood-3d"], *(json.loads(p.read_text())["mcpServers"]["blood-3d"] for p in (claude, agy))]:
        assert [entry["command"], *entry["args"]] == command()
    assert subprocess.run(command(), cwd=project.parent, capture_output=True, timeout=10).returncode != 0
    scene = "game/scene.json"
    before = Path(scene).read_bytes()
    guide, valid, *blocked = calls(
        request("guide", topic="project"), request("validate", scene=scene),
        request("play", test="standing still"), request("usage"), request("step", scene=scene),
        request("open", scene="game/marker.json", new=True), request("save", scene=scene, to="game/marker.json"),
        request("render", scene=scene, out="game/out.png"), request("inspect", scene="/etc/hosts"),
        request("sequence", report="../report.json"), request("inspect", scene=".codex/config.toml"))
    assert not guide["playEnabled"] and guide["sceneLoaded"] and valid["errors"] == 0
    assert all(item["error"]["code"] == "permission_denied" for item in blocked), blocked
    assert Path(scene).read_bytes() == before and not Path("game/marker.json").exists()
    # One live connection must not report a pinned root file as current.
    root_scene = Path("root.json")
    root_scene.write_bytes(before)
    for destination in (root_scene, Path("new.json")):
        with subprocess.Popen(command(), text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE) as server:
            server.stdin.write(request("open", scene=root_scene.name))
            server.stdin.flush()
            response = json.loads(server.stdout.readline())["result"]
            assert json.loads(response["content"][0]["text"])["name"] == json.loads(root_scene.read_text())["name"]
            replacement = json.loads(before)
            replacement["name"] = destination.name
            Path("game/temp.json").write_text(json.dumps(replacement))
            Path("game/temp.json").replace(destination)
            out, err = server.communicate(request("open", scene=destination.name), timeout=10)
            assert not out and server.returncode and "Reconnect" in err, (out, err)
        refreshed, = calls(request("open", scene=destination.name))
        assert refreshed["name"] == destination.name
    root_scene.unlink()
    Path("new.json").unlink()
    install(*clients, "--write", "game", "--yes")
    assert subprocess.run(installed, capture_output=True, timeout=10).returncode != 0
    assert len(list(data.glob("blood-3d/mcp/*/*/policy.json"))) == 1
    Path("game/link").symlink_to("../engine")
    Path("game/file.manifest.json").symlink_to("scene.json")
    created, added, *blocked = calls(
        request("open", scene="game/marker.json", new=True),
        request("add", scene="game/marker.json", id="marker", shape={"kind": "box"}),
        request("play", test="standing still"), request("open", scene="game/link/file.json", new=True),
        request("save", scene=scene, to="game/setup.sh"), request("open", scene="game/../file.json", new=True),
        request("export", scene=scene, out="game/file.glb", manifest="other.json"),
        request("export", scene=scene, out="game/file.glb", preset="three"),
        request("add", scene="game/marker.json", id="outside", shape={"kind": "model", "file": "link/asset.glb"}))
    assert created["nodes"] == [] and added["errors"] == 0
    assert json.loads(Path("game/marker.json").read_text())["nodes"][0]["id"] == "marker"
    assert all(item["error"]["code"] == "permission_denied" for item in blocked), blocked
    assert not Path("game/file.glb").exists() and not Path("engine/file.json").exists()
    assert Path(scene).read_bytes() == before and len(json.loads(Path("game/marker.json").read_text())["nodes"]) == 1
    Path("game/file.manifest.json").unlink()
    Path("game/link").unlink()
    exported, = calls(request("export", scene="game/marker.json", out="game/file.glb", preset="three"))
    assert exported["manifest"] == "game/file.manifest.json" and Path("game/file.glb").read_bytes()[:4] == b"glTF"
    # Rebasing model references must not save a scene that cannot reopen.
    model, copied, reopened, refused = calls(
        request("add", scene="game/marker.json", id="copy", shape={"kind": "model", "file": "file.glb"}),
        request("save", scene="game/marker.json", to="game/copy.json"),
        request("open", scene="game/copy.json"),
        request("save", scene="game/marker.json", to="game/nested/copy.json"))
    assert "error" not in model and copied["scene"] == "game/copy.json" and "copy" in reopened["nodes"]
    assert refused["error"]["code"] == "permission_denied" and not Path("game/nested/copy.json").exists()
    Path("game/copy.json").unlink()
    Path("game/file.manifest.json").unlink()
    Path("game/file.glb").unlink()
    Path("game/marker.json").unlink()
    # The writable directory is pinned to its approved identity.
    Path("game").rename("original")
    Path("game").mkdir()
    install("--check", ok=False)
    Path("game").rmdir()
    Path("original").rename("game")
    with subprocess.Popen(command(), text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as server:
        server.stdin.write(request("guide", topic="project"))
        server.stdin.flush()
        assert "result" in json.loads(server.stdout.readline())
        install("--revoke", "--yes")
        output, _ = server.communicate(request("open", new=True, scene="game/block.json"), timeout=10)
        assert json.loads(output)["error"]["code"] == -32001 and not Path("game/block.json").exists()
    install("--check", ok=False)
    if browser:
        # An executable on the host PATH can still be unusable in the sandbox.
        tools = project.parent / "tools"
        tools.mkdir()
        shutil.copy("/usr/bin/false", tools / "node")
        original_path = env["PATH"]
        env["PATH"] = f"{tools}:{original_path}"
        failure = install("--clients", "opencode", "--execute", "--yes", ok=False)
        assert "tool check failed inside sandbox" in failure and "node" in failure, failure
        env["PATH"] = original_path
        setup = install("--clients", "opencode", "--execute", "--yes")
        guide, test, denied = calls(request("guide", topic="project"), request("play", test="standing still loses"),
                             request("step", scene=scene), timeout=210)
        assert test.get("status") == "passed" and test["counts"]["executed"] == 1, test
        assert denied["error"]["code"] == "permission_denied"
        play, = calls(request("play", actions=[{"ticks": 1}]), timeout=205)
        if guide["browserEnabled"]:
            assert play.get("status") == "measured" and play["sequence"]["ticks"] == [0, 1], play
        else:
            assert "Rule tests only" in setup and play["error"]["code"] == "permission_denied"
            print("Sandbox browser unavailable: nested namespaces denied. Verified refusal.")
        assert not list(Path("build").glob("play-*")) and not Path("dist").exists()
    saved = oc.read_bytes()
    oc.write_bytes(saved + b"\n")
    assert "changed" in install("--uninstall", "--yes", ok=False)
    assert oc.read_bytes() == saved + b"\n"
    oc.write_bytes(saved)
    install("--uninstall", "--yes")
    assert not any(p.exists() for p in (oc, agy, claude)) and codex.read_bytes() == original
    codex.unlink()
    print("Project MCP: install, four registrations, per-call permissions, revocation and restoration passed")
