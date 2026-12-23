"""Runs the built program from outside: pictures, both doors, live reload, the window and Blender.

    python3 -m unittest discover -s tests          (after tools/build.sh)

B3D names another binary. Tests that need a graphics card, Xvfb or Blender say so when they skip.
"""
import ctypes
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import threading
import time
import unittest
import zlib

ROOT = Path(__file__).resolve().parent.parent
PROGRAM = os.environ.get("B3D", str(ROOT / "build" / "blood-3d"))
ART = ROOT / "examples" / "observatory" / "art"
BLENDER = os.environ.get("BLENDER") or shutil.which("blender")
os.environ["BLOOD_3D_NO_LOG"] = "1"  # keeps test calls out of the usage log of whoever runs them


def cli(*args, ok=True, **more):
    r = subprocess.run([PROGRAM, *map(str, args)], capture_output=True, text=True, timeout=120, **more)
    assert r.returncode == (0 if ok else 1), (args, r.returncode, r.stdout, r.stderr)
    return json.loads(r.stdout)


def mcp(calls, **more):
    lines = [{"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}}, {"jsonrpc": "2.0", "method": "notifications/initialized"}]
    lines += [{"jsonrpc": "2.0", "id": i + 1, "method": "tools/call", "params": {"name": n, "arguments": a}} for i, (n, a) in enumerate(calls)]
    r = subprocess.run([PROGRAM, "mcp"], input="".join(json.dumps(x) + "\n" for x in lines), capture_output=True, text=True, timeout=120, **more)
    answers = [json.loads(x) for x in r.stdout.splitlines()]
    assert [a["id"] for a in answers] == list(range(len(calls) + 1)), r.stdout[:2000]
    return [a["result"] for a in answers[1:]]


def pixels(path):
    """Decodes an 8-bit PNG without help, to check the encoder as well."""
    data = Path(path).read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    at, packed = 8, b""
    while at < len(data):
        n, kind = struct.unpack_from(">I4s", data, at)
        body = data[at + 8 : at + 8 + n]
        assert zlib.crc32(kind + body) == struct.unpack_from(">I", data, at + 8 + n)[0]
        if kind == b"IHDR":
            w, h, depth, form = struct.unpack_from(">IIBB", body)
            assert depth == 8 and form in (2, 6)
        if kind == b"IDAT":
            packed += body
        at += 12 + n
    size = 3 if form == 2 else 4
    raw, step, last, rows = zlib.decompress(packed), w * size, bytearray(w * size), []
    for y in range(h):
        mode, line = raw[y * (step + 1)], bytearray(raw[y * (step + 1) + 1 : (y + 1) * (step + 1)])
        for i in range(step):
            a, b, c = line[i - size] if i >= size else 0, last[i], last[i - size] if i >= size else 0
            near = min((abs(b - c), 0, a), (abs(a - c), 1, b), (abs(a + b - 2 * c), 2, c))[2]
            line[i] = (line[i] + (0, a, b, (a + b) // 2, near)[mode]) & 255
        rows.append([tuple(line[i : i + 3]) for i in range(0, step, size)])
        last = line
    return rows


def screen(display):
    """Tells whether a pixel of an X11 screen is anything but black."""
    x = ctypes.CDLL("libX11.so.6")
    p, n, i = ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int
    for name, out, takes in [("XOpenDisplay", p, [ctypes.c_char_p]), ("XDefaultRootWindow", n, [p]), ("XGetImage", p, [p, n, i, i, i, i, n, i]), ("XGetPixel", n, [p, i, i])]:
        getattr(x, name).restype, getattr(x, name).argtypes = out, takes
    d = x.XOpenDisplay(display.encode())
    return lambda a, b: x.XGetPixel(x.XGetImage(d, x.XDefaultRootWindow(d), a, b, 1, 1, 0xFFFFFFFF, 2), 0, 0) & 0xFFFFFF != 0


class Program(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)
        self.scene = self.dir / "s.json"

    def start(self, *changes):
        cli("open", self.scene, "--new")
        return cli("edit", self.scene, "--changes", "-", input=json.dumps(list(changes)))

    def draw(self, name="p.png", **args):
        out = self.dir / name
        size = {"width": 160, "height": 96, "passes": 16, **args}
        cli("render", self.scene, "--out", out, *[x for k, v in size.items() for x in (f"--{k}", v)])
        return out


BALL = {"do": "add", "id": "ball", "shape": {"kind": "sphere", "radius": 0.5}, "material": {"color": "#e02020"}}
LOOK = {"do": "camera", "eye": [0, 0.5, 4], "target": [0, 0.5, 0], "fov": 30}


class Pictures(Program):
    def test_what_is_drawn_is_what_the_scene_says(self):
        self.start(BALL, LOOK)
        first = self.draw()
        p = pixels(first)
        self.assertEqual((len(p[0]), len(p)), (160, 96))
        r, g, b = p[48][80]
        self.assertTrue(r > 120 and r > 2 * g and r > 2 * b, p[48][80])
        sky = p[2][2]
        self.assertTrue(max(sky) - min(sky) < 40 and min(sky) > 150, sky)
        # Down in front of the ball its shadow side meets the floor, away from it the floor is bright.
        self.assertLess(sum(p[75][80]), sum(p[75][8]))
        self.assertEqual(first.read_bytes(), self.draw("again.png").read_bytes(), "two runs draw the same picture")
        cli("update", self.scene, "--id", "ball", "--hidden")
        self.assertLess(max(pixels(self.draw())[48][80]) - min(pixels(self.draw())[48][80]), 40)

    def test_light_and_material_reach_the_picture(self):
        glow = {**BALL, "material": {"color": "#000000", "glow": "#20ff20", "strength": 2}}
        self.start(glow, LOOK, {"do": "light", "id": "sun", "intensity": 0}, {"do": "environment", "ambient": 0})
        p = pixels(self.draw())
        self.assertTrue(p[48][80][1] > 180 and p[48][80][0] < 150, p[48][80])
        self.assertLess(max(p[90][5]), 12, "without light the floor is black")
        cli("light", self.scene, "--id", "lamp", "--position", "0,3,2", "--intensity", 60)
        self.assertGreater(max(pixels(self.draw())[90][80]), 60)
        cli("update", self.scene, "--id", "ball", "--material", '{"opacity":0.3,"glow":null}')
        self.assertLess(pixels(self.draw())[48][80][1], 150)

    def test_one_session_draws_scene_after_scene_like_new_ones(self):
        shutil.copy(ART / "plinth.glb", self.dir)
        self.start(BALL, LOOK)
        rich = self.dir / "rich.json"
        cli("open", rich, "--new")
        cli("edit", rich, "--changes", "-", input=json.dumps([{"do": "add", "id": "p", "shape": {"kind": "model", "file": "plinth.glb"}}, {"do": "camera", "fit": "p"}]))
        size = {"width": 96, "height": 64, "passes": 4}
        order = [rich, self.scene, rich]
        mcp([("render", {"scene": str(s), "out": str(self.dir / f"m{i}.png"), **size}) for i, s in enumerate(order)])
        for i, s in enumerate(order):
            cli("render", s, "--out", self.dir / "alone.png", *[x for k, v in size.items() for x in (f"--{k}", v)])
            self.assertEqual((self.dir / f"m{i}.png").read_bytes(), (self.dir / "alone.png").read_bytes(), i)

    def test_a_falling_body_is_shown_at_the_tick_asked_for(self):
        self.start({**BALL, "position": [0, 5, 0], "body": {"velocity": [1, 0, 0]}}, LOOK)
        cli("step", self.scene, "--ticks", 10)
        look = ("render", self.scene, "--out", self.dir / "t.png", "--width", 32, "--height", 32, "--passes", 1, "--tick")
        ahead = cli(*look, 40)
        self.assertIn("saved tick 10", cli(*look, 9, ok=False)["error"]["says"])
        self.assertEqual(cli("step", self.scene, "--ticks", 30)["hash"], ahead["hash"])

    def test_a_skin_moves_and_a_sheet_shows_all_sides(self):
        shutil.copy(ART / "flag.glb", self.dir)
        self.start({"do": "add", "id": "flag", "shape": {"kind": "model", "file": "flag.glb", "clip": "Wave"}}, {"do": "camera", "fit": "flag", "azimuth": 0})
        self.assertNotEqual(self.draw(tick=0).read_bytes(), self.draw("b.png", tick=30).read_bytes())
        self.assertEqual(cli("open", self.scene)["tick"], 0, "looking at another tick changes nothing")
        out = self.dir / "sheet.png"
        data = cli("turnaround", self.scene, "--out", out, "--views", 6, "--columns", 3, "--width", 80, "--height", 64, "--passes", 4)
        p = pixels(out)
        self.assertEqual((len(p[0]), len(p)), (3 * 80 + 4, 2 * 64 + 2))
        self.assertEqual(data["azimuths"], [30, 90, 150, 210, 270, 330])
        self.assertEqual(p[64][100], (255, 255, 255))

    def test_broken_files_end_in_words(self):
        good = (ART / "rock.glb").read_bytes()
        for i, data in enumerate([b"", good[:50], good[:-9], b"x" + good[1:], good.replace(b'"POSITION":0', b'"POSITION":9')]):
            (self.dir / "m.glb").write_bytes(data)
            self.assertIn("bad_glb", cli("inspect", self.dir / "m.glb", ok=False)["error"]["code"], i)
        self.start({"do": "add", "id": "m", "shape": {"kind": "model", "file": "m.glb"}})
        self.assertEqual(cli("render", self.scene, ok=False)["error"]["code"], "bad_glb")
        self.assertEqual(cli("validate", self.scene)["findings"][0]["code"], "bad_glb")


class Doors(Program):
    def test_mcp_and_command_line_do_the_same(self):
        shutil.copy(ART / "rock.glb", self.dir)
        steps = [
            ("open", {"new": True, "name": "two doors"}),
            ("add", {"id": "rock", "shape": {"kind": "model", "file": "rock.glb"}, "scale": 2}),
            ("add", {"id": "top", "shape": {"kind": "box", "size": [0.3, 0.3, 0.3], "bevel": 0.03}, "on": "rock", "motion": [{"kind": "spin", "amount": 90}]}),
            ("edit", {"changes": [{"do": "transform", "id": "top", "turn": [0, 10, 0]}, {"do": "update", "id": "rock", "material": {"color": "#667788"}}, BALL, {"do": "transform", "id": "ball", "move": [2, 1, 0]}]}),
            ("camera", {"fit": "scene", "azimuth": 40}), ("light", {"id": "sun", "elevation": 25}), ("environment", {"fog": [8, 40]}),
            ("step", {"ticks": 45}), ("validate", {}), ("inspect", {}), ("remove", {"id": "ball"}),
            ("render", {"width": 200, "height": 120, "passes": 8}), ("turnaround", {"width": 80, "height": 60, "passes": 4}), ("add", {"id": "top"}),
        ]
        sides = {}
        for door in ("cli", "mcp"):
            home = self.dir / door
            home.mkdir()
            shutil.copy(self.dir / "rock.glb", home)
            calls = [(n, {"scene": str(home / "s.json"), **a, **({"out": str(home / f"{n}.png")} if n in ("render", "turnaround") else {})}) for n, a in steps]
            if door == "mcp":
                results = mcp(calls)
                answers = [json.loads(r["content"][0]["text"]) for r in results]
                self.assertEqual([c["type"] for c in results[11]["content"]], ["text", "image"])
                self.assertTrue(results[13]["isError"])
            else:
                answers = []
                for name, args in calls:
                    words = [name, args.pop("scene")]
                    for k, v in args.items():
                        words += [f"--{k}"] if v is True else [f"--{k}", v if isinstance(v, str) else json.dumps(v)]
                    answers.append(cli(*words, ok=name != "add" or args != {"id": "top"}))
            for a in answers:
                a.pop("stats", None)
            sides[door] = json.dumps(answers).replace(str(home), ""), [(home / f).read_bytes() for f in ("s.json", "render.png", "turnaround.png")]
        self.assertEqual(sides["cli"][0], sides["mcp"][0])
        self.assertTrue(sides["cli"][1] == sides["mcp"][1], "the scene file and both pictures are the same, byte for byte")

    def test_help_names_every_tool(self):
        text = subprocess.run([PROGRAM, "--help"], capture_output=True, text=True).stdout
        listed = json.loads(subprocess.run([PROGRAM, "mcp"], input='{"jsonrpc":"2.0","id":1,"method":"tools/list"}\n', capture_output=True, text=True).stdout)["result"]["tools"]
        for t in listed:
            self.assertIn(f"\n  {t['name']} ", text)
        self.assertEqual(len(listed), 18)


class Usage(Program):
    def setUp(self):
        super().setUp()
        self.log = self.dir / "state" / "blood-3d" / "usage.jsonl"
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("BLOOD_3D_")} | {"XDG_STATE_HOME": str(self.dir / "state")}

    def lines(self):
        return [json.loads(x) for x in self.log.read_text().splitlines()]

    def test_both_doors_write_the_same_private_lines(self):
        steps = [("open", {"new": True}, ""), ("validate", {}, ""), ("add", {"nope": "1"}, "bad_argument"), ("open", {"new": True}, "scene_exists"), ("private words", {}, "bad_command"), ("guide", {}, "")]
        start = time.time() * 1000
        for name, args, err in steps:
            words = [name] + ([] if name == "guide" else [self.scene]) + [w for k, v in args.items() for w in ([f"--{k}"] if v is True else [f"--{k}", v])]
            r = subprocess.run([PROGRAM, *map(str, words)], capture_output=True, text=True, env=self.env)
            self.assertEqual(r.returncode, 1 if err else 0, r.stdout)
        self.scene.unlink()
        mcp([(n, a if n == "guide" else {"scene": str(self.scene), **a}) for n, a, _ in steps], env=self.env)
        rows = self.lines()
        self.assertEqual([(r["surface"], r["cmd"], r["ok"], r["err"]) for r in rows], [(s, "unknown" if e == "bad_command" else n, not e, e) for s in ("cli", "mcp") for n, _, e in steps])
        for r in rows:
            self.assertEqual(list(r), ["ts", "tool", "surface", "cmd", "ms", "ok", "err"])
            self.assertTrue(start - 1 <= r["ts"] <= time.time() * 1000 and type(r["ms"]) is int and r["ms"] < 60000, r)
        self.assertNotIn("private", self.log.read_text())
        self.assertNotIn(str(self.dir), self.log.read_text())
        self.assertEqual([p.stat().st_mode & 0o777 for p in (self.log.parent, self.log)], [0o700, 0o600])

    def test_it_can_be_turned_off_or_moved(self):
        for more in ({"BLOOD_3D_NO_LOG": "1"}, {"BLOOD_3D_NO_LOG": "1", "BLOOD_3D_LOG_FILE": str(self.dir / "x" / "u.jsonl")}):
            cli("open", self.dir / "none.json", ok=False, env=self.env | more)
            mcp([("guide", {})], env=self.env | more)
        self.assertEqual(list(self.dir.iterdir()), [])
        moved = self.dir / "x" / "u.jsonl"
        cli("open", self.scene, "--new", env=self.env | {"BLOOD_3D_LOG_FILE": str(moved)})
        self.assertEqual((json.loads(moved.read_text())["cmd"], self.log.exists()), ("open", False))

    def test_a_log_that_cannot_be_written_changes_nothing(self):
        cli("open", self.scene, "--new")
        want = cli("validate", self.scene)
        os.mkfifo(self.dir / "pipe")
        (self.dir / "closed").mkdir(mode=0o500)
        for bad in (self.dir, self.scene / "u.jsonl", self.dir / "pipe", self.dir / "closed" / "u.jsonl", Path("/dev/full")):
            r = subprocess.run([PROGRAM, "validate", self.scene], capture_output=True, text=True, timeout=10, env=self.env | {"BLOOD_3D_LOG_FILE": str(bad)})
            self.assertEqual((r.returncode, json.loads(r.stdout), r.stderr), (0, want, ""), bad)

    def test_calls_at_the_same_time_all_get_a_whole_line(self):
        def one(i):
            if i % 2:
                mcp([("guide", {})] * 100, env=self.env)
            else:
                for _ in range(20):
                    cli("open", self.dir / "none.json", ok=False, env=self.env)
        many = [threading.Thread(target=one, args=(i,)) for i in range(12)]
        for t in many:
            t.start()
        for t in many:
            t.join()
        rows = self.lines()
        self.assertEqual((len(rows), sum(r["surface"] == "mcp" for r in rows)), (720, 600))
        got = cli("usage", env=self.env)
        self.assertEqual((got["calls"], got["mcp"], got["errors"]), (720, 600, {"no_file": 120}))

    def test_usage_is_the_same_through_both_doors(self):
        self.log.parent.mkdir(parents=True)
        now = int(time.time() * 1000)
        rows = [{"ts": now - d * 86400000 - 1000, "tool": "blood-3d", "surface": s, "cmd": c, "ms": ms, "ok": not e, "err": e} for d, s, c, ms, e in
                [(0, "cli", "render", 900, ""), (0, "mcp", "render", 100, ""), (1, "mcp", "add", 1, "id_taken"), (5, "mcp", "add", 3, ""), (40, "cli", "open", 2, "")]]
        # Older than the newest 16 MB, so it is not counted. The part of it that is still read is cut off at the end of the line.
        self.log.write_text("#" * (1 << 24) + "\n" + "".join(json.dumps(r) + "\n" for r in rows))
        env = self.env | {"BLOOD_3D_NO_LOG": "1"}
        for args, calls in ({}, 5), ({"days": 7}, 4), ({"days": 0.5}, 2):
            a = cli("usage", *[x for k, v in args.items() for x in (f"--{k}", v)], env=env)
            self.assertEqual(a, json.loads(mcp([("usage", args)], env=env)[0]["content"][0]["text"]))
            self.assertEqual(a["calls"], calls)
        self.assertEqual(a["commands"], [{"cmd": "render", "calls": 2, "failed": 0, "errors": {}, "median_ms": 100, "p95_ms": 900}])

    def test_watch_and_view_write_one_line(self):
        self.start(BALL)
        subprocess.run([PROGRAM, "watch", self.scene, "--out", self.dir / "w.png", "--width", "32", "--height", "32", "--passes", "1", "--times", "1"], env=self.env, check=True, capture_output=True)
        cli("view", self.scene, ok=False, env={k: v for k, v in self.env.items() if k != "DISPLAY"})
        rows = [(r["cmd"], r["err"]) for r in self.lines()]
        if shutil.which("xvfb-run"):
            subprocess.run(["xvfb-run", "-a", PROGRAM, "view", self.scene, "--frames", "5"], env=self.env, check=True, capture_output=True, timeout=60)
            self.assertEqual([(r["cmd"], r["err"]) for r in self.lines()[2:]], [("view", "")])
        self.assertEqual(rows, [("watch", ""), ("view", "no_display")])


class Live(Program):
    def test_watch_draws_again_after_a_save_and_survives_a_broken_one(self):
        shutil.copy(ART / "rock.glb", self.dir / "m.glb")
        self.start({"do": "add", "id": "m", "shape": {"kind": "model", "file": "m.glb"}})
        p = subprocess.Popen([PROGRAM, "watch", self.scene, "--out", self.dir / "w.png", "--width", "64", "--height", "64", "--passes", "2", "--times", "3"], stdout=subprocess.PIPE, text=True)
        self.addCleanup(p.stdout.close)
        self.addCleanup(p.kill)
        first = json.loads(p.stdout.readline())
        (self.dir / "m.glb").write_bytes(b"half a file")
        self.assertEqual(json.loads(p.stdout.readline())["error"]["code"], "bad_glb")
        shutil.copy(ART / "bench.glb", self.dir / "new.glb")
        os.replace(self.dir / "new.glb", self.dir / "m.glb")
        self.assertEqual(json.loads(p.stdout.readline())["hash"], first["hash"])
        self.assertEqual(p.wait(10), 0)
        self.assertGreater((self.dir / "w.png").stat().st_size, 500)

    @unittest.skipUnless(shutil.which("xvfb-run"), "needs Xvfb")
    def test_the_window_opens_plays_and_closes(self):
        self.start(BALL, LOOK)
        before = self.scene.read_bytes()
        r = subprocess.run(["xvfb-run", "-a", PROGRAM, "view", self.scene, "--frames", "20"], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(json.loads(r.stdout.splitlines()[-1])["frames"], 20)
        self.assertEqual(before, self.scene.read_bytes(), "the window never writes")

    @unittest.skipUnless(shutil.which("Xvfb") and shutil.which("xdotool"), "needs Xvfb and xdotool")
    def test_a_paused_window_follows_its_size_and_the_saved_lens(self):
        self.start(BALL, LOOK)
        server = subprocess.Popen(["Xvfb", "-displayfd", "1", "-screen", "0", "800x600x24", "-nolisten", "tcp"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        self.addCleanup(server.stdout.close)
        self.addCleanup(server.wait)
        self.addCleanup(server.kill)
        env = {**os.environ, "DISPLAY": ":" + server.stdout.readline().strip()}
        do = lambda *words: subprocess.run(["xdotool", *map(str, words)], env=env, check=True, timeout=10)
        p = subprocess.Popen([PROGRAM, "view", self.scene], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, env=env)
        self.addCleanup(p.stdout.close)
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        # Reading a line must not wait forever.
        limit = threading.Timer(80, p.kill)
        limit.start()
        self.addCleanup(limit.cancel)
        self.assertIn("Drag to turn", p.stdout.readline())

        def rest():
            """Waits until the window only sleeps, which means that its picture is finished."""
            used = lambda: sum(map(int, Path(f"/proc/{p.pid}/stat").read_text().rsplit(")", 1)[1].split()[11:13]))
            before = -100
            while (now := used()) - before > 5:
                before = now
                time.sleep(0.5)

        size = lambda w, h: do("search", "--sync", "--name", "blood-3d", "windowsize", w, h)
        lit = screen(env["DISPLAY"])
        size(120, 90)
        # The window handles one key in each picture, so give it time between them.
        for words in [("mousemove", 60, 45, "mousedown", 1, "mousemove", 90, 45, "mouseup", 1), ("key", "c"), ("key", "space")]:
            do(*words)
            time.sleep(0.5)
        turned = json.loads(p.stdout.readline())
        self.assertLess(turned["eye"][0], -0.5)
        rest()
        size(300, 200)
        end = time.monotonic() + 15
        while not lit(280, 180) and time.monotonic() < end:
            time.sleep(0.05)
        self.assertTrue(lit(280, 180), "the new corner of the window is drawn")
        cli("camera", self.scene, "--fov", 60)
        time.sleep(1)
        do("key", "c")
        self.assertEqual(json.loads(p.stdout.readline()), {**turned, "fov": 60}, "the lens changes, the view stays")
        do("key", "Escape")
        self.assertEqual(p.wait(10), 0)

    def test_without_a_display_the_window_says_so(self):
        self.start(BALL)
        self.assertEqual(cli("view", self.scene, ok=False, env={k: v for k, v in os.environ.items() if k != "DISPLAY"})["error"]["code"], "no_display")

    @unittest.skipUnless(BLENDER, "needs Blender (set BLENDER)")
    def test_blender_round_trip(self):
        self.start(BALL, {"do": "add", "id": "arm", "parent": "ball", "position": [0, 1, 0], "shape": {"kind": "box"}, "material": {"color": "#4080c0"}})
        cli("export", self.scene, "--out", self.dir / "a.glb")
        code = f"import bpy;bpy.ops.wm.read_factory_settings(use_empty=True);bpy.ops.import_scene.gltf(filepath=r'{self.dir}/a.glb');assert bpy.data.objects['arm'].parent.name=='ball';bpy.ops.wm.save_as_mainfile(filepath=r'{self.dir}/a.blend')"
        for args in (["--factory-startup", "--python-expr", code], [str(self.dir / "a.blend"), "-P", str(ROOT / "tools" / "blender_export.py"), "--", str(self.dir / "b.glb")]):
            r = subprocess.run([BLENDER, "-b", "-t", "2", "--python-exit-code", "1", *args], capture_output=True, text=True, timeout=90)
            self.assertEqual(r.returncode, 0, r.stdout[-1500:] + r.stderr[-1500:])
        a, b = cli("inspect", self.dir / "a.glb"), cli("inspect", self.dir / "b.glb")
        self.assertEqual((a["triangles"], a["bounds"]), (b["triangles"], b["bounds"]))


if __name__ == "__main__":
    unittest.main()
