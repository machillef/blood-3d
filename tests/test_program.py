"""The window and Blender, run from outside, and the scenes that the browser tests share.

Pictures, both doors and the log are in core/src/pictures_tests.blood and core/src/doors_tests.blood.

    python3 -m unittest discover -s tests          (after building the targets in docs/verification.md)

B3D names another binary. Tests that need a graphics card, Xvfb or Blender say so when they skip.
"""
import ctypes
import json
import math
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


def reflected_chart(folder):
    # The factor defaults to one. The map makes the left third stone,
    # the middle half metallic, and the right third fully metallic.
    orm = png(24, 8, lambda x, y: (255, 211, (0, 128, 255)[x // 8]))
    light = png(8, 8, lambda x, y: (255, 255, 255))
    board(folder / "wall.glb", [orm, light], atlas=True,
          pbrMetallicRoughness=dict(metallicRoughnessTexture=dict(index=0)),
          emissiveFactor=[.55, .55, .55], emissiveTexture=dict(index=1, texCoord=1),
          extras=dict(blood_irradiance=True))
    nodes = [dict(id="chart", shape=dict(kind="model", file="wall.glb")),
             dict(id="mirror", position=[0, -.1, 1.8], shape=dict(kind="box", size=[6, .1, 3.5]),
                  material=dict(color="#ffffff", roughness=.04, metallic=1, mirror_y=.1))]
    return nodes, dict(eye=[0, 4, 6], target=[0, 0, 0], ortho=1.92)


def check_reflected_chart(case, row, stride):
    stone, alloy, metal = (row[len(row)//2 + x][0] for x in (-stride, 0, stride))
    case.assertGreater(stone, 165, (stone, alloy, metal))
    case.assertTrue(120 < alloy < 152, (stone, alloy, metal))
    case.assertLess(metal, 9)


def atlas_pair(folder):
    """At 32 px/m each horizontal pixel spans eight texels. Only the centre four belong to the red patch."""
    stripes = png(512, 64, lambda x, y: (255, 0, 0) if 2 <= x % 8 < 6 else (0, 255, 0))
    # Repeat the identical rows to give the mipmapped control an 8x8
    # footprint. An 8x1 footprint lets anisotropic samplers choose different
    # tap locations and weight the same red and green stripes unequally.
    uv = (1, 8, 0, 8, 0, 0, 1, 0)
    nodes = []
    for x, kind in [(-1.5, 9729), (1.5, 9987)]:
        file = f"strip{kind}.glb"
        board(folder / file, [stripes], atlas=uv, min_filter=kind,
              emissiveFactor=[1, 1, 1], emissiveTexture={"index": 0, "texCoord": 1})
        nodes.append(dict(id=f"strip{kind}", position=[x, 0, 0], shape=dict(kind="model", file=file)))
    return nodes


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


def behind_wall():
    block = dict(kind="box", size=[.8, 1, .3], bevel=0)
    actors = [(-1.5, 0), (-.5, 0), (-.5, -.5), (.5, 2), (.5, 0)]
    nodes = [dict(id=f"actor{i}", shape=block, position=[x, 0, z],
                  material=dict(glow="#00bb00", silhouette="#ff0000")) for i, (x, z) in enumerate(actors)]
    nodes.append(dict(id="plain", shape=block, position=[1.5, 0, 0], material=dict(glow="#00bb00")))
    nodes.append(dict(id="wall", shape=dict(kind="box", size=[5, 1, .2], bevel=0),
                      position=[0, 0, 1], material=dict(glow="#0000bb")))
    return nodes, dict(camera=dict(eye=[0, .5, 5], target=[0, .5, 0], ortho=1.5), sun=dict(intensity=0))


def check_silhouette(test, row):
    # One hidden actor, two hidden actors, a visible actor in front
    # of the other two layers, and an unmarked actor behind the wall.
    single, double, front, wall = (row[x] for x in (40, 80, 120, 160))
    test.assertGreater(single[0], 65)
    test.assertGreater(single[2], 55)
    test.assertLess(single[1], 6)
    for i in range(3):
        test.assertAlmostEqual(single[i], double[i], delta=3)
    test.assertGreater(front[1], 120)
    test.assertLess(front[0] + front[2], 6)
    test.assertGreater(wall[2], 120)
    test.assertLess(wall[0] + wall[1], 6)


def priority_wall():
    actors, scene = behind_wall()
    # Behind the wall, the red priority actor must win even when it
    # comes after green. Behind another actor, red must still appear.
    actors[1]["material"]["silhouette"] = "#00ff00"
    for i in (2, 4):
        actors[i]["material"]["silhouette_priority"] = True
    # Protect a visible priority actor from a second priority actor.
    actors.append(dict(actors[4], id="front", position=[1.5, 0, 2]))
    actors.append(dict(actors[4], id="back", position=[1.5, 0, -.5]))
    return actors, scene


def check_priority(test, row):
    single, pair, through, front = (row[x] for x in (40, 80, 120, 160))
    test.assertGreater(single[0], 65)
    for i in range(3):
        test.assertAlmostEqual(pair[i], single[i], delta=3)
    test.assertGreater(through[0], 65)
    test.assertGreater(through[1], 100)
    test.assertLess(through[2], 6)
    test.assertGreater(front[1], 120)
    test.assertLess(front[0] + front[2], 6)


def check_glass(test, row):
    # The marked green actor contributes through a blue pane. Neither
    # the glass nor the geometry behind it should add any red tint.
    test.assertLess(max(r for r, g, b in row[29:51]), 6)
    test.assertGreater(max(g for r, g, b in row[29:51]), 70)
    test.assertGreater(max(b for r, g, b in row[29:51]), 70)


def channel():
    # Looking down at 45 degrees. At each depth the image moves down
    # by cos(45) * tan(refracted angle) * depth rather than sin(45) * depth.
    pool = dict(id="pool", shape=dict(kind="plane", size=[6, 6]),
                material=dict(color="#000000", roughness=.09, water=dict(filter="#80cbff", caustics=0)))
    beds = [dict(id=f"strip{i}", shape=dict(kind="plane", size=[1.3, .22]), position=[(i-1)*1.5, -d, 0],
                 material=dict(glow="#c6c6c6")) for i, d in enumerate((.5, 1, 2))]
    return [pool, *beds], dict(camera=dict(eye=[0, 5, 5], target=[0, 0, 0], ortho=1.5), sun=dict(intensity=0))


def check_channel(test, rows):
    for x, depth, red in [(40, .5, 116), (100, 1, 64), (160, 2, 6)]:
        ys = [j for j, row in enumerate(rows) if row[x][2] > 95]
        test.assertTrue(ys)
        y = (ys[0] + ys[-1]) / 2
        test.assertAlmostEqual(y, 59.5 + 40 * .75 * depth / math.sqrt(4 - 2 * .75**2), delta=1.5)
        # Transmission acts on linear light along the entire refracted ray.
        rgb = max((rows[j][x] for j in ys), key=lambda c: c[0])
        test.assertAlmostEqual(rgb[0], red, delta=5)
        test.assertAlmostEqual(rgb[2], 186, delta=6)


def inclined_glass():
    # An orthographic ray shifts 0.44 m sideways through the tilted plate.
    # Its exit sees a small lamp outside the entry pixel's tile.
    plate = dict(id="window", shape=dict(kind="box", size=[3.8, 1.5, 1], bevel=0), rotation=[0, 45, 0],
                 material=dict(roughness=.055, prism=dict(ior=2)))
    return plate, dict(lights=[dict(id="pin", position=[0, .75, -.82], size=.02, color="#ffffff",
                                   intensity=.017, range=.19, shadows=False)],
                       camera=dict(eye=[0, .75, 6], target=[0, .75, 0], ortho=.75), sun=dict(intensity=0))


def lacquer(folder):
    # A black metal catches a white highlight only in the second band.
    # The others have no coverage, a rough finish or a tilted top layer.
    images = [png(32, 4, f) for f in (
        lambda x, y: (255 if x >= 8 else 0, 255, 0),
        lambda x, y: (0, 255 if 16 <= x < 24 else 38, 0),
        lambda x, y: (188, 128, 239) if x >= 24 else (128, 128, 255))]
    board(folder / "coat.glb", images,
          pbrMetallicRoughness=dict(baseColorFactor=[0, 0, 0, 1], metallicFactor=1, roughnessFactor=1),
          extensions=dict(KHR_materials_clearcoat=dict(
              clearcoatFactor=1, clearcoatRoughnessFactor=1, clearcoatTexture=dict(index=0),
              clearcoatRoughnessTexture=dict(index=1), clearcoatNormalTexture=dict(index=2))))
    return dict(id="plate", shape=dict(kind="model", file="coat.glb")), dict(
        camera=dict(eye=[0, 1, 7], target=[0, 1, 0], ortho=1.2),
        sun=dict(intensity=0.35, azimuth=0, elevation=1))


def reflector():
    # Equal power at the same distance. Only the apparent emitter size changes.
    plate = dict(id="plate", shape=dict(kind="box", size=[7, 4, 0.08]), position=[0, -2, 0],
                 material=dict(roughness=0.15, metallic=1, color="#ffffff"))
    lamps = [dict(id=f"lamp{i}", position=[x, 0, 1.34], size=size, color="#ffffff",
                  intensity=0.27, range=2.9) for i, (x, size) in enumerate([(-1.6, 0), (1.6, 1.2)])]
    return plate, dict(lights=lamps, camera=dict(eye=[0, 0, 7], target=[0, 0, 0], ortho=2.4),
                       sun=dict(intensity=0))


def rough_reflector():
    # At normal incidence, white metal of roughness one reflects a
    # hemispherical source like a point of 4 * integral(z/(1+z), 0..1)
    # times its intensity. Compare the two through the same tone curve.
    plate, scene = reflector()
    plate["material"]["roughness"] = 1
    point, hemisphere = scene["lights"]
    point.update(intensity=2 * 4 * (1 - math.log(2)), shadows=False)
    hemisphere.update(intensity=2, size=2.6, shadows=False)
    return plate, scene


def rain_plate():
    # At tick zero the single drop has passed through the centre of the
    # scene 110 ms ago. Both halves are glossy, only the left has a coat.
    nodes = [
        dict(id="storm", position=[-0.3778, -1, -0.5224], material=dict(opacity=.21),
             shape=dict(kind="rain", size=[4, 4, 4], speed=4, drops=1, seed=1, splash=.63)),
        dict(id="coated", position=[-1, 0, 0], shape=dict(kind="plane", size=[2, 4]),
             material=dict(color="#070607", roughness=1, clearcoat=1, coat_roughness=.167)),
        dict(id="dry", position=[1, 0, 0], shape=dict(kind="plane", size=[2, 4]),
             material=dict(color="#070607", roughness=.167)),
    ]
    return nodes, dict(sun=dict(intensity=.44, azimuth=180, elevation=45, size=1.35),
                       camera=dict(eye=[0, 5, 5], target=[0, 0, 0], ortho=1.2))


def check_rain(test, row):
    # At 200 pixels per metre, only the coated half shows the wavefront.
    values = [pixel[0] for pixel in row]
    test.assertGreater(min(values[:17] + values[94:]), 190)
    test.assertGreater(sum(x < 85 for x in values[40:87]), 12)


def spotlight():
    # 100 pixels per metre at 800x480. A rotated bracket points the
    # local +X axis down -Z, at a wall two metres from the lamp.
    rig = [dict(id="bracket", position=[0, 0, 2], rotation=[0, 90, 0]),
           dict(id="card", position=[0, -2, -.1], shape=dict(kind="box", size=[8, 4, .2]),
                material=dict(color="#aaaaaa", roughness=.92))]
    beam = dict(id="beam", parent="bracket", position=[0, 0, 0], color="#ffffff", intensity=13,
                size=0, range=7, spot=dict(direction=[2, 0, 0], inner=14, outer=32))
    return rig, dict(sun=dict(intensity=0), lights=[beam],
                     camera=dict(eye=[0, 0, 5], target=[0, 0, 0], ortho=2.4))


def check_spot(test, row):
    # Inner radius is 50 px, outer radius 125 px.
    r = [p[0] for p in row]
    test.assertGreater(r[400], 135)
    test.assertGreater(r[450], r[400] - 12)
    test.assertTrue(10 < r[500] < r[450] - 25)
    test.assertLess(max(r[:267] + r[533:]), 4)
    test.assertAlmostEqual(r[299], r[500], delta=4)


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
