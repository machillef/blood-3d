"""Install the bundled Blood 3D stdio server for the current Linux project."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import select
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import uuid

if sys.version_info < (3, 11):
    sys.exit("Project setup requires /usr/bin/python3 version 3.11 or later.")
import tomllib

HERE = Path(__file__).resolve().parent
ROOT = Path.cwd()
BUNDLE = ("blood-3d", "libwgpu_native.so", "install_mcp.py")
CLIENTS = {
    "codex": ".codex/config.toml",
    "claude": ".mcp.json",
    "agy": ".agents/mcp_config.json",
    "opencode": "opencode.json",
}
NAME = "blood-3d"
PYTHON = "/usr/bin/python3"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def identity():
    info = os.stat(".")
    return [os.getcwd(), info.st_dev, info.st_ino]


def bundle_hash(folder):
    digest = hashlib.sha256()
    for name in BUNDLE:
        path = folder / name
        require(path.is_file() and not path.is_symlink(), f"Missing regular bundle file: {path}")
        with path.open("rb") as stream:
            digest.update(hashlib.file_digest(stream, "sha256").digest())
    return digest.hexdigest()


def execution_inputs():
    """Record explicit runtime paths at approval, never from a client at startup."""
    for name in ("blood", "node"):
        require(shutil.which(name), f"Execute needs {name} on PATH.")
    for name in ("engine/tools/play.mjs", "workspace.blood", "package.lock", "game/scene.json"):
        require((ROOT / name).is_file(), f"Prepare the external game first: missing {name}")
    require(not (ROOT / ".git").is_file(), "Use a standalone disposable checkout for Execute.")
    blood = Path(shutil.which("blood")).resolve()
    node = Path(shutil.which("node")).resolve()
    cache = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
    packages = Path(os.environ.get("BLOOD_PKG_CACHE", cache / "blood/v1/pkgs")).resolve()
    browsers = Path(os.environ.get("PLAYWRIGHT_BROWSERS_PATH", cache / "ms-playwright")).resolve()
    require(packages.is_dir(), "Restore the game's Blood packages before enabling Execute.")
    require((ROOT / "node_modules/playwright/package.json").is_file(),
            "Install Playwright in the project before enabling Execute.")
    require(any(browsers.glob("chromium_headless_shell-*")), "Run Playwright's chromium install first.")
    mounts = {"/tools/node": node, "/tools/blood": blood, "/packages": packages, "/browsers": browsers}
    for name in ("std-store", "share"):
        if (blood.parent / name).is_dir():
            mounts["/tools/" + name] = blood.parent / name
    for source in mounts.values():
        require(not Path.home().is_relative_to(source) and not ROOT.is_relative_to(source)
                and not source.is_relative_to(ROOT),
                f"Refusing broad runtime mount: {source}")
    return {dest: str(src) for dest, src in mounts.items()}


def root_entries(execute):
    """Snapshot the names and identities visible to this connection."""
    entries = {}
    for name in os.listdir("."):
        if name.startswith(".") and not (execute and name == ".git"):
            continue
        if name in ("opencode.json", "opencode.jsonc") or (execute and name in ("build", "dist")):
            continue
        info = os.lstat(name)
        if stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode):
            entries[name] = (info.st_dev, info.st_ino)
        else:
            require(name not in (".git", "engine", "game"), f"Invalid project entry: {name}")
    return entries


def serve():
    """No project-controlled interpreter, flags, PATH, grant or fallback."""
    policy = json.loads((HERE / "policy.json").read_text())
    require(identity() == policy["project"], "Start in the approved project root.")
    active = HERE / "approval/active"
    require(active.is_file() and active.read_text() == HERE.name, "Approval expired.")
    require(bundle_hash(HERE) == policy["digest"], "Bundle changed. Reinstall from a trusted copy.")
    write = policy["write"]
    execute = bool(policy["runtime"])
    cmd = ["/usr/bin/bwrap", "--unshare-all", "--unshare-user", "--die-with-parent", "--new-session",
           "--cap-drop", "ALL", "--clearenv", "--ro-bind", "/usr", "/usr",
           "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp", "--dir", "/tmp/home"]
    for name in ("bin", "lib", "lib64", "sbin"):
        cmd += ["--symlink", "usr/" + name, "/" + name]
    for name in ("/etc/ld.so.cache", "/etc/fonts", "/etc/alternatives", "/etc/vulkan"):
        if Path(name).exists():
            cmd += ["--ro-bind", name, name]
    # Some host policies allow Bubblewrap but deny Chromium's second user
    # namespace. Probe with system tools only, before exposing the checkout.
    rules_only = execute and subprocess.run(
        [*cmd, "--chdir", "/tmp", "--", "/usr/bin/unshare", "-Ur", "/usr/bin/true"],
        env={}, capture_output=True, timeout=5).returncode != 0
    cmd += ["--setenv", "HOME", "/tmp/home", "--setenv", "PATH", "/tools:/usr/bin",
            "--setenv", "LANG", "C.UTF-8"]
    env = {"B3D_GRANT": HERE.name, "B3D_WRITE_DIR": write, "BLOOD_3D_NO_LOG": "1", "B3D_SOFTWARE": "1"}
    if execute:
        for dest, source in policy["runtime"].items():
            require(str(Path(source).resolve(strict=True)) == source, "Runtime path changed. Reinstall.")
            cmd += ["--ro-bind", source, dest]
        # Check the actual executables and their dynamic dependencies, with
        # the server's mounts and PATH but no project files or approval.
        probe = subprocess.run([*cmd, "--chdir", "/tmp", "--", "/usr/bin/sh", "-c",
                                'for tool in git clang wasm-ld blood node; do '
                                '"$tool" --version >/dev/null || { echo "$tool" >&2; exit 1; }; done'],
                               env={}, stdin=subprocess.DEVNULL, capture_output=True, timeout=10)
        require(probe.returncode == 0, "Execute tool check failed inside sandbox: " +
                probe.stderr.decode(errors="replace").strip()[-300:])
        env.update(B3D_PLAY_ROOT="/project", BLOOD_DB="/tmp/db", BLOOD_JOBS="3",
                   BLOOD_PKG_CACHE="/packages", PLAYWRIGHT_BROWSERS_PATH="/browsers")
        if rules_only:
            env["B3D_RULES_ONLY"] = "1"
    for key, value in env.items():
        cmd += ["--setenv", key, value]
    cmd += ["--tmpfs", "/project", "--chdir", "/project", "--ro-bind", HERE / "approval", "/approval"]
    for name in BUNDLE[:2]:
        cmd += ["--ro-bind", HERE / name, "/server/" + name]
    entries = root_entries(execute)
    if write:
        require(entries.get(write) == tuple(policy["directory"]), "Approved scene directory changed.")
    fds = []
    for name, expected in entries.items():
        fd = os.open(name, os.O_PATH | os.O_NOFOLLOW)
        info = os.fstat(fd)
        require((info.st_dev, info.st_ino) == expected, "Project changed during startup. Reconnect.")
        fds.append(fd)
        cmd += ["--bind-fd" if name == write else "--ro-bind-fd", str(fd), "/project/" + name]
    if execute:
        cmd += ["--tmpfs", "/project/build", "--tmpfs", "/project/dist"]
    cmd += ["--remount-ro", "/project", "--", "/server/blood-3d", "mcp", "--project"]
    # The mounts pin root entries by inode. Gate input before it reaches the
    # server so an atomic replacement cannot silently serve the old version.
    # Responses go straight to the client; only Blood parses the protocol.
    with subprocess.Popen(cmd, env={}, pass_fds=fds, stdin=subprocess.PIPE) as server:
        for fd in fds:
            os.close(fd)
        with os.fdopen(os.pidfd_open(server.pid), "rb", buffering=0) as exited:
            while exited not in select.select([sys.stdin, exited], [], [])[0]:
                chunk = os.read(0, 65536)
                if not chunk:
                    break
                require(identity() == policy["project"] and root_entries(execute) == entries,
                        "Project root entries changed. Reconnect Blood 3D MCP to refresh the sandbox.")
                server.stdin.write(chunk)
                server.stdin.flush()
    sys.exit(server.returncode)


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "Duplicate JSON key in client configuration.")
        result[key] = value
    return result


def registration(client, original, command):
    """Merge one entry. Never assume ownership of an existing server."""
    source = original if original is not None else ""
    conflict = f"Existing {NAME} entry in {CLIENTS[client]}; resolve it manually."
    if client == "codex":
        require(NAME not in tomllib.loads(source).get("mcp_servers", {}), conflict)
        output = (source + f"\n[mcp_servers.{NAME}]\ncommand = {json.dumps(command[0])}\n"
                  f"args = {json.dumps(command[1:])}\n")
        tomllib.loads(output)
        return output
    data = json.loads(source, object_pairs_hook=unique) if original is not None else {}
    require(isinstance(data, dict), f"Expected an object in {CLIENTS[client]}.")
    if client == "opencode":
        for alt in ("opencode.jsonc", ".opencode/opencode.json", ".opencode/opencode.jsonc"):
            require(not (ROOT / alt).exists(), f"Resolve alternate OpenCode configuration first: {alt}")
        mcp = data.setdefault("mcp", {})
        require(isinstance(mcp, dict) and NAME not in mcp, conflict)
        servers = mcp.setdefault("servers", {})
        entry = {"type": "local", "command": command}
    else:
        servers = data.setdefault("mcpServers", {})
        entry = {"command": command[0], "args": command[1:]}
    require(isinstance(servers, dict) and NAME not in servers, conflict)
    servers[NAME] = entry
    return json.dumps(data, indent=2, allow_nan=False) + "\n"


def read_config(path):
    require(not path.is_symlink() and not path.parent.is_symlink(), f"Refusing symlink: {path}")
    if not path.exists():
        return None
    require(path.is_file() and path.stat().st_nlink == 1, f"Expected a private regular file: {path}")
    return path.read_bytes().decode()


def replace(path, text):
    if text is None:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(text.encode())
            f.flush()
            if path.exists():
                tmp.chmod(path.stat().st_mode & 0o777)
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def check(command, policy):
    requests = [("initialize", {"protocolVersion": "2025-06-18"}), ("tools/list", {}),
                ("skills/list", {}), ("tools/call", {"name": "guide", "arguments": {"topic": "project"}})]
    lines = "".join(json.dumps({"jsonrpc": "2.0", "id": i, "method": method, "params": params}) + "\n"
                    for i, (method, params) in enumerate(requests))
    p = subprocess.run(command, input=lines, text=True, stdout=subprocess.PIPE, timeout=20, check=True)
    hello, tools, skills, guide = [json.loads(line)["result"] for line in p.stdout.splitlines()]
    names = {t["name"] for t in tools["tools"]}
    project = json.loads(guide["content"][0]["text"])
    require(hello["serverInfo"]["name"] == NAME and "inspect" in names and "usage" not in names and
            ("edit" in names) == bool(policy["write"]) and
            ("play" in names) == bool(policy["runtime"]) == project.get("playEnabled") and
            {s["frontmatter"]["name"] for s in skills["skills"]} == {"game", "model", "scene"},
            "MCP permission check failed. Check game setup and toolchain alignment.")
    print(f"Verified sandbox, guide, {len(names)} tools and 3 skills. Execution: {project['playEnabled']}.")
    if project["playEnabled"] and not project["browserEnabled"]:
        print("Rule tests only: nested user namespaces unavailable. Browser play disabled.")


def main():
    parser = argparse.ArgumentParser(prog="blood-3d install-mcp", description=__doc__, allow_abbrev=False)
    parser.add_argument("--clients", nargs="+", choices=CLIENTS, help="exact set of project clients")
    parser.add_argument("--write", metavar="DIR", help="allow scene edits and outputs in one top-level directory")
    parser.add_argument("--execute", action="store_true", help="run code in a trusted disposable game")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--check", action="store_true", help="verify the installed server and configuration")
    modes.add_argument("--uninstall", action="store_true", help="revoke and restore the previous configuration")
    modes.add_argument("--revoke", action="store_true", help="stop new calls even if configuration was edited")
    parser.add_argument("--dry-run", action="store_true", help="preview only, without starting a server")
    parser.add_argument("--yes", action="store_true", help="approve explicit selections noninteractively")
    args = parser.parse_args()
    require(ROOT not in (Path("/"), Path.home()), "Run from a project directory.")
    # Serialize setup, updates and revocation without leaving a project lockfile.
    lock = os.open(".", os.O_DIRECTORY)
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")).resolve()
    state = base / "blood-3d/mcp" / hashlib.sha256(os.fsencode(ROOT)).hexdigest()
    require(state.resolve() == state and not state.is_relative_to(ROOT), "Use a private data directory outside this project.")
    if state.exists():
        info = state.stat()
        require(info.st_uid == os.getuid() and not info.st_mode & 0o077, "Expected private installer state.")
    require(all(c.isprintable() and c not in "${}" for c in str(state) + str(ROOT)), "Unsupported path characters.")
    manifest = state / "current.json"
    old = json.loads(manifest.read_text()) if manifest.is_file() else None
    print(f"Project: {ROOT}")
    if old:
        require(re.fullmatch("[0-9a-f]{32}", old["id"]), "Invalid installation ID.")
        previous = state / old["id"]
        active = previous / "approval/active"
        print("Registered:", ", ".join(old["clients"]))
        print("Previous write:", old["policy"]["write"] or "none", "| Execute:", bool(old["policy"]["runtime"]))
    if args.check or args.uninstall or args.revoke:
        require(old, "No installation in this project.")
        require(not (args.clients or args.execute or args.write), "Do not mix management and installation options.")
        require(not (args.check and args.dry_run), "Use --check without --dry-run to start the installed server.")
    if args.revoke:
        print("Revoke this installation. In-flight work can finish.")
        if not args.dry_run and (args.yes or input("Revoke? [y/N] ").lower() == "y"):
            active.unlink(missing_ok=True)
        return
    clients = args.clients
    if not (args.check or args.uninstall or clients):
        require(not args.yes and sys.stdin.isatty(), "Specify --clients for noninteractive setup.")
        detected = [c for c in CLIENTS if shutil.which(c)]
        print("Detected:", ", ".join(detected) or "none")
        chosen = input("Clients (codex claude agy opencode) [detected]: ").split()
        clients = chosen or detected
        print("Inspect is included. Write can create or replace scene JSON, GLB and PNG files.")
        if not args.write:
            args.write = input("Writable top-level directory, e.g. game [none]: ").strip()
        if not args.execute:
            args.execute = input("Run project code in this trusted disposable game? [y/N] ").lower() == "y"
    clients = [] if args.uninstall or args.check else list(dict.fromkeys(clients))
    require(args.uninstall or args.check or (clients and set(clients) <= CLIENTS.keys()), "Choose valid clients.")
    write = args.write or ""
    if write:
        require(re.fullmatch("[A-Za-z0-9_-]+", write) and write not in ("engine", "build", "dist", "node_modules")
                and (ROOT / write).is_dir() and not (ROOT / write).is_symlink(), "Choose an existing top-level scene directory.")
    if clients:
        require(Path("/usr/bin/bwrap").is_file(), "Install bubblewrap with user namespaces enabled.")
        policy = dict(project=identity(), digest=bundle_hash(HERE), write=write,
                      runtime=execution_inputs() if args.execute else {})
        if write:
            directory = (ROOT / write).lstat()
            require(stat.S_ISDIR(directory.st_mode), "Choose a regular directory.")
            policy["directory"] = [directory.st_dev, directory.st_ino]
        generation = uuid.uuid4().hex
        target = state / generation
        command = [PYTHON, "-I", str(target / "install_mcp.py"), "--serve"]
        print("Command:", shlex.join(command))
        print("Bundle SHA-256:", policy["digest"])
        print("Read project files. Create/replace scene files:", write or "none", "| Execute:", args.execute, "| Network: isolated")
        print("Keep these settings local. Check for duplicate global or orchestrator registrations before confirming.")
        if args.execute:
            print("WARNING: native project code can read Git metadata and runtime caches.")
            if write:
                print(f"WARNING: executed code can change ANY file under {write}/, including source code.")
            print("Read-only runtime mounts:", json.dumps(policy["runtime"]))
    before, after, originals = {}, {}, {}
    for client in dict.fromkeys((old["clients"] if old else []) + clients):
        path = ROOT / CLIENTS[client]
        current = read_config(path)
        original = current
        if old and client in old["clients"]:
            original = old["originals"][client]
            require(current == old["installed"][client], f"{path} changed. Use --revoke and reconcile manually.")
        before[client] = current
        if client in clients:
            after[client] = registration(client, original, command)
            originals[client] = original
        else:
            after[client] = original
        print("Check" if args.check else "Register" if client in clients else "Restore", path)
    if args.dry_run:
        return
    if args.check:
        check(old["command"], old["policy"])
        return
    if not args.yes and input("Apply these changes? [y/N] ").lower() != "y":
        print("Cancelled.")
        return
    state.mkdir(mode=0o700, parents=True, exist_ok=True)
    changed = []
    try:
        if clients:
            (target / "approval").mkdir(parents=True)
            for name in BUNDLE:
                shutil.copy2(HERE / name, target / name)
            replace(target / "policy.json", json.dumps(policy))
            replace(target / "approval/active", generation)
            check(command, policy)
            record = json.dumps(dict(id=generation, policy=policy, clients=clients, command=command,
                                     originals=originals, installed={c: after[c] for c in clients}))
        for c, text in after.items():
            path = ROOT / CLIENTS[c]
            require(read_config(path) == before[c], f"Concurrent edit: {path}")
            replace(path, text)
            changed.append(c)
        replace(manifest, record if clients else None)
    except BaseException:
        if clients and target.exists():
            shutil.rmtree(target)
        for c in reversed(changed):
            path = ROOT / CLIENTS[c]
            if read_config(path) == after[c]:
                replace(path, before[c])
        raise
    if old:
        active.unlink(missing_ok=True)
        shutil.rmtree(previous)
    print("Installed. Reconnect clients. Run blood-3d install-mcp --check to verify." if clients else "Uninstalled.")


if __name__ == "__main__":
    os.umask(0o077)
    try:
        if sys.argv[1:] == ["--serve"]:
            serve()
        else:
            main()
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError, EOFError) as error:
        sys.exit(f"blood-3d: {error}")
