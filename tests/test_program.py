"""Runs the built program from outside: pictures, both doors, live reload, the window and Blender.

    python3 -m unittest discover -s tests          (after tools/build.sh)

B3D names another binary. Tests that need a graphics card, Xvfb or Blender say so when they skip.
"""
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import time
import unittest
import zlib

ROOT = Path(__file__).resolve().parent.parent
PROGRAM = os.environ.get("B3D", str(ROOT / "build" / "blood-3d"))
ART = ROOT / "examples" / "observatory" / "art"
BLENDER = os.environ.get("BLENDER") or shutil.which("blender")


def cli(*args, ok=True, **more):
    r = subprocess.run([PROGRAM, *map(str, args)], capture_output=True, text=True, timeout=120, **more)
    assert r.returncode == (0 if ok else 1), (args, r.returncode, r.stdout, r.stderr)
    return json.loads(r.stdout)


def mcp(calls):
    lines = [{"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}}, {"jsonrpc": "2.0", "method": "notifications/initialized"}]
    lines += [{"jsonrpc": "2.0", "id": i + 1, "method": "tools/call", "params": {"name": n, "arguments": a}} for i, (n, a) in enumerate(calls)]
    r = subprocess.run([PROGRAM, "mcp"], input="".join(json.dumps(x) + "\n" for x in lines), capture_output=True, text=True, timeout=120)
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
        self.assertEqual(len(listed), 17)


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
