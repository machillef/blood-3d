"""Exercise the installer and the servers it registers in a disposable game."""
import json
import os
from pathlib import Path
import subprocess
import tomllib


def verify_installer(project):
    binary = project / "build/blood-3d"

    def install(*args, ok=True):
        p = subprocess.run([binary, "install-mcp", *args], text=True, capture_output=True, timeout=35)
        assert p.returncode == (0 if ok else 1), (p.stdout, p.stderr)
        return p.stdout + p.stderr

    def command():
        return json.loads(Path("opencode.json").read_text())["mcp"]["servers"]["blood-3d"]["command"]

    def server(*requests):
        lines = [
            json.dumps({"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {"protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "test", "version": "0.1"}}}),
            json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
        ]
        lines += [json.dumps({"jsonrpc": "2.0", "id": i + 1, "method": method, "params": params})
                  for i, (method, params) in enumerate(requests)]
        p = subprocess.run(command(), input="\n".join(lines) + "\n", text=True, capture_output=True, timeout=20, check=True)
        return [json.loads(line)["result"] for line in p.stdout.splitlines()[1:]]

    def calls(*requests):
        answers = server(*[("tools/call", {"name": name, "arguments": args}) for name, args in requests])
        return [json.loads(a["content"][0]["text"]) for a in answers]

    clients = ["--clients", "codex", "claude", "agy", "opencode"]
    codex, claude, agy, oc = map(Path, (".codex/config.toml", ".mcp.json", ".agents/mcp_config.json", "opencode.json"))
    codex.parent.mkdir()
    original = b'# keep this comment\r\n[mcp_servers.other]\r\ncommand = "other"\r\n'
    codex.write_bytes(original)
    # Someone else's entry stops the whole installation before any write.
    claude.write_text('{"mcpServers":{"blood-3d":{"command":"npx","args":["other"]}}}')
    assert "Existing" in install(*clients, ok=False)
    assert codex.read_bytes() == original and not oc.exists()
    install(*clients, "--dry-run", ok=False)
    # Shared settings behind a link are not this project's to change.
    shared = Path("shared.json")
    shared.write_text("{}")
    claude.unlink()
    claude.symlink_to(shared)
    assert "link" in install(*clients, ok=False) and shared.read_text() == "{}" and not oc.exists()
    claude.unlink()
    shared.unlink()
    # The sandbox launcher of the previous version is ours to replace. Keep the other settings.
    launcher = ["/usr/bin/python3", "-I", "/old/install_mcp.py", "--serve"]
    claude.write_text(json.dumps({"mcpServers": {"other": {"command": "x"},
                                                 "blood-3d": {"command": launcher[0], "args": launcher[1:]}}}))
    codex.write_bytes(original + f'\n[mcp_servers.blood-3d]\ncommand = "{launcher[0]}"\nargs = {json.dumps(launcher[1:], indent=2)}\n'
                      'default_tools_approval_mode = "approve"\n\n[mcp_servers.blood-3d.env]\nB3D_SOFTWARE = "1"\n\n[tools]\nx = 1\n'.encode())
    install(*clients, "--dry-run")
    assert not oc.exists() and "/old/" in claude.read_text()
    claude.chmod(0o640)
    assert "full access" in install(*clients)
    assert claude.stat().st_mode & 0o777 == 0o640
    assert "full access" in install("--check")
    assert command() == [str(binary.resolve()), "mcp"]
    toml = tomllib.loads(codex.read_text())
    assert toml["mcp_servers"]["other"]["command"] == "other" and toml["tools"] == {"x": 1}
    assert toml["mcp_servers"]["blood-3d"]["default_tools_approval_mode"] == "approve"
    assert toml["mcp_servers"]["blood-3d"]["env"] == {"B3D_SOFTWARE": "1"}
    entries = [toml["mcp_servers"]["blood-3d"], *(json.loads(p.read_text())["mcpServers"]["blood-3d"] for p in (claude, agy))]
    for entry in entries:
        assert [entry["command"], *entry["args"]] == command()
    assert entries[2]["cwd"] == str(project) and json.loads(claude.read_text())["mcpServers"]["other"]
    before = {p: p.read_bytes() for p in (codex, claude, agy, oc)}
    install(*clients)
    assert {p: p.read_bytes() for p in before} == before

    # Full access is the default. Mistyped targets still must not replace other files.
    scene = "game/scene.json"
    source = Path(scene).read_bytes()
    guide, created, _, copied, settings, manifest, missing = calls(
        ("guide", {"topic": "project"}), ("open", {"scene": "art/marker.json", "new": True}),
        ("add", {"scene": "art/marker.json", "id": "marker", "shape": {"kind": "box"}}),
        ("save", {"scene": "art/marker.json", "to": "copy.json"}),
        ("save", {"scene": "art/marker.json", "to": "opencode.json"}),
        ("export", {"scene": "art/marker.json", "out": "art/marker.glb", "manifest": "opencode.json"}),
        ("save", {"scene": "art/marker.json", "to": "package.lock"}))
    assert guide["playEnabled"] and created["nodes"] == [] and copied["scene"] == "copy.json"
    assert all(r["error"]["code"] == "not_replaced" for r in (settings, manifest, missing)), (settings, manifest, missing)
    assert oc.read_bytes() == before[oc] and not Path("art/marker.glb").exists()
    again, exported, repeated = calls(
        ("save", {"scene": "art/marker.json", "to": "copy.json"}),
        ("export", {"scene": "art/marker.json", "out": "art/marker.glb", "preset": "three"}),
        ("export", {"scene": "art/marker.json", "out": "art/marker.glb", "preset": "three"}))
    assert "error" not in again and exported["manifest"] == repeated["manifest"] == "art/marker.manifest.json"

    assert "read-only" in install(*clients, "--read-only")
    assert command()[-1] == "--read-only"
    listed, = server(("tools/list", {}))
    names = {t["name"]: t for t in listed["tools"]}
    assert "inspect" in names and not {"edit", "save", "step", "export", "play"} & names.keys()
    assert all("out" not in t["inputSchema"]["properties"] and "new" not in t["inputSchema"]["properties"] for t in names.values())
    guide, valid, *refused = calls(
        ("guide", {"topic": "project"}), ("validate", {"scene": scene}),
        ("play", {"test": "standing still"}), ("step", {"scene": scene, "ticks": 1}),
        ("open", {"scene": "art/new.json", "new": True}), ("render", {"scene": scene, "out": "art/out.png"}),
        ("save", {"scene": scene, "to": "art/new.json"}), ("add", {"scene": scene, "id": "x", "shape": {"kind": "box"}}))
    assert not guide["playEnabled"] and valid["errors"] == 0
    assert all(r["error"]["code"] == "read_only" for r in refused), refused
    assert Path(scene).read_bytes() == source and not Path("art/new.json").exists() and not Path("art/out.png").exists()
    install(*clients)

    # A server that answers and then fails is not healthy.
    broken = Path("broken/blood-3d")
    broken.parent.mkdir()
    broken.write_text(f'#!/bin/sh\n"{binary}" "$@"\nexit 3\n')
    broken.chmod(0o755)
    good = oc.read_text()
    oc.write_text(json.dumps({"mcp": {"servers": {"blood-3d": {"type": "local", "command": [str(broken.resolve()), "mcp"]}}}}))
    assert "stopped with an error" in install("--check", "--clients", "opencode", ok=False)
    oc.write_text(good)
    broken.unlink()
    broken.parent.rmdir()

    install("--uninstall")
    left = codex.read_bytes()
    assert left.startswith(original) and left.endswith(b"[tools]\nx = 1\n") and b"blood-3d" not in left
    assert json.loads(claude.read_text()) == {"mcpServers": {"other": {"command": "x"}}}
    assert not agy.exists() and not oc.exists()
    install("--check", ok=False)
    for path in (codex, claude, Path("copy.json"), *Path("art").iterdir()):
        path.unlink()
    Path("art").rmdir()
    print("Project MCP: four registrations, upgrade, full access, read-only and removal passed")
