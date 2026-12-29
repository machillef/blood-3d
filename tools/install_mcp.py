"""Connect coding agents in the current project to this copy of blood-3d.

Each client starts `blood-3d mcp` from the project with your permissions.
After an engine update rebuild blood-3d and reconnect. No reinstall is needed.
"""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

if sys.version_info < (3, 11):
    sys.exit("Project setup requires /usr/bin/python3 version 3.11 or later.")
import tomllib

ROOT = Path.cwd()
NAME = "blood-3d"
CLIENTS = {
    "codex": ".codex/config.toml",
    "claude": ".mcp.json",
    "agy": ".agents/mcp_config.json",
    "opencode": "opencode.json",
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(client):
    path = ROOT / CLIENTS[client]
    require(not path.is_symlink() and not (path.parent.is_symlink() and path.parent != ROOT),
            f"{CLIENTS[client]} is a link to other settings. Resolve it manually.")
    return path.read_bytes().decode() if path.exists() else ""


def unique(pairs):
    require(len(dict(pairs)) == len(pairs), "Duplicate JSON key in client settings.")
    return dict(pairs)


def servers_of(client, text):
    """Parsed settings and the table that holds the servers in them."""
    if client == "codex":
        data = tomllib.loads(text)
        return data, data.setdefault("mcp_servers", {})
    data = json.loads(text, object_pairs_hook=unique) if text.strip() else {}
    require(isinstance(data, dict), f"Expected an object in {CLIENTS[client]}.")
    table = data
    for key in ("mcp", "servers") if client == "opencode" else ("mcpServers",):
        table = table.setdefault(key, {})
        require(isinstance(table, dict), f"Expected an object at {key} in {CLIENTS[client]}.")
    return data, table


def command_of(entry):
    command = entry.get("command")
    return command if isinstance(command, list) else [command, *entry.get("args", [])]


def registered(client):
    """The blood-3d command in this client, or None. Refuse one we did not write."""
    entry = servers_of(client, read(client))[1].get(NAME)
    if entry is None:
        return None
    command = command_of(entry) if isinstance(entry, dict) else []
    ours = len(command) > 1 and all(isinstance(c, str) for c in command) and (
        Path(command[0]).name == NAME and command[1] == "mcp"
        or Path(command[-2]).name == "install_mcp.py" and command[-1] == "--serve")  # before 2026-12-30
    require(ours, f"Existing {NAME} entry in {CLIENTS[client]} starts something else. Resolve it manually.")
    return command


def without_command(block):
    """The lines of a TOML table after its header, less `command` and `args`. Values can span lines."""
    lines, kept = block.splitlines(keepends=True)[1:], []
    while lines:
        value = lines.pop(0)
        if not re.match(r"\s*(command|args)\s*=", value):
            kept.append(value)
            continue
        while True:
            try:
                tomllib.loads(value)
                break
            except tomllib.TOMLDecodeError:
                require(lines, "Cannot read the command in the Codex settings.")
                value += lines.pop(0)
    return "".join(kept)


def settings(client, command):
    """New file text with the entry replaced, or removed without a command. Keep other settings."""
    text = read(client)
    data, servers = servers_of(client, text)
    old = servers.pop(NAME, {})
    if client == "codex":
        head = f"[mcp_servers.{NAME}]"
        section = rf"(?ms)^\[mcp_servers\.{NAME}%s\][^\n]*\n.*?(?=^\[|\Z)"
        block = re.search(section % "", text)
        require(bool(block) == bool(old), f"Edit the {NAME} entry in {CLIENTS[client]} manually.")
        if command:
            servers[NAME] = {**old, "command": command[0], "args": command[1:]}
            entry = f"{head}\ncommand = {json.dumps(command[0])}\nargs = {json.dumps(command[1:])}\n"
            if block:
                # Approval modes, child tables and other keys the user added stay.
                text = text[:block.start()] + entry + without_command(block[0]) + text[block.end():]
            else:
                text += "\n" + entry
        else:
            text = re.sub(section.replace("^", r"\n?^", 1) % r"(?:\.[^\]\n]+)?", "", text)
        after = tomllib.loads(text)
        after.setdefault("mcp_servers", {})
        require(after == data, f"Edit the {NAME} entry in {CLIENTS[client]} manually.")
        return text
    if command:
        entry = {"type": "local", "command": command} if client == "opencode" else {"command": command[0], "args": command[1:]}
        if client == "agy":
            entry["cwd"] = str(ROOT)  # This client documents no default directory.
        servers[NAME] = {**old, **entry}
    elif not servers:
        data.pop("mcpServers", None)
        if client == "opencode":
            del data["mcp"]["servers"]
            if not data["mcp"]:
                del data["mcp"]
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n" if data else ""


def write(path, text):
    if not text.strip():
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as file:
        try:
            file.write(text.encode())
            file.close()
            if path.exists():
                shutil.copymode(path, file.name)
            os.replace(file.name, path)
        except BaseException:
            os.unlink(file.name)
            raise


def check(command):
    """Start the registered command here, as a client would."""
    requests = [("initialize", {"protocolVersion": "2025-06-18"}), ("tools/list", {}),
                ("tools/call", {"name": "guide", "arguments": {"topic": "project"}})]
    lines = "".join(json.dumps({"jsonrpc": "2.0", "id": i, "method": method, "params": params}) + "\n"
                    for i, (method, params) in enumerate(requests))
    run = subprocess.run(command, input=lines, text=True, stdout=subprocess.PIPE, timeout=20, check=True)
    hello, tools, guide = [json.loads(line)["result"] for line in run.stdout.splitlines()]
    require(hello["serverInfo"]["name"] == NAME, "Another server answered.")
    names = {tool["name"] for tool in tools["tools"]}
    print(f"Server works: {len(names)} tools, {'full access' if 'edit' in names else 'read-only'}.")
    print("Game:", json.loads(guide["content"][0]["text"])["start"])


def main():
    parser = argparse.ArgumentParser(prog="blood-3d install-mcp", description=__doc__, allow_abbrev=False,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--clients", nargs="+", choices=CLIENTS, help="default: the ones on PATH")
    parser.add_argument("--read-only", action="store_true", help="leave out tools that write files or run project code")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--check", action="store_true", help="start the registered server and list what works")
    modes.add_argument("--uninstall", action="store_true", help="remove the entries")
    modes.add_argument("--dry-run", action="store_true", help="show the changes only")
    args = parser.parse_args()
    require(ROOT not in (Path("/"), Path.home()), "Run from a project directory.")
    require(not (args.read_only and (args.check or args.uninstall)), "Use --read-only when installing.")
    if args.check or args.uninstall:
        clients = [c for c in args.clients or CLIENTS if registered(c)]
        require(clients, "Not installed in this project.")
    else:
        clients = args.clients or [c for c in CLIENTS if shutil.which(c)]
        require(clients, f"No client found on PATH. Name one: --clients {' '.join(CLIENTS)}")
    if args.check:
        for command in {tuple(registered(c)) for c in clients}:
            check(command)
        print("Registered:", ", ".join(clients))
        return
    if "opencode" in clients:
        for other in ("opencode.jsonc", ".opencode/opencode.json", ".opencode/opencode.jsonc"):
            require(args.uninstall or not (ROOT / other).exists(), f"Add {NAME} to {other} manually. See docs/mcp.md.")
    command = None if args.uninstall else [
        str(Path(__file__).resolve().parent / NAME), "mcp", *(["--read-only"] if args.read_only else [])]
    # Work out every file before writing the first one.
    changes = {}
    for client in dict.fromkeys(clients):
        registered(client)
        changes[ROOT / CLIENTS[client]] = settings(client, command)
    if command:
        print("Command:", " ".join(command))
    if args.dry_run:
        print("Would change", *(path.relative_to(ROOT) for path in changes))
        return
    if command:
        check(command)
    for path, text in changes.items():
        write(path, text)
        print("Removed from" if args.uninstall else "Registered in", path.relative_to(ROOT))
    print("Reconnect your client." + (" Keep these files local: they hold a path on this computer." if command else ""))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError) as error:
        sys.exit(f"blood-3d: {error}")
