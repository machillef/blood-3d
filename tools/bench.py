"""Measure the built program on the showcase scene and print a Markdown table. Takes about a minute.

    python3 tools/bench.py          (after tools/build.sh, on an otherwise idle machine)
"""
import argparse
import json
import os
from pathlib import Path
from statistics import median
import subprocess
import tempfile
import time

os.environ["BLOOD_3D_NO_LOG"] = "1"
ROOT = Path(__file__).resolve().parent.parent
PROGRAM, SCENE = ROOT / "build" / "blood-3d", ROOT / "examples" / "observatory" / "observatory.json"
YARD = ROOT / "examples" / "yard" / "yard.json"


def run(*args, **env):
    """Seconds, peak megabytes and the answer of one whole process."""
    start = time.perf_counter()
    p = subprocess.Popen([PROGRAM, *map(str, args)], stdout=subprocess.PIPE, env={**os.environ, **env})
    out = p.stdout.read()
    p.stdout.close()
    _, status, use = os.wait4(p.pid, 0)
    p.returncode = os.waitstatus_to_exitcode(status)
    assert p.returncode == 0, out
    return time.perf_counter() - start, use.ru_maxrss / 1024, json.loads(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-software", action="store_true", help="continue on a software Vulkan adapter")
    args = parser.parse_args()
    rows = [("Program", f"{PROGRAM.stat().st_size / 1e6:.1f} MB"), ("wgpu-native library", f"{(PROGRAM.parent / 'libwgpu_native.so').stat().st_size / 1e6:.1f} MB")]
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "x.png")
        render = ("render", SCENE, "--out", out)
        # An empty shader cache is what the first run on a machine sees.
        cold = []
        for _ in range(3):
            elapsed, _, result = run(*render, "--passes", 1, MESA_SHADER_CACHE_DIR=tempfile.mkdtemp(dir=tmp))
            card = result["stats"]["card"]
            if not cold:
                print(f"Card: {card}", flush=True)
            if not args.allow_software and "B3D_SOFTWARE" not in os.environ and any(
                name in card.lower() for name in ("llvmpipe", "lavapipe", "swiftshader")
            ):
                raise SystemExit("Software rendering detected. Check GPU access or pass --allow-software.")
            cold.append(elapsed)
        rows.append(("First picture on a machine, 1 pass, whole process", f"{median(cold) * 1e3:.0f} ms"))
        for passes in (1, 128):
            took = [run(*render, "--passes", passes) for _ in range(3)]
            rows.append((f"1280x720, {passes} pass{'es' * (passes > 1)}, whole process", f"{median(t[0] for t in took) * 1e3:.0f} ms, {max(t[1] for t in took):.0f} MB peak"))
        # The same scenes without reflections show what those cost.
        for name, scene in ("The observatory", SCENE), ("The yard", YARD):
            plain = json.loads(scene.read_text().replace('"art/', f'"{scene.parent}/art/'))
            plain["environment"]["reflections"] = False
            Path(tmp, "plain.json").write_text(json.dumps(plain))
            pairs = [[run("render", file, "--out", out) for file in (scene, Path(tmp, "plain.json"))] for _ in range(3)]
            for took, what in zip(zip(*pairs), ("with", "without")):
                rows.append((f"{name} {what} reflections, 1280x720, 64 passes, whole process", f"{median(t[0] for t in took) * 1e3:.0f} ms, {max(t[1] for t in took):.0f} MB peak"))
        took = [run("turnaround", SCENE, "--out", out) for _ in range(3)]
        rows.append(("4 views of 640x480, 64 passes, whole process", f"{median(t[0] for t in took) * 1e3:.0f} ms, {max(t[1] for t in took):.0f} MB peak"))
        rows.append(("validate, whole process", f"{median(run('validate', SCENE)[0] for _ in range(5)) * 1e3:.0f} ms"))
        # One MCP session keeps the card and the models, so later pictures only pay for drawing.
        with subprocess.Popen([PROGRAM, "mcp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as p:
            p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {"protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "bench", "version": "0.1"}}}) + "\n")
            p.stdin.flush()
            assert "result" in json.loads(p.stdout.readline())
            p.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
            p.stdin.flush()
            for passes in (1, 64):
                took = []
                for i in range(5):
                    start = time.perf_counter()
                    p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": i + 1, "method": "tools/call", "params": {"name": "render", "arguments": {"scene": str(SCENE), "out": out, "passes": passes}}}) + "\n")
                    p.stdin.flush()
                    assert not json.loads(p.stdout.readline())["result"].get("isError")
                    took.append(time.perf_counter() - start)
                rows.append((f"1280x720, {passes} pass{'es' * (passes > 1)}, in a running MCP session", f"{median(took[2:]) * 1e3:.0f} ms"))
            p.stdin.close()
    print("\n| What | Median |\n|---|---|")
    for row in rows:
        print("| {} | {} |".format(*row))


if __name__ == "__main__":
    main()
