"""The window and Blender, run from outside, and the fixtures that other Python tests share.

Pictures, both doors and the log are in core/src/pictures_tests.blood and core/src/doors_tests.blood.

    python3 -m unittest discover -s tests          (after building the targets in docs/verification.md)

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
BLENDER = os.environ.get("BLENDER") or shutil.which("blender")
os.environ["BLOOD_3D_NO_LOG"] = "1"  # keeps test calls out of the usage log of whoever runs them


def cli(*args, ok=True, **more):
    r = subprocess.run([PROGRAM, *map(str, args)], capture_output=True, text=True, timeout=120, **more)
    assert r.returncode == (0 if ok else 1), (args, r.returncode, r.stdout, r.stderr)
    return json.loads(r.stdout)


def mcp(calls, *, timeout=120, **more):
    lines = [{"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "test", "version": "0.1"}}}, {"jsonrpc": "2.0", "method": "notifications/initialized"}]
    lines += [{"jsonrpc": "2.0", "id": i + 1, "method": "tools/call", "params": {"name": n, "arguments": a}} for i, (n, a) in enumerate(calls)]
    r = subprocess.run([PROGRAM, "mcp"], input="".join(json.dumps(x) + "\n" for x in lines), capture_output=True, text=True, timeout=timeout, **more)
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


def png(w, h, pixel):
    """An 8-bit PNG whose colours come from pixel(x, y)."""
    chunk = lambda kind, body: struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    rows = b"".join(b"\0" + bytes(v for x in range(w) for v in pixel(x, y)) for y in range(h))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")


def board(path, images=(), tangent=None, normal=(0, 0, 1), joints=False, skin=False, more=0, atlas=False, min_filter=None, vertex_color=None, **material):
    """A GLB with one upright board of 2 x 2 metres that faces +z, with one picture over all of it.

    `more` adds that many times 96,000 triangles without any size."""
    corners = [(-1, 0), (1, 0), (1, 2), (-1, 2)]
    parts = [struct.pack("<12f", *[v for x, y in corners for v in (x, y, 0)]), struct.pack("<12f", *[*normal] * 4), struct.pack("<8f", 0, 1, 1, 1, 1, 0, 0, 0), struct.pack("<6I", 0, 1, 2, 0, 2, 3), *images, struct.pack("<16f", *(tangent or (1, 0, 0, 1)) * 4), bytes(16), struct.pack("<16f", *(1, 0, 0, 0) * 4), bytes(288000)]
    if atlas:
        coords = (1, 1, 0, 1, 0, 0, 1, 0) if atlas is True else atlas
        parts.append(struct.pack("<8f", *coords))
    if vertex_color:
        parts.append(struct.pack("<12f", *(vertex_color * 4)))
    views, blob = [], b""
    for p in parts:
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(p)})
        blob += p + b"\0" * (-len(p) % 4)
    form = lambda i, kind, n, component=5126: {"bufferView": i, "componentType": component, "count": n, "type": kind}
    rest = 5 + len(images)
    parts = {"POSITION": 0, "NORMAL": 1, "TEXCOORD_0": 2, **({"TANGENT": 4} if tangent else {}), **({"JOINTS_0": 5, "WEIGHTS_0": 6} if joints or skin else {})}
    dots = {"material": 0, "indices": 7, "attributes": parts}
    doc = {
        "asset": {"version": "2.0"}, "buffers": [{"byteLength": len(blob)}], "bufferViews": views, "nodes": [{"mesh": 0, "skin": 0}, {}] if skin else [{"mesh": 0}], "materials": [material],
        "accessors": [form(0, "VEC3", 4), form(1, "VEC3", 4), form(2, "VEC2", 4), form(3, "SCALAR", 6, 5125), form(rest - 1, "VEC4", 4), form(rest, "VEC4", 4, 5121), form(rest + 1, "VEC4", 4), form(rest + 2, "SCALAR", 288000, 5121)],
        "images": [{"bufferView": 4 + i, "mimeType": "image/png"} for i in range(len(images))], "textures": [{"source": i} for i in range(len(images))],
        "meshes": [{"primitives": [{"material": 0, "indices": 3, "attributes": parts}, *[dots] * more]}],
        **({"skins": [{"joints": [1]}]} if skin else {}),
    }
    if atlas:
        parts["TEXCOORD_1"] = len(doc["accessors"])
        doc["accessors"].append(form(rest + 3, "VEC2", 4))
    if vertex_color:
        parts["COLOR_0"] = len(doc["accessors"])
        doc["accessors"].append(form(len(views) - 1, "VEC3", 4))
    if min_filter is not None:
        doc["samplers"] = [{"minFilter": min_filter}]
        for t in doc["textures"]:
            t["sampler"] = 0
    text = json.dumps(doc).encode()
    text += b" " * (-len(text) % 4)
    Path(path).write_bytes(struct.pack("<5I", 0x46546C67, 2, 28 + len(text) + len(blob), len(text), 0x4E4F534A) + text + struct.pack("<2I", len(blob), 0x004E4942) + blob)


def light_chart(folder):
    # UV1 runs in the opposite direction to UV0. The red paint receives
    # 0.6 linear light and green gets about a quarter of that. Keep both
    # samples below the Neutral highlight roll-off to test purity.
    paint = png(16, 16, lambda x, y: (250, 1, 1) if x < 8 else (1, 250, 1))
    light = png(16, 16, lambda x, y: (255, 255, 255) if x >= 8 else (137, 137, 137))
    ao = png(16, 16, lambda x, y: (64 if x >= 8 else 192, 0, 0))
    board(folder / "wall.glb", [paint, light, ao], atlas=True, min_filter=9729,
          occlusionTexture=dict(index=2, texCoord=1),
          pbrMetallicRoughness=dict(baseColorTexture=dict(index=0), metallicFactor=0),
          emissiveFactor=[.6, .6, .6], emissiveTexture=dict(index=1, texCoord=1), extras=dict(blood_irradiance=True))
    return dict(id="wall", shape=dict(kind="model", file="wall.glb"))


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


class Live(Program):
    @unittest.skipUnless(shutil.which("xvfb-run"), "needs Xvfb")
    def test_the_window_opens_plays_and_closes(self):
        self.start(BALL, LOOK)
        before = self.scene.read_bytes()
        log = self.dir / "usage.jsonl"
        env = {k: v for k, v in os.environ.items() if k != "BLOOD_3D_NO_LOG"} | {"BLOOD_3D_LOG_FILE": str(log)}
        r = subprocess.run(["xvfb-run", "-a", PROGRAM, "view", self.scene, "--frames", "20"], capture_output=True, text=True, timeout=60, env=env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(json.loads(r.stdout.splitlines()[-1])["frames"], 20)
        self.assertEqual(before, self.scene.read_bytes(), "the window never writes")
        self.assertEqual([(r["cmd"], r["err"]) for r in map(json.loads, log.read_text().splitlines())], [("view", "")])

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

        def camera(good):
            """Presses C until the window prints a camera that is `good`. How long it takes to get there depends on the machine."""
            end = time.monotonic() + 20
            while True:
                do("key", "c")
                now = json.loads(p.stdout.readline())
                if good(now) or time.monotonic() > end:
                    return now
                time.sleep(0.05)

        do("mousemove", 60, 45, "mousedown", 1, "mousemove", 90, 45, "mouseup", 1)
        turned = camera(lambda c: c["eye"][0] < -0.5)
        self.assertLess(turned["eye"][0], -0.5)
        do("key", "space")
        rest()
        size(300, 200)
        end = time.monotonic() + 15
        while not lit(280, 180) and time.monotonic() < end:
            time.sleep(0.05)
        self.assertTrue(lit(280, 180), "the new corner of the window is drawn")
        cli("camera", self.scene, "--fov", 60)
        self.assertEqual(camera(lambda c: c["fov"] == 60), {**turned, "fov": 60}, "the lens changes, the view stays")
        do("key", "Escape")
        self.assertEqual(p.wait(10), 0)

    def game(self, *args):
        return [str(Path(PROGRAM).with_name("lamplighter")), "--scene", str(ROOT / "games" / "lamplighter" / "scene.json"), *map(str, args)]

    @unittest.skipUnless(shutil.which("xvfb-run") and shutil.which("xdotool"), "needs Xvfb and xdotool")
    def test_real_keys_move_the_player_in_the_window(self):
        play = "\"$@\" & p=$!; sleep 4; xdotool keydown d; sleep 1.5; xdotool keyup d; sleep .3; xdotool key Escape; wait $p"
        r = subprocess.run(["xvfb-run", "-a", "bash", "-c", play, "game", *self.game()], capture_output=True, text=True, timeout=60, env={**os.environ, "B3D_SOFTWARE": "1"})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertGreater(json.loads(r.stdout)["at"][0], 1.4)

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
