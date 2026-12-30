"""Runs the built program from outside: pictures, both doors, live reload, the window and Blender.

    python3 -m unittest discover -s tests          (after building the targets in docs/verification.md)

B3D names another binary. Tests that need a graphics card, Xvfb or Blender say so when they skip.
"""
import ctypes
import hashlib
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
ART = ROOT / "examples" / "observatory" / "art"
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


class Pictures(Program):
    def test_more_passes_preserve_constant_radiance(self):
        # 0.25 adds exactly in half precision. Repeatedly rounding the
        # neighboring 0.18 panel darkened it by 15 codes after 1024 passes.
        nodes = [dict(id=f"panel{i}", position=[i-.5, 0, 0],
                      shape=dict(kind="box", size=[1, 1, .1]),
                      material=dict(color="#000000", glow="#ffffff", strength=value, roughness=1))
                 for i, value in enumerate((.25, .18))]
        self.scene.write_text(json.dumps(dict(blood3d=1, nodes=nodes, floor=dict(show=False),
            camera=dict(eye=[0, .5, 4], target=[0, .5, 0], ortho=.5),
            sun=dict(intensity=0), environment=dict(ambient=0, bloom=0, look="neutral", exposure=1))))
        for passes in (1, 1024):
            row = pixels(self.draw(width=64, height=32, passes=passes))[16]
            for x, expected in ((16, 126), (48, 105)):
                for channel in row[x][:3]:
                    self.assertAlmostEqual(channel, expected, delta=1, msg=(passes, x, row[x]))

    def test_bright_translucent_panel_averages_lit_and_dark_samples(self):
        # The blue surface covers half the samples over black. Its per-pass
        # value exceeds the old 60000 / passes cap, but its average fits.
        panel = dict(id="blue", shape=dict(kind="box", size=[4, 3, .1]),
                     material=dict(color="#000000", glow="#0000ff", strength=2880, opacity=.5, roughness=1))
        self.scene.write_text(json.dumps(dict(blood3d=1, nodes=[panel], floor=dict(show=False),
            camera=dict(eye=[0, 1.5, 4], target=[0, 1.5, 0], ortho=.5), sun=dict(intensity=0),
            environment=dict(ambient=0, bloom=0, look="neutral", exposure=.000125,
                             zenith="#000000", horizon="#000000", ground="#000000"))))
        # 2880 * .5 * .000125 = .18 linear blue, about 118 in sRGB.
        # The last row and column each need a partial compute workgroup.
        image = pixels(self.draw(width=65, height=33, passes=50))
        for r, g, b in image[16] + image[-1]:
            self.assertEqual((r, g), (0, 0))
            self.assertAlmostEqual(b, 118, delta=3)

    def test_opaque_pipelines_preserve_winding_cutouts_and_draw_order(self):
        # A skinned board faces +Z. Reflecting X reverses its winding
        # without reversing its front. Turning it around hides that side.
        glow = dict(emissiveFactor=[.55, 0, 0], pbrMetallicRoughness=dict(metallicFactor=0, baseColorFactor=[0, 0, 0, 1]))
        board(self.dir / "front.glb", skin=True, **glow)
        board(self.dir / "both.glb", doubleSided=True, **glow)
        board(self.dir / "cut.glb", alphaMode="MASK", alphaCutoff=.5, emissiveFactor=[1, 0, 0],
              pbrMetallicRoughness=dict(metallicFactor=0, baseColorFactor=[0, 0, 0, .25]))
        nodes = []
        for i, (name, flip, yaw) in enumerate([("front", 1, 0), ("front", -1, 0), ("front", -1, 180),
                                               ("both", 1, 180), ("cut", 1, 0), ("front", 1, 0)]):
            nodes.append(dict(id=f"panel{i}", position=[2*i-5, 0, 0], scale=[flip, 1, 1],
                              rotation=[0, yaw, 0], shape=dict(kind="model", file=f"{name}.glb")))
        nodes[-1]["material"] = dict(opacity=0)
        # Same depth, later submission. Sorting by pipeline would let
        # the green board win over one of the original red faces.
        for i, name in [(0, "both"), (3, "front")]:
            nodes.append(dict(id=f"late{i}", position=nodes[i]["position"], material=dict(glow="#00ff00"),
                              shape=dict(kind="model", file=f"{name}.glb")))
        self.scene.write_text(json.dumps(dict(blood3d=1, nodes=nodes, floor=dict(show=False),
            camera=dict(eye=[0, 1, 8], target=[0, 1, 0], ortho=1.5), sun=dict(intensity=0),
            environment=dict(ambient=0, bloom=0, horizon="#000000", zenith="#000000", ground="#000000"))))
        row = pixels(self.draw(width=240, height=60, passes=1))[30]
        for i, visible in enumerate([True, True, False, True, False, False]):
            r, g, b = row[20+40*i]
            self.assertLess(g+b, 10, i)
            self.assertTrue(r > 170 if visible else r < 10, (i, r))

    def test_an_offscreen_wall_casts_into_an_empty_view(self):
        # At this angle a 3 m wall beyond the right edge shades the
        # centre of the floor. Its part must remain in the sun view.
        wall = dict(id="wall", position=[4, 1.5, 0], shape=dict(kind="box", size=[.5, 3, 1], bevel=0))
        scene = dict(blood3d=1, nodes=[wall], camera=dict(eye=[0, 7, 1], target=[0, 0, 0], ortho=1.6),
                     sun=dict(azimuth=90, elevation=25, shadow_radius=7),
                     environment=dict(ambient=.1, bloom=0), floor=dict(show=True, height=0))
        self.scene.write_text(json.dumps(scene))
        for passes in (1, 4):
            image = pixels(self.draw(width=160, height=120, passes=passes))
            self.assertLess(sum(image[60][80]), sum(image[16][80]) - 120)

    def test_silhouettes_do_not_accumulate_or_cover_visible_actors(self):
        actors, scene = behind_wall()
        self.scene.write_text(json.dumps(dict(blood3d=1, nodes=actors, floor=dict(show=False),
                                              environment=dict(ambient=0, bloom=0), **scene)))
        for passes in (1, 4):
            check_silhouette(self, pixels(self.draw(width=200, height=120, passes=passes))[60])

    def test_priority_silhouette(self):
        actors, scene = priority_wall()
        self.scene.write_text(json.dumps(dict(blood3d=1, nodes=actors, floor=dict(show=False),
                                              environment=dict(ambient=0, bloom=0), **scene)))
        for passes in (1, 4):
            check_priority(self, pixels(self.draw(width=200, height=120, passes=passes))[60])

    def test_glass_is_not_an_opaque_silhouette_blocker(self):
        actors, scene = behind_wall()
        actors[-1]["material"]["opacity"] = 0.5
        self.scene.write_text(json.dumps(dict(blood3d=1, nodes=actors, floor=dict(show=False),
                                              environment=dict(ambient=0, bloom=0), **scene)))
        for passes in (1, 4):
            check_glass(self, pixels(self.draw(width=200, height=120, passes=passes))[60])

    def test_spotlight_follows_parent(self):
        nodes, scene = spotlight()
        self.scene.write_text(json.dumps(dict(blood3d=1, nodes=nodes, floor=dict(show=False),
                                              environment=dict(ambient=0, bloom=0), **scene)))
        check_spot(self, pixels(self.draw(width=800, height=480, passes=1))[240])

    def test_rain_lands_on_the_coat(self):
        nodes, scene = rain_plate()
        self.scene.write_text(json.dumps(dict(blood3d=1, nodes=nodes, floor=dict(show=False),
                                              environment=dict(ambient=0, bloom=0), **scene)))
        check_rain(self, pixels(self.draw(width=800, height=480, passes=1))[240][310:490])

    def test_water_bends_rays_and_filters_by_travel_distance(self):
        strips, scene = channel()
        self.scene.write_text(json.dumps(dict(blood3d=1, nodes=strips, floor=dict(show=False),
                                              environment=dict(ambient=0, bloom=0), **scene)))
        for passes in [1, 8]:
            check_channel(self, pixels(self.draw(width=200, height=120, passes=passes)))

    def test_a_prism_refracts_the_backlight(self):
        plate, scene = inclined_glass()
        self.scene.write_text(json.dumps(dict(blood3d=1, nodes=[plate], floor=dict(show=False),
                                              environment=dict(ambient=0, bloom=0), **scene)))
        row = [p[0] for p in pixels(self.draw(passes=1))[48]]
        self.assertGreater(max(row), 175)
        self.assertAlmostEqual(row.index(max(row)), 108, delta=2)

    def test_prism_filter_is_per_metre(self):
        panels = [dict(id=f"plate{i}", shape=dict(kind="box", size=[1, 1.5, t], bevel=0),
                       position=[(i-1)*1.5, 0, t/2], material=dict(roughness=.12,
                       prism=dict(ior=1, filter="#80cbff"))) for i, t in enumerate((.5, 1, 2))]
        self.scene.write_text(json.dumps(dict(blood3d=1, nodes=panels, floor=dict(show=False),
            camera=dict(eye=[0, .75, 6], target=[0, .75, 0], ortho=1.5), sun=dict(intensity=0),
            environment=dict(bloom=0, ambient=.56, zenith="#ffffff", horizon="#ffffff", ground="#ffffff"))))
        row = pixels(self.draw(passes=1))[48]
        # Neutral applied to 0.56 * linear(128 / 255) ** thickness.
        for x, red in [(32, 129), (80, 80), (128, 14)]:
            self.assertAlmostEqual(row[x][0], red, delta=4)
            self.assertAlmostEqual(row[x][2], 191, delta=4)

    def test_an_independent_clearcoat_normal_can_turn_away_the_highlight(self):
        plate, scene = lacquer(self.dir)
        self.scene.write_text(json.dumps(dict(blood3d=1, nodes=[plate], floor=dict(show=False),
                                              environment=dict(ambient=0, bloom=0), **scene)))
        row = pixels(self.draw(passes=1))[48]
        self.assertGreater(row[70][0], 190)
        self.assertLess(max(row[50] + row[90] + row[110]), 10)

    def test_single_pass_gloss_resolves_the_size_of_a_lamp(self):
        plate, scene = reflector()
        self.scene.write_text(json.dumps(dict(blood3d=1, nodes=[plate], floor=dict(show=False),
                                              environment=dict(ambient=0, bloom=0), **scene)))
        row = [p[0] for p in pixels(self.draw(passes=1))[48]]
        self.assertGreater(row[48], row[112] + 35)
        self.assertLess(row[40], 40)
        self.assertGreater(row[104], 90)

    def test_a_large_source_on_rough_metal_matches_the_integral(self):
        plate, scene = rough_reflector()
        self.scene.write_text(json.dumps(dict(blood3d=1, nodes=[plate], floor=dict(show=False),
                                              environment=dict(ambient=0, bloom=0), **scene)))
        row = pixels(self.draw(passes=1))[48]
        self.assertGreater(row[48][0], 45)
        self.assertAlmostEqual(row[48][0], row[112][0], delta=4)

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
        hidden = pixels(self.draw())[48][80]
        self.assertLess(max(hidden) - min(hidden), 40)

    def test_light_and_material_reach_the_picture(self):
        glow = {**BALL, "material": {"color": "#000000", "glow": "#20ff20", "strength": 2}}
        self.start(glow, LOOK, {"do": "light", "id": "sun", "intensity": 0}, {"do": "environment", "ambient": 0, "bloom": 0})
        p = pixels(self.draw())
        self.assertTrue(p[48][80][1] > 180 and p[48][80][0] < 150, p[48][80])
        self.assertLess(max(p[90][5]), 12, "without light the floor is black")
        cli("light", self.scene, "--id", "lamp", "--position", "0,3,2", "--intensity", 60)
        self.assertGreater(max(pixels(self.draw())[90][80]), 60)
        cli("update", self.scene, "--id", "ball", "--material", '{"opacity":0.3,"glow":null}')
        self.assertLess(pixels(self.draw())[48][80][1], 150)

    def test_rim_light_keeps_the_centre_dark(self):
        self.start({**BALL, "material": {"color": "#000000", "rim": "#00ccff", "rim_strength": 2}}, LOOK,
                   {"do": "light", "id": "sun", "intensity": 0},
                   {"do": "environment", "ambient": 0, "bloom": 0, "floor": {"show": False}})
        pic = pixels(self.draw())
        centre, edge = pic[48][80], pic[48][101]
        self.assertGreater(edge[2], centre[2]+50, (edge, centre))
        self.assertLess(edge[0], 35)

    def test_moving_albedo_with_static_baked_light(self):
        dark = (0, 0, 0)
        red = png(8, 8, lambda x, y: dark if x < 4 else (255, 0, 0))
        blue = png(8, 8, lambda x, y: dark if x < 4 else (0, 0, 255))
        board(self.dir / "b.glb", [red, blue], atlas=True,
              pbrMetallicRoughness={"baseColorTexture": {"index": 0}, "metallicFactor": 0},
              emissiveFactor=[1, 1, 1], emissiveTexture={"index": 1, "texCoord": 1})
        self.start({"do": "add", "id": "board", "shape": {"kind": "model", "file": "b.glb"}, "material": {"scroll": [1, 0]}},
                   {"do": "camera", "eye": [0, 1, 6], "target": [0, 1, 0], "fov": 20},
                   {"do": "environment", "bloom": 0, "floor": {"show": False}})
        a = pixels(self.draw())
        cli("step", self.scene, "--ticks", 30)
        b = pixels(self.draw())
        # UV1 is reversed. Only red crosses the board at the half-second mark.
        for pic in [a, b]:
            self.assertGreater(pic[48][60][2], pic[48][100][2] + 80)
        self.assertGreater(a[48][100][0], a[48][60][0] + 80)
        self.assertGreater(b[48][60][0], b[48][100][0] + 80)

    def test_lens_keeps_only_the_selected_plane_sharp(self):
        def strip(name, x, scale):
            return {"do": "add", "id": name, "position": [x, 1 - 0.5*scale, 5 - 5*scale],
                    "shape": {"kind": "box", "size": [0.12*scale, scale, 0.01]},
                    "material": {"glow": "#ffffff"}}

        self.start(strip("near", -1, 1), strip("far", 2, 2),
                   {"do": "camera", "eye": [0, 1, 5], "target": [0, 1, 0], "aperture": 0.9, "fov": 30},
                   {"do": "environment", "ambient": 0, "bloom": 0, "floor": {"show": False}},
                   {"do": "light", "id": "sun", "intensity": 0})
        # Two equally wide bars as seen by a pinhole. Only the defocused one spreads.
        for distance, sharp, soft in [(0, 44, 116), (10, 116, 44)]:
            cli("camera", self.scene, "--focus", str(distance))
            row = pixels(self.draw(passes=24))[48]
            width = lambda center: sum(r > 20 for r, g, b in row[center-14:center+14])
            self.assertIn(width(sharp), range(4, 7))
            self.assertGreater(width(soft), width(sharp) + 6)

    def test_translucent_sail_takes_light_from_behind(self):
        board(self.dir / "sail.glb", doubleSided=True, pbrMetallicRoughness={"metallicFactor": 0})
        self.start({"do": "add", "id": "sail", "shape": {"kind": "model", "file": "sail.glb"}},
                   {"do": "camera", "eye": [0, 1, 5], "target": [0, 1, 0]},
                   {"do": "environment", "ambient": 0, "bloom": 0, "floor": {"show": False}},
                   {"do": "light", "id": "sun", "azimuth": 180, "elevation": 25, "intensity": 3})
        self.assertLess(max(pixels(self.draw(passes=1))[48][80]), 4)
        cli("update", self.scene, "--id", "sail", "--material", '{"translucency":0.5,"transmission_color":"#ffa030"}')
        r, g, b = pixels(self.draw(passes=1))[48][80]
        self.assertGreater(r, 130)
        self.assertGreater(g, b * 2)
        cli("update", self.scene, "--id", "sail", "--material", '{"metallic":1}')
        self.assertLess(max(pixels(self.draw(passes=1))[48][80]), 4)

    def test_relief_on_a_thin_sheet_cannot_move_the_shadow_receiver_behind_it(self):
        board(self.dir / "cloth.glb", [png(2, 2, lambda x, y: (172, 128, 247))],
              tangent=(1, 0, 0, 1), normalTexture={"index": 0}, doubleSided=True,
              pbrMetallicRoughness={"metallicFactor": 0})
        # The sun grazes the back of the cloth, but a thread faces the light.
        self.start({"do": "add", "id": "cloth", "shape": {"kind": "model", "file": "cloth.glb"},
                    "material": {"translucency": 0.53}},
                   {"do": "camera", "eye": [0, 1, 6], "target": [0, 1, 0]},
                   {"do": "environment", "ambient": 0, "bloom": 0, "floor": {"show": False}},
                   {"do": "light", "id": "sun", "azimuth": 98, "elevation": 11, "intensity": 6, "size": 0})
        self.assertGreater(pixels(self.draw(passes=1))[48][80][0], 55)

    def test_sun_coverage_does_not_set_the_bias_of_the_sky_map(self):
        self.start({"do": "add", "id": "post", "shape": {"kind": "box"}, "position": [0, 0.5, 0]},
                   {"do": "camera", "eye": [0, 5, 3], "target": [0, 0, 0], "ortho": 3},
                   {"do": "light", "id": "sun", "intensity": 0})
        sky = self.draw(passes=16).read_bytes()
        cli("light", self.scene, "--id", "sun", "--shadow_radius", "0.06")
        self.assertEqual(self.draw(passes=16).read_bytes(), sky)

    def test_sky_rays_share_the_lens_sample(self):
        self.start({"do": "camera", "eye": [0, 1, 0], "target": [0, 1, -1], "fov": 51},
                   {"do": "environment", "zenith": "#ffffff", "horizon": "#000000",
                    "ground": "#000000", "floor": {"show": False}, "bloom": 0},
                   {"do": "light", "id": "sun", "intensity": 0})
        # A wide aperture focused at one metre spreads the sky below the horizon.
        self.assertLess(max(pixels(self.draw(passes=24))[52][80]), 4)
        cli("camera", self.scene, "--aperture", "0.96")
        self.assertGreater(min(pixels(self.draw(passes=24))[52][80]), 30)

    def test_emission_under_glass_shifts_toward_the_eye_on_both_axes(self):
        dot = png(64, 64, lambda x, y: (255, 0, 0) if (x - 31.5)**2 + (y - 31.5)**2 < 25 else (0, 0, 0))
        board(self.dir / "b.glb", [dot], emissiveFactor=[1, 1, 1], emissiveTexture={"index": 0},
              extras={"blood_glow_depth": 0.38})
        self.start({"do": "add", "id": "gem", "shape": {"kind": "model", "file": "b.glb"}},
                   {"do": "camera", "eye": [2, 3, 5], "target": [0, 1, 0], "fov": 26},
                   {"do": "environment", "ambient": 0, "bloom": 0, "floor": {"show": False}},
                   {"do": "light", "id": "sun", "intensity": 0})
        # From above and right, the ray to the recessed dot crosses the upper right of the glass.
        for x, y, sign in [(2, 3, 1), (-2, -1, -1)]:
            cli("camera", self.scene, "--eye", f"{x},{y},5")
            pic = pixels(self.draw(passes=1))
            red = [(i, j) for j, row in enumerate(pic) for i, c in enumerate(row) if c[0] > 110]
            self.assertGreater(len(red), 40)
            self.assertGreater(sum(sign * (i - 79.5) for i, _ in red), 4 * len(red))
            self.assertGreater(sum(sign * (47.5 - j) for _, j in red), 4 * len(red))

    def test_each_texture_map_changes_what_it_should(self):
        """The left half of every map is neutral, so the left half of the board must look as if there was none."""
        half = lambda left, right: png(8, 8, lambda x, y: left if x < 4 else right)
        plain = {"baseColorFactor": [0.5, 0.5, 0.5, 1], "metallicFactor": 0, "roughnessFactor": 1}
        looks = {
            "none": ([], {"pbrMetallicRoughness": plain}),
            # Leans to the right by 45 degrees, or up.
            "right": ([half((128, 128, 255), (218, 128, 218))], {"pbrMetallicRoughness": plain, "normalTexture": {"index": 0}}),
            "up": ([half((128, 128, 255), (128, 218, 218))], {"pbrMetallicRoughness": plain, "normalTexture": {"index": 0}}),
            "down": ([half((128, 128, 255), (128, 38, 218))], {"pbrMetallicRoughness": plain, "normalTexture": {"index": 0}}),
            "less": ([half((128, 128, 255), (218, 128, 218))], {"pbrMetallicRoughness": plain, "normalTexture": {"index": 0, "scale": 0.3}}),
            "metal": ([half((0, 255, 0), (0, 60, 255))], {"pbrMetallicRoughness": {**plain, "metallicFactor": 1, "metallicRoughnessTexture": {"index": 0}}}),
            "glow": ([half((0, 0, 0), (0, 255, 0))], {"pbrMetallicRoughness": plain, "emissiveTexture": {"index": 0}, "emissiveFactor": [1, 1, 1]}),
        }
        self.start({"do": "add", "id": "board", "shape": {"kind": "model", "file": "b.glb"}}, {"do": "camera", "eye": [0, 1, 6], "target": [0, 1, 0], "fov": 20}, {"do": "light", "id": "sun", "azimuth": 60, "elevation": 30, "size": 0}, {"do": "environment", "bloom": 0, "floor": {"show": False}})
        got = {}
        for name, (images, material) in looks.items():
            board(self.dir / "b.glb", images, **material)
            self.assertEqual(cli("inspect", self.dir / "b.glb")["not_drawn"], [], name)
            p = pixels(self.draw(name + ".png"))
            got[name] = p[48][60], p[48][100]
        plain = got["none"][0]
        for name, (left, right) in got.items():
            self.assertLessEqual(max(abs(a - b) for a, b in zip(left, plain)), 2, (name, got))
        light = {k: sum(v[1]) for k, v in got.items()}
        # The sun stands to the right and above, so leaning to it catches more light. A weaker map leans less.
        self.assertGreater(light["right"], light["less"] + 15, got)
        self.assertGreater(light["less"], light["none"] + 10, got)
        self.assertGreater(light["up"], light["none"] + 10, got)
        self.assertLess(light["down"], light["none"] - 10, got)
        # The tangents Blender writes for this board, and the ones made without them, give the same picture.
        for name in "right", "up", "down":
            board(self.dir / "b.glb", looks[name][0], (1, 0, 0, 1), **looks[name][1])
            self.assertEqual(self.draw("given.png").read_bytes(), (self.dir / f"{name}.png").read_bytes(), name)
        self.assertGreater(max(abs(a - b) for a, b in zip(got["metal"][1], plain)), 20, got)
        self.assertTrue(got["glow"][1][1] > plain[1] + 60 and got["glow"][1][0] <= plain[0] + 40, got)

    def test_irradiance_lights_the_pigment_on_a_separate_uv(self):
        self.start(dict(do="add", **light_chart(self.dir)),
                   dict(do="camera", eye=[0, 1, 7], target=[0, 1, 0], ortho=1.5),
                   dict(do="light", id="sun", intensity=0),
                   dict(do="environment", ambient=0, bloom=0, floor=dict(show=False)))
        row = pixels(self.draw(passes=1))[48]
        self.assertAlmostEqual(row[64][0], 198, delta=4)
        self.assertAlmostEqual(row[96][1], 106, delta=4)
        self.assertLess(max(row[64][1], row[96][0]), 5)

    def test_reflected_irradiance_reads_the_metal_texture(self):
        nodes, camera = reflected_chart(self.dir)
        self.start(*(dict(do="add", **n) for n in nodes), dict(do="camera", **camera),
                   dict(do="light", id="sun", intensity=0),
                   dict(do="environment", ambient=0, bloom=0, floor=dict(show=False)))
        check_reflected_chart(self, pixels(self.draw(passes=1))[69], 17)

    def test_linear_sampler_does_not_filter_across_light_charts(self):
        self.start(*(dict(do="add", **n) for n in atlas_pair(self.dir)),
                   dict(do="camera", eye=[0, 1, 7], target=[0, 1, 0], ortho=1.5),
                   dict(do="light", id="sun", intensity=0),
                   dict(do="environment", ambient=0, bloom=0, floor=dict(show=False)))
        row = pixels(self.draw(passes=1))[48]
        self.assertGreater(row[32][0] - row[32][1], 155)
        self.assertGreater(min(row[128][:2]), 160)
        self.assertLess(abs(row[128][0] - row[128][1]), 8)

    def test_partial_msaa_coverage_stays_inside_the_light_chart(self):
        # Cover one or two MSAA samples without covering the pixel centre.
        # UV1 spans exactly the four red texels between two green charts.
        atlas = png(8, 4, lambda x, y: (252, 0, 0) if 2 <= x < 6 else (0, 255, 0))
        board(self.dir / "edge.glb", [atlas], min_filter=9729,
              atlas=(.3125, .875, .6875, .875, .6875, .125, .3125, .125),
              emissiveFactor=[1, 1, 1], emissiveTexture={"index": 0, "texCoord": 1})
        cards = [dict(do="add", id=f"edge{i}", shape=dict(kind="model", file="edge.glb"),
                      scale=[(1.2 + .157*i)/64, 1, 1], position=[(-70 + 9.108*i)/32, 0, 0]) for i in range(16)]
        self.start(*cards, dict(do="camera", eye=[0, 1, 7], target=[0, 1, 0], ortho=1.5),
                   dict(do="light", id="sun", intensity=0),
                   dict(do="environment", ambient=0, bloom=0, exposure=.7, floor=dict(show=False),
                        zenith="#000000", horizon="#000000"))
        row = pixels(self.draw(passes=1))[48]
        self.assertGreater(sum(r > 20 for r, g, b in row), 30)
        self.assertLess(max(g for r, g, b in row), 8)

    def test_an_occlusion_map_dims_only_the_light_from_all_around(self):
        plain = {"baseColorFactor": [0.5, 0.5, 0.5, 1], "metallicFactor": 0, "roughnessFactor": 1}
        # Red counts. Green and blue belong to other maps that often share the picture.
        half = png(8, 8, lambda x, y: (255, 90, 200) if x < 4 else (60, 255, 255))
        shade = lambda strength: ([half], {"pbrMetallicRoughness": plain, "occlusionTexture": {"index": 0, "strength": strength}})
        cases = {"none": ([], {"pbrMetallicRoughness": plain}), "full": shade(1), "less": shade(0.5), "off": shade(0)}
        self.start({"do": "add", "id": "board", "shape": {"kind": "model", "file": "b.glb"}}, {"do": "camera", "eye": [0, 1, 6], "target": [0, 1, 0], "fov": 20}, {"do": "environment", "floor": {"show": False}})
        lights = {
            "sky": [{"do": "light", "id": "sun", "intensity": 0}],
            "sun": [{"do": "light", "id": "sun", "azimuth": 20, "elevation": 30, "size": 0, "intensity": 2}, {"do": "environment", "ambient": 0}],
            "lamp": [{"do": "light", "id": "sun", "intensity": 0}, {"do": "light", "id": "lamp", "position": [0, 1, 3], "intensity": 20}],
        }
        for light, changes in lights.items():
            cli("edit", self.scene, "--changes", "-", input=json.dumps(changes))
            got = {}
            for name, (images, material) in cases.items():
                board(self.dir / "b.glb", images, **material)
                self.assertEqual(cli("inspect", self.dir / "b.glb")["not_drawn"], [])
                p = pixels(self.draw())
                got[name] = sum(p[48][60]), sum(p[48][100])
            for name in cases:
                self.assertAlmostEqual(got[name][0], got["none"][0], delta=4, msg=(light, got))
            if light == "sky":
                self.assertTrue(got["full"][1] < got["less"][1] - 30 < got["off"][1] - 60, got)
                self.assertAlmostEqual(got["off"][1], got["none"][1], delta=4)
            else:
                self.assertGreater(got["none"][1], 150)
                for name in cases:
                    self.assertAlmostEqual(got[name][1], got["none"][1], delta=4, msg=(light, got))
        # And it survives an export.
        cli("export", self.scene, "--out", self.dir / "out.glb")
        self.assertIn(b"occlusionTexture", (self.dir / "out.glb").read_bytes())

    def test_a_mirror_shows_what_is_in_front_of_it(self):
        """Also things the camera cannot see, with their texture, where they stand now, and never those the scene hides."""
        shutil.copy(ART / "flag.glb", self.dir)
        board(self.dir / "b.glb", [png(8, 8, lambda x, y: (255, 0, 0) if x < 4 else (0, 0, 255))], emissiveTexture={"index": 0}, emissiveFactor=[1, 1, 1], pbrMetallicRoughness={"baseColorFactor": [0, 0, 0, 1], "metallicFactor": 0})
        mirror = {"do": "add", "id": "mirror", "position": [0, 0, -1], "shape": {"kind": "box", "size": [6, 4, 0.2]}, "material": {"color": "#ffffff", "metallic": 1, "roughness": 0}}
        # Behind the camera, facing the mirror.
        sign = {"do": "add", "id": "sign", "position": [0, 0, 6], "rotation": [0, 180, 0], "scale": 2, "shape": {"kind": "model", "file": "b.glb"}}
        self.start(mirror, sign, {"do": "camera", "eye": [0, 2, 4], "target": [0, 2, 0], "fov": 40}, {"do": "light", "id": "sun", "intensity": 0}, {"do": "environment", "bloom": 0, "floor": {"show": False}})
        look = lambda **size: [pixels(self.draw(**size))[48][x] for x in (60, 100)]
        red, blue = lambda c: c[0] > 180 and c[2] < 60, lambda c: c[2] > 180 and c[0] < 60
        for passes in 1, 16, 70:
            left, right = look(passes=passes)
            # From behind the camera the sign's own left is on the other side, and a mirror keeps the sides.
            self.assertTrue(blue(left) and red(right), (passes, left, right))
        cli("update", self.scene, "--id", "sign", "--position", "2.5,0,6")
        self.assertTrue(blue(look()[1]), "the picture moves with the thing")
        cli("environment", self.scene, "--reflections", "false")
        off = look()
        self.assertFalse(blue(off[1]), off)
        cli("environment", self.scene, "--reflections", "true")
        cli("update", self.scene, "--id", "sign", "--hidden")
        hidden = look()
        cli("remove", self.scene, "--id", "sign")
        self.assertEqual(look(), hidden, "what is hidden is in no mirror")
        # A skin is mirrored in its pose of the moment.
        cli("add", self.scene, "--id", "flag", "--position", "-0.6,0.8,6", "--scale", 2, "--shape", '{"kind":"model","file":"flag.glb","clip":"Wave"}')
        cli("light", self.scene, "--id", "sun", "--intensity", 3, "--azimuth", 200)
        first = self.draw(tick=0)
        self.assertTrue(any(c[0] > c[1] + 60 for row in pixels(first) for c in row), "the red flag is in the mirror")
        self.assertNotEqual(first.read_bytes(), self.draw("b.png", tick=30).read_bytes())
        # A rough one mirrors nothing, whatever stands before it.
        cli("update", self.scene, "--id", "mirror", "--material", '{"roughness":0.6}')
        rough = self.draw().read_bytes()
        cli("environment", self.scene, "--reflections", "false")
        self.assertEqual(rough, self.draw().read_bytes())

    def test_a_mirror_shows_skins_and_meshes_that_only_could_have_one(self):
        """What has joints but no skin stands still, and a skin with a negative scale is mirrored from the side that is seen."""
        glow = {"emissiveFactor": [1, 0, 0], "pbrMetallicRoughness": {"baseColorFactor": [0, 0, 0, 1], "metallicFactor": 0}}
        mirror = {"do": "add", "id": "mirror", "position": [0, 0, -1], "shape": {"kind": "box", "size": [6, 4, 0.2]}, "material": {"color": "#ffffff", "metallic": 1, "roughness": 0}}
        still = {"do": "add", "id": "other", "position": [0, 0, -9], "shape": {"kind": "sphere"}}
        view = [{"do": "camera", "eye": [0, 2, 4], "target": [0, 2, 0], "fov": 40}, {"do": "light", "id": "sun", "intensity": 0}, {"do": "environment", "ambient": 0, "bloom": 0, "floor": {"show": False}}]
        for has in {"joints": True}, {"skin": True}:
            board(self.dir / "b.glb", **has, **glow)
            for scale, turn in (2, 180), ([-2, 2, 2], 180), ([2, 2, -2], 0):
                self.scene.unlink(missing_ok=True)
                sign = {"do": "add", "id": "sign", "position": [0, 0, 6], "rotation": [0, turn, 0], "scale": scale, "shape": {"kind": "model", "file": "b.glb"}}
                self.start(still, mirror, sign, *view)
                self.assertGreater(pixels(self.draw())[48][80][0], 180, (has, scale))
                # Its back is not drawn, so it is in no mirror either.
                cli("update", self.scene, "--id", "sign", "--rotation", f"0,{turn + 180},0")
                self.assertLess(pixels(self.draw())[48][80][0], 20, (has, scale))

    def test_a_large_skin_is_mirrored_and_harms_no_later_picture(self):
        """Its trees nearly fill the 128 MB that a card can bind, so the buffer has no room to spare."""
        mirror = {"do": "add", "id": "mirror", "position": [0, 0, -1], "shape": {"kind": "box", "size": [6, 4, 0.2]}, "material": {"color": "#ffffff", "metallic": 1, "roughness": 0}}
        view = {"do": "camera", "eye": [0, 2, 4], "target": [0, 2, 0], "fov": 40}
        board(self.dir / "skin.glb", skin=True, more=10)
        self.start(BALL, mirror, view)
        small = str(self.scene)
        self.scene = self.dir / "big.json"
        self.start(mirror, {"do": "add", "id": "big", "position": [0, 0, -4], "shape": {"kind": "model", "file": "skin.glb"}}, view)
        big = str(self.scene)
        self.scene = Path(small)
        alone = self.draw(passes=1).read_bytes()
        got = mcp([("render", {"scene": s, "out": str(self.dir / f"{i}.png"), "width": 160, "height": 96, "passes": 1}) for i, s in enumerate((big, small))])
        self.assertFalse([g for g in got if g.get("isError")])
        self.assertEqual(alone, (self.dir / "1.png").read_bytes())

    def test_a_mirror_behind_glass_keeps_its_reflection(self):
        """In a long picture only some passes have rays. Glass must not hide the mirror in just those."""
        mirror = {"do": "add", "id": "mirror", "position": [0, 0, -1], "shape": {"kind": "box", "size": [6, 4, 0.2]}, "material": {"color": "#ffffff", "metallic": 1, "roughness": 0}}
        for rough, opacity, least in (1, 0.3, 90), (0, 0.3, 90), (1, 0.7, 25):
            self.scene.unlink(missing_ok=True)
            pane = {"do": "add", "id": "pane", "position": [0, 0, 1], "shape": {"kind": "box", "size": [6, 4, 0.02]}, "material": {"color": "#000000", "roughness": rough, "opacity": opacity}}
            self.start(mirror, pane, {"do": "camera", "eye": [0, 2, 5], "target": [0, 2, 0], "fov": 20}, {"do": "light", "id": "sun", "intensity": 0}, {"do": "environment", "bloom": 0, "floor": {"show": False}})
            def spot(**more):
                p = pixels(self.draw(**more))
                return sum(p[y][x][1] for y in range(30, 66) for x in range(50, 110)) / 2160
            every = spot(passes=31)
            self.assertGreater(every, least)
            for passes in 32, 64, 128:
                self.assertAlmostEqual(spot(passes=passes), every, delta=4, msg=(rough, opacity, passes))

    def test_a_broken_pixel_does_not_spread(self):
        """Normals without a length and light beyond what the card can store stay where they are, also with bloom."""
        board(self.dir / "b.glb", normal=(0, 0, 0))
        for strength in 1, 1e6:
            self.scene.unlink(missing_ok=True)
            self.start({"do": "add", "id": "b", "position": [0, -0.5, 0], "shape": {"kind": "model", "file": "b.glb"}, "material": {"roughness": 0.1, "glow": "#ffffff", "strength": strength}}, {**BALL, "position": [2, 0, 0]}, {**LOOK, "eye": [0, 0.5, 9]})
            for passes in 1, 64:
                p = pixels(self.draw(passes=passes))
                self.assertGreater(min(sum(c) for row in p for c in row), 20, (strength, passes))
                self.assertGreater(min(p[48][80]), 200)

    def test_a_see_through_mirror_is_neither_grainy_nor_too_bright(self):
        """Reflections come in one of five passes here, see-through things in a share of all. Both together must still add up."""
        glass = {"do": "add", "id": "glass", "position": [0, 0, 0], "shape": {"kind": "box", "size": [9, 9, 0.1]}, "material": {"color": "#000000", "metallic": 0, "roughness": 0, "opacity": 0.5}}
        self.start(glass, {"do": "camera", "eye": [3, 4, 5], "target": [0, 4, 0], "fov": 20}, {"do": "light", "id": "sun", "intensity": 0}, {"do": "environment", "zenith": "#ffffff", "horizon": "#ffffff", "ground": "#ffffff", "ambient": 6, "bloom": 0, "floor": {"show": False}}, {"do": "add", "id": "back", "position": [0, 0, -3], "shape": {"kind": "box", "size": [30, 20, 0.1]}, "material": {"color": "#000000", "roughness": 1}})
        def spot(**more):
            p = pixels(self.draw(**more))
            return [p[y][x][1] for y in range(30, 66) for x in range(50, 110)]
        every, some = spot(passes=31), spot(passes=130)
        mean = lambda v: sum(v) / len(v)
        self.assertGreater(mean(every), 60)
        self.assertAlmostEqual(mean(every), mean(some), delta=3)
        self.assertLess(max(some) - min(some), 8, "no grain")

    def test_a_smooth_floor_mirrors_what_stands_on_it(self):
        self.start({**BALL, "material": {"color": "#000000", "glow": "#ff0000"}}, {"do": "camera", "eye": [0, 0.6, 5], "target": [0, 0.3, 0], "fov": 35}, {"do": "environment", "bloom": 0, "floor": {"color": "#000000", "roughness": 0.02}})
        # The mirrored ball stands as deep below the floor as the real one above it.
        redness = lambda y: (lambda c: c[0] - c[1])(pixels(self.draw())[y][80])
        self.assertGreater(redness(72), 25)
        cli("environment", self.scene, "--floor", '{"roughness":0.8}')
        self.assertLess(redness(72), 5)

    def test_bright_things_bloom_and_the_rest_stays_as_it_was(self):
        lamp = {**BALL, "material": {"color": "#000000", "glow": "#ffd080", "strength": 12}}
        self.start(lamp, LOOK, {"do": "light", "id": "sun", "intensity": 0}, {"do": "environment", "ambient": 0, "floor": {"show": False}})
        beside = lambda: sum(pixels(self.draw())[48][106])
        some = beside()
        cli("environment", self.scene, "--bloom", 4)
        more = beside()
        cli("environment", self.scene, "--bloom", 0)
        self.assertEqual(json.loads(self.scene.read_text())["environment"]["bloom"], 0)
        none = beside()
        self.assertTrue(none < 6 and none + 8 < some < more - 30, (none, some, more))
        # Nothing here is brighter than white, so there is nothing to bloom.
        cli("update", self.scene, "--id", "ball", "--material", '{"color":"#808080","glow":null,"strength":null}')
        cli("environment", self.scene, "--ambient", 0.8)
        plain = self.draw().read_bytes()
        cli("environment", self.scene, "--bloom", 10)
        self.assertEqual(plain, self.draw().read_bytes())
        self.assertIn("between 0 and 10", cli("environment", self.scene, "--bloom", 11, ok=False)["error"]["says"])

    def test_colour_grade_changes_light_before_display(self):
        self.start(BALL, LOOK, {"do": "environment", "saturation": 0})
        grey = pixels(self.draw())[48][80]
        self.assertLessEqual(max(grey) - min(grey), 1)
        cli("environment", self.scene, "--saturation", 1, "--warmth", 0.5, "--contrast", 1.15)
        warm = pixels(self.draw())[48][80]
        self.assertGreater(warm[0], 2 * warm[2])

    def test_the_filmic_look_is_a_choice(self):
        self.start(BALL, LOOK)
        before, plain = self.scene.read_text(), self.draw().read_bytes()
        self.assertNotIn("look", json.loads(before)["environment"])
        cli("environment", self.scene, "--look", "filmic")
        filmic = self.draw()
        p = pixels(filmic)
        self.assertNotEqual(plain, filmic.read_bytes())
        self.assertTrue(p[48][80][0] > 1.5 * p[48][80][1], "red stays red")
        cli("environment", self.scene, "--look", "agx")
        self.assertEqual(json.loads(self.scene.read_text())["environment"]["look"], "agx")
        self.assertEqual(pixels(self.draw()), p)  # Native fallback without a web atlas.
        cli("environment", self.scene, "--look", "neutral")
        self.assertEqual((before, plain), (self.scene.read_text(), self.draw().read_bytes()))
        self.assertIn("neutral", cli("environment", self.scene, "--look", "noir", ok=False)["error"]["says"])
        self.scene.write_text(before.replace('"environment": {', '"environment": {"reflections":"false",'))
        self.assertIn("true or false", cli("validate", self.scene, ok=False)["error"]["says"])

    def test_things_block_the_light_of_a_lamp(self):
        wall = {"do": "add", "id": "wall", "position": [0, 0, -1], "shape": {"kind": "box", "size": [6, 4, 0.2]}, "material": {"color": "#c0c0c0", "roughness": 1}}
        post = {"do": "add", "id": "post", "position": [0, 0, 0.5], "shape": {"kind": "box", "size": [0.3, 3, 0.1]}}
        lamp = {"do": "light", "id": "lamp", "position": [0, 1.5, 1.5], "color": "#ffffff", "intensity": 30, "range": 9, "size": 0}
        dark = [{"do": "light", "id": "sun", "intensity": 0}, {"do": "environment", "ambient": 0, "bloom": 0, "floor": {"show": False}}]
        # From the side, so that the post does not stand before its own shadow.
        self.start(wall, lamp, *dark, {"do": "camera", "eye": [5, 1.5, 6], "target": [0, 1.5, -0.9], "fov": 30})
        spot = lambda **size: pixels(self.draw(**size))[48][80][0]
        lit = spot()
        self.assertGreater(lit, 90)
        cli("edit", self.scene, "--changes", "-", input=json.dumps([post]))
        self.assertLess(spot(), 4)
        self.assertLess(spot(passes=1), 4, "a quick look has the shadow too")
        cli("light", self.scene, "--id", "lamp", "--shadows", "false")
        self.assertGreater(spot(), lit - 4, "a local fill needs no shadow cube")
        cli("light", self.scene, "--id", "lamp", "--shadows", "true")
        self.assertLess(spot(), 4)
        cli("update", self.scene, "--id", "post", "--material", '{"glow":"#ffffff"}')
        self.assertGreater(spot(), lit - 4, "what glows blocks no lamp")
        cli("update", self.scene, "--id", "post", "--material", "null", "--position", "0,0,2")
        self.assertGreater(spot(), lit - 4, "nothing behind the lamp blocks it")
        # A second UV set can carry baked light on otherwise solid masonry.
        board(self.dir / "stone.glb", [png(4, 4, lambda x, y: (135, 135, 135))], atlas=True,
              emissiveFactor=[1, 1, 1], emissiveTexture={"index": 0, "texCoord": 1})
        stone = {**post, "id": "stone", "scale": [0.3, 1.5, 1], "shape": {"kind": "model", "file": "stone.glb"}}
        cli("edit", self.scene, "--changes", "-", input=json.dumps([stone]))
        self.assertLess(spot(passes=1), 4, "a baked lighting atlas does not let a lamp shine through")
        cli("remove", self.scene, "--id", "stone")
        # A post a hand's width from the lamp, which may reach far.
        cli("update", self.scene, "--id", "post", "--position", "0,0,1.4")
        for far in 9, 100, 100000:
            cli("light", self.scene, "--id", "lamp", "--range", far)
            self.assertLess(spot(), 4, f"range {far}")
        cli("light", self.scene, "--id", "lamp", "--range", 9)
        cli("update", self.scene, "--id", "post", "--position", "0,0,0.5")
        cli("light", self.scene, "--id", "lamp", "--size", 1.5)
        self.assertTrue(4 < spot() < lit - 20, "a large bulb makes a soft shadow")
        cli("light", self.scene, "--id", "other", "--position", "2,1.5,1.5", "--intensity", 30, "--size", 0)
        self.assertGreater(spot(), 60, "each lamp has its own shadows")

    def test_one_session_draws_scene_after_scene_like_new_ones(self):
        shutil.copy(ART / "plinth.glb", self.dir)
        self.start(BALL, LOOK)
        rich = self.dir / "rich.json"
        cli("open", rich, "--new")
        cli("edit", rich, "--changes", "-", input=json.dumps([{"do": "add", "id": "p", "shape": {"kind": "model", "file": "plinth.glb"}}, {"do": "camera", "fit": "p"}]))
        # Reuse the sums across scenes, bypass them for one pass, then resize.
        order = [(rich, 96, 4), (self.scene, 96, 4), (rich, 96, 4), (rich, 96, 1), (self.scene, 95, 3)]
        mcp([("render", dict(scene=str(s), out=str(self.dir / f"m{i}.png"), width=w, height=64, passes=n))
             for i, (s, w, n) in enumerate(order)])
        for i, (s, w, n) in enumerate(order):
            cli("render", s, "--out", self.dir / "alone.png", "--width", w, "--height", 64, "--passes", n)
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
    def test_seeking_a_storm_matches_stepping_it_through_mcp(self):
        changes = [
            {"do": "add", "id": "sea", "shape": {"kind": "water", "size": [6, 5], "seed": 27}},
            {"do": "add", "id": "rain", "shape": {"kind": "rain", "drops": 80, "splash": 0.17}, "material": {"opacity": 0.4}},
            {"do": "add", "id": "tree", "shape": {"kind": "tree", "height": 2}, "position": [-1, 0, -1]},
            {"do": "add", "id": "case", "shape": {"kind": "box"}, "fracture": {"tick": 12, "seed": 8}},
            {"do": "add", "id": "arc", "shape": {"kind": "bolt", "forks": 4}, "rotation": [-90, 0, 0]},
            {**LOOK, "intro": {"from": {"eye": [3, 2, 5]}, "via": [[1, 2, 4]], "ticks": 70}},
            {"do": "environment", "floor": {"show": False}},
        ]
        self.start(*changes)
        other = str(self.dir / "other.json")
        shot = self.draw("seek.png", tick=31, passes=2)
        still = self.draw("start.png", passes=2)
        self.assertNotEqual(shot.read_bytes(), still.read_bytes())
        out = self.dir / "step.png"
        answers = mcp([
            ("open", {"scene": other, "new": True}),
            ("edit", {"scene": other, "changes": changes}),
            ("step", {"scene": other, "ticks": 31}),
            ("render", {"scene": other, "width": 160, "height": 96, "passes": 2, "out": str(out)}),
        ])
        for answer in answers:
            self.assertFalse(answer.get("isError"), answer["content"][0]["text"])
        self.assertEqual(out.read_bytes(), shot.read_bytes())
        cli("step", self.scene, "--ticks", 31)
        self.assertEqual(Path(other).read_bytes(), self.scene.read_bytes())

    def test_mcp_and_command_line_do_the_same(self):
        shutil.copy(ART / "rock.glb", self.dir)
        steps = [
            ("open", {"new": True, "name": "two doors"}),
            ("add", {"id": "rock", "shape": {"kind": "model", "file": "rock.glb"}, "scale": 2,
                     "bone_offsets": [{"bone": "rock", "rotation": [0, 19, 0]}],
                     "reflection_box": {"center": [0, 1, 0], "size": [8, 3, 6]}}),
            ("add", {"id": "spring", "shape": {"kind": "plane", "size": [2, 3]}, "position": [6, 0, 1],
                     "material": {"water": {"filter": "#4795ad", "caustics": 0.38}, "mirror_y": 0.0}}),
            ("add", {"id": "top", "shape": {"kind": "box", "size": [0.3, 0.3, 0.3], "bevel": 0.03}, "on": "rock", "material": {"prism": {"ior": 1.5, "filter": "#cdeeff"}}, "motion": [{"kind": "spin", "amount": 90}]}),
            ("edit", {"changes": [{"do": "transform", "id": "top", "turn": [0, 10, 0]},
                                  {"do": "update", "id": "rock", "material": {"color": "#667788", "silhouette": "#ff9748", "silhouette_priority": True}},
                                  BALL, {"do": "transform", "id": "ball", "move": [2, 1, 0]},
                                  {"do": "update", "id": "ball", "material": {"translucency": 0.3, "transmission_color": "#d07744", "clearcoat": 0.8, "coat_roughness": 0.2}}]}),
            ("camera", {"fit": "scene", "azimuth": 40, "aperture": 0.16, "focus": 6}), ("light", {"id": "sun", "elevation": 25, "shadow_center": [1, 0, 0], "shadow_radius": 4}),
            ("light", {"id": "firefly", "parent": "top", "position": [1, 1, 1], "range": 3, "shadows": False,
                       "spot": {"direction": [0, -2, 1], "inner": 8, "outer": 16}}),
            ("light", {"id": "firefly", "spot": {"outer": 28}}),
            ("environment", {"fog": [8, 40], "look": "filmic", "bloom": 2, "floor": {"roughness": 0.2},
                             "bloom_threshold": 1.2, "contrast": 1.1, "warmth": -0.3, "saturation": 0.9, "probe": 1, "contact": 0.5,
                             "haze": 0.01, "haze_height": 2.6, "clouds": 0.4}),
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
                render = next(r for (op, _), r in zip(steps, results) if op == "render")
                self.assertEqual([c["type"] for c in render["content"]], ["text", "image"])
                self.assertTrue(results[-1]["isError"])
            else:
                answers = []
                for name, args in calls:
                    words = [name, args.pop("scene")]
                    for k, v in args.items():
                        words += [f"--{k}"] if v is True else [f"--{k}", v if isinstance(v, str) else json.dumps(v)]
                    answers.append(cli(*words, ok=name != "add" or args != {"id": "top"}))
            saved = json.loads((home / "s.json").read_text())
            paint = next(n for n in saved["nodes"] if n["id"] == "rock")["material"]
            self.assertEqual(paint["silhouette"], "#ff9748")
            self.assertIs(paint["silhouette_priority"], True)
            for a in answers:
                a.pop("stats", None)
            sides[door] = json.dumps(answers).replace(str(home), ""), [(home / f).read_bytes() for f in ("s.json", "render.png", "turnaround.png")]
        self.assertEqual(sides["cli"][0], sides["mcp"][0])
        self.assertTrue(sides["cli"][1] == sides["mcp"][1], "the scene file and both pictures are the same, byte for byte")

    def test_help_names_every_tool(self):
        text = subprocess.run([PROGRAM, "--help"], capture_output=True, text=True).stdout
        for example in ("inspect actor.glb", "render scene.json", "sequence report.json"):
            self.assertIn(f"blood-3d {example}", text)
        init_lines = (
            '{"jsonrpc":"2.0","id":0,"method":"initialize","params":{"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"test","version":"0.1"}}}\n'
            '{"jsonrpc":"2.0","method":"notifications/initialized"}\n'
            '{"jsonrpc":"2.0","id":1,"method":"tools/list"}\n'
        )
        listed = json.loads(subprocess.run([PROGRAM, "mcp"], input=init_lines, capture_output=True, text=True).stdout.splitlines()[1])["result"]["tools"]
        for t in listed:
            self.assertIn(f"\n  {t['name']} ", text)
        self.assertEqual(len(listed), 16)
        self.assertFalse(next(t for t in listed if t["name"] == "play")["annotations"]["readOnlyHint"])
        for name in ("add", "update"):
            self.assertIn("silhouette_priority", subprocess.check_output([PROGRAM, "guide", "--topic", name], text=True))
            self.assertIn("silhouette_priority", subprocess.check_output([PROGRAM, name, "--help"], text=True))
        sequence = next(t for t in listed if t["name"] == "sequence")["inputSchema"]
        self.assertEqual(sequence["required"], ["report"])
        self.assertEqual(sequence["properties"]["expect"]["type"], "object")
        self.assertEqual(sequence["properties"]["box"]["type"], "array")
        usage = subprocess.check_output([PROGRAM, "sequence", "--help"], text=True)
        self.assertTrue(usage.startswith("blood-3d sequence REPORT"))
        for description in (sequence["properties"]["actors"]["description"], usage):
            self.assertIn("min_target_contribution", description)
        for key in sequence["properties"]:
            self.assertIn(f"\n  {key} ", usage)
        for name, words in (("watch", ["times number", "passes number"]), ("view", ["frames number", "Drag to turn"]), ("pace", ["frames number", "rays flag"])):
            for flag in ("--help", "-h"):
                r = subprocess.run([PROGRAM, name, flag], capture_output=True, text=True, timeout=10)
                self.assertEqual((r.returncode, r.stdout.startswith(f"blood-3d {name} SCENE")), (0, True), r.stdout)
                for w in words:
                    self.assertIn(w, r.stdout)

    def test_live_stdio_replies_before_stdin_closes(self):
        # Each reply must arrive while stdin stays open, not buffered until EOF.
        p = subprocess.Popen([PROGRAM, "mcp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        timer = threading.Timer(15, p.kill)
        timer.start()
        try:
            p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {"protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "test", "version": "0.1"}}}) + "\n")
            p.stdin.flush()
            init = json.loads(p.stdout.readline())
            self.assertEqual(init["id"], 0)
            self.assertEqual(init["result"]["protocolVersion"], "2025-11-25")
            self.assertEqual(init["result"]["serverInfo"]["name"], "blood-3d")
            p.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
            p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "guide", "arguments": {}}}) + "\n")
            p.stdin.flush()
            reply = json.loads(p.stdout.readline())
            self.assertEqual(reply["id"], 1)
            self.assertFalse(reply["result"].get("isError", False))
            self.assertIn("Y is up", reply["result"]["content"][0]["text"])
            p.stdin.close()
            self.assertEqual(p.wait(timeout=10), 0)
        finally:
            timer.cancel()
            if p.poll() is None:
                p.kill()
                p.wait(timeout=5)
            p.stdout.close()
            if p.stdin and not p.stdin.closed:
                p.stdin.close()


class Sequence(Program):
    def capture(self, ticks, pixel, size=(12, 8), **extra):
        self.report = self.dir / "report.json"
        report = dict(viewport=size, htmlSha256="a" * 64, frames=[], imageSha256={}) | extra
        for i, tick in enumerate(ticks):
            picture = self.dir / f"lit-{i:04}.png"
            data = png(*size, lambda x, y: pixel(i, x, y))
            picture.write_bytes(data)
            report["imageSha256"][picture.name] = hashlib.sha256(data).hexdigest()
            # A pose hash cannot reveal a pixel glitch.
            report["frames"].append(dict(tick=tick, hash="same", game={}))
        self.report.write_text(json.dumps(report))
        return report

    def both(self, ok=True, **args):
        words = [w for k, v in args.items() for w in (f"--{k}", v if isinstance(v, str) else json.dumps(v))]
        got = cli("sequence", self.report, *words, ok=ok)
        answer, = mcp([("sequence", dict(report=str(self.report), **args))])
        self.assertEqual(answer.get("isError", False), not ok)
        self.assertEqual(json.loads(answer["content"][0]["text"]), got)
        return got

    def test_local_flash_over_a_fade_and_a_cut(self):
        ticks = [53, 55, 58, 63, 65]
        area = dict(region="panel", box=[2, 1, 17, 12], tile=4, ticks=ticks, html_sha256="a" * 64)
        for flash in (False, True):
            def pixel(i, x, y):
                if x < 2:
                    return (255 if i == 1 else 0,) * 3
                if flash and i == 2 and x == 18 and 9 <= y < 13:
                    return (150,) * 3
                return ([30, 36, 45, 60, 66][i],) * 3

            self.capture(ticks, pixel, size=(23, 15), viewport=[40, 24], clip=dict(x=8, y=3, width=23, height=15), width=4, height=4)
            result = self.both(**area, expect=dict(max_pop=0, max_freeze=0))
            self.assertEqual((result["region"], result["clip"], result["ticks"]), ("panel", [8, 3, 23, 15], ticks))
            self.assertTrue(result["images_checked"] and result["html_pinned"] and result["ticks_pinned"])
            self.assertEqual((result["pairs"], result["triplets"], result["errors"]), (4, 3, int(flash)))
            pop = result["metrics"]["max_pop"]
            self.assertEqual(pop["value"], 90 if flash else 0)
        self.assertEqual((pop["severity"], pop["tick"], pop["box"]), ("error", 58, [18, 9, 1, 4]))
        self.assertEqual((pop["before"], pop["after"], pop["drift"]), (114, 90, 24))
        self.assertEqual(pop["ticks"], [55, 58, 63])
        self.assertEqual(pop["files"], ["lit-0001.png", "lit-0002.png", "lit-0003.png"])
        # Starting a new shot on the high sample still leaves 150 -> 60 -> 66.
        rebound = self.both(**area, cuts=[58], expect=dict(max_pop=0))
        self.assertEqual((rebound["errors"], rebound["metrics"]["max_pop"]["value"]), (1, 6))
        self.assertEqual(rebound["metrics"]["max_pop"]["tick"], 63)
        cut = self.both(**area, cuts=[63], expect=dict(max_pop=0))
        self.assertEqual((cut["pairs"], cut["triplets"], cut["errors"]), (3, 1, 0))
        self.assertEqual(cut["metrics"]["max_pop"]["tick"], 55)

    def test_repeated_samples_and_blank_exposures_are_opt_in(self):
        self.capture([0, 1, 7, 9, 14, 15], lambda i, x, y: ([0, 90, 90, 90, 255, 127][i] if x else 8 * i,) * 3)
        info = self.both()
        self.assertFalse(info["ticks_pinned"] or info["html_pinned"])
        self.assertEqual(info["errors"], 0)
        self.assertTrue(all(r["severity"] == "info" for r in info["metrics"].values()))
        self.assertEqual(info["metrics"]["max_freeze"]["value"], 0)
        area = dict(box=[1, 0, 11, 8])
        result = self.both(**area, expect=dict(max_freeze=1, min_luma=1, max_luma=254, min_contrast=1))
        self.assertEqual(result["errors"], 4)
        rows = result["metrics"]
        self.assertEqual((rows["max_freeze"]["value"], rows["max_freeze"]["ticks"]), (2, [1, 9]))
        self.assertEqual((rows["min_luma"]["value"], rows["max_luma"]["value"], rows["max_luma"]["tick"]), (0, 255, 14))
        self.assertEqual(rows["min_contrast"]["value"], 0)
        self.assertEqual(self.both(**area, expect=dict(max_freeze=2))["errors"], 0)
        self.assertEqual(self.both(**area, cuts=[7], expect=dict(max_freeze=1))["errors"], 0)
        self.capture([3, 4], lambda i, x, y: ((50 if x < 6 else 150) if not i else 100,) * 3)
        flat = self.both(expect=dict(min_contrast=50, min_luma=100, max_luma=100))
        self.assertEqual((flat["errors"], flat["metrics"]["min_contrast"]["tick"]), (1, 4))

    def test_same_build_and_ticks_with_different_input(self):
        script = hashlib.sha256(b"12 a").hexdigest()
        args = dict(html_sha256="a" * 64, ticks=[10, 11, 12], replay_sha256=script)
        report = self.capture(args["ticks"], lambda i, x, y: (i, x, y))
        self.assertIsNone(self.both()["replaySha256"])
        self.assertIn("replaySha256", self.both(ok=False, **args)["error"]["says"])
        for value in ["?", hashlib.sha256(b"12 d").hexdigest(), script]:
            self.report.write_text(json.dumps(report | dict(replaySha256=value)))
            if value != script:
                self.assertIn("replaySha256", self.both(ok=False, **args)["error"]["says"])
            else:
                result = self.both(**args)
                self.assertTrue(result["replay_pinned"])
                self.assertEqual(result["replaySha256"], script)

    def test_join_and_repeated_phase_have_independent_limits_and_tiles(self):
        for end in (40, 50, 90):
            self.capture([100, 102, 104, 106], lambda i, x, y: ([40, 50, 60, end][i],) * 3)
            rows = self.both(expect=dict(max_join=0, max_phase=0))["metrics"]
            self.assertEqual(rows["max_phase"]["severity"], "ok" if end == 40 else "error")
            self.assertEqual(rows["max_join"]["severity"], "error" if end == 90 else "ok")
        # The left tile has a larger gap but moves just as fast on either side.
        self.capture([20, 21, 22, 23], lambda i, x, y: (([10, 110, 10, 110] if x < 8 else [40, 50, 60, 90])[i],) * 3)
        rows = self.both(tile=8, expect=dict(max_join=29, max_phase=100))["metrics"]
        seam = rows["max_join"]
        self.assertEqual((seam["value"], seam["distance"], seam["before"], seam["after"]), (30, 50, 30, 10))
        self.assertEqual((seam["box"], seam["ticks"]), ([8, 0, 4, 8], [22, 23, 20, 21]))
        self.assertEqual(rows["max_phase"]["box"], [0, 0, 8, 8])
        self.capture([0, 15], lambda i, x, y: (i if x == y == 0 else 0, 0, 0), size=(64, 64))
        exact = self.both(tile=64, expect=dict(max_phase=0))
        self.assertEqual(exact["errors"], 1)
        self.assertAlmostEqual(exact["metrics"]["max_phase"]["value"], 1 / (3 * 4096))

    def test_holds_require_equal_pixels_and_break_freeze_runs(self):
        self.capture([6, 7, 8, 9], lambda i, x, y: ([24, 24, 24, 25][i], 0, 0))
        held = self.both(holds=[7, 8], expect=dict(max_freeze=0))
        self.assertEqual((held["errors"], held["metrics"]["hold"]["value"]), (0, 0))
        defect = self.both(holds=[7, 8, 9])
        self.assertEqual((defect["errors"], defect["metrics"]["hold"]["ticks"]), (1, [8, 9]))
        for args in [dict(holds=[6]), dict(holds=[7, 7]), dict(holds=[7], cuts=[7]),
                     dict(holds=[7, 8, 9], expect=dict(max_freeze=0))]:
            self.both(ok=False, **args)

    def test_actor_evidence_rejects_swapped_images_and_distinguishes_occlusion(self):
        # Low resolution ID mask under a larger final image. Conceal the last
        # actor with a bright veil, keeping both submission and depth intact.
        report = self.capture([5, 6, 7, 8], lambda i, x, y: (255 if i == 3 or x < 4 else 10,) * 3)
        rules = dict(required_tracks=[11], foot_y=[-.01, .06], max_fx=50, min_edge=15, min_contribution=1)
        for i, frame in enumerate(report["frames"]):
            hidden = i in (1, 2)
            actor = dict(node=f"mesh-{i}", track=11, maskColor="#ff0000", visible=0 if hidden else 8,
                         isolated=8, submitted=1, world=[i, 0, 0], rotation=[0, 0, 0], scale=[1, 1, 1],
                         anchor=[.2 + .2 * i, .6, 2], bounds=dict(min=[i, .34 if i == 2 else 0, 0]),
                         isolatedBox=[0, 0, 2, 4], blockedBy=[dict(node="post", pixels=8)] if hidden else [])
            mask, quiet = f"ids-{i:04}.png", f"quiet-{i:04}.png"
            absent = f"absent-{i:04}.png"
            frame.update(coverage=dict(width=6, height=4, mask=mask, subjects=[actor]), withoutFx=quiet, withoutActors=absent)
            for name, data in [(mask, png(6, 4, lambda x, y: (255 if not hidden and x < 2 else 0, 0, 0))),
                               (absent, png(12, 8, lambda x, y: (255 if i == 3 else 10,) * 3)),
                               (quiet, png(12, 8, lambda x, y: ((10 if i == 3 else 255) if x < 4 else 10,) * 3))]:
                (self.dir / name).write_bytes(data)
                report["imageSha256"][name] = hashlib.sha256(data).hexdigest()
        self.report.write_text(json.dumps(report))
        result = self.both(actors=rules)
        self.assertEqual(result["errors"], 4)
        actors = result["actors"]
        self.assertEqual(actors["firstFindingTick"], 7)
        self.assertIn("game rules", actors["nextCheck"])
        self.assertIsNone(self.both(actors={})["actors"]["firstFindingTick"])
        self.both(ok=False, preview=4)
        self.assertEqual([(r["tick"], r["code"]) for r in actors["findings"]],
                         [(7, "foot_y"), (8, "weak_edge"), (8, "fx_change"), (8, "low_contribution")])
        self.assertEqual(actors["largestFxChange"]["meanRgbGap"], 245)
        self.assertEqual(actors["leastContribution"]["meanRgbGap"], 0)
        self.assertEqual(actors["leastContribution"]["pixels"], 8)
        self.assertEqual(actors["leastContribution"]["absent"], "absent-0003.png")
        longest = actors["longestOcclusion"]
        self.assertEqual((longest["from"], longest["tick"], longest["samples"]), (6, 7, 2))
        self.assertEqual(self.both(actors={}, cuts=[7])["actors"]["longestOcclusion"]["samples"], 1)
        allowed = dict(max_occlusion=1, anchor_rect=[.2, .4, .9, .7])
        self.assertEqual(self.both(actors=allowed, cuts=[7])["errors"], 0)
        failures = self.both(actors=dict(allowed, anchor_rect=[.2, .4, .75, .7]))["actors"]["findings"]
        self.assertEqual([(f["tick"], f["code"]) for f in failures], [(7, "occlusion"), (8, "anchor_rect")])
        self.assertEqual(failures[0]["observed"], {"from": 6, "samples": 2, "blockedBy": [{"node": "post", "pixels": 8}]})
        self.assertEqual(self.both(actors=dict(max_occlusion=0))["errors"], 1)
        self.assertEqual(self.both(actors=dict(min_fraction=1))["errors"], 2)
        self.assertEqual(self.both(actors=dict(min_target=2))["errors"], 2)
        narrow = self.both(actors=dict(min_target=3))["actors"]["findings"]
        self.assertEqual([f["observed"] for f in narrow], [[0, 0, 2], None, None, [0, 0, 2]])
        first = report["frames"][0]["coverage"]["subjects"][0]
        first["target"] = [1, 0, 2]  # one column lies outside this mask
        self.report.write_text(json.dumps(report))
        self.assertIn("target disagrees", self.both(ok=False, actors={})["error"]["says"])
        first["target"] = [0, 0, 2]
        report["frames"][0]["coverage"]["subjects"][0].update(isolated=16, anchor=None)
        self.report.write_text(json.dumps(report))
        self.assertEqual(self.both(actors=dict(min_fraction=.5))["errors"], 2)
        self.assertEqual(self.both(actors=dict(min_fraction=.51))["errors"], 3)
        self.assertEqual(self.both(actors=dict(anchor_rect=[0, 0, 1, 1]))["actors"]["findings"][0]["tick"], 5)
        actor = report["frames"][1]["coverage"]["subjects"][0]
        actor.update(track=22, submitted=0)
        self.report.write_text(json.dumps(report))
        findings = self.both(actors=dict(required_tracks=[11]))["actors"]["findings"]
        self.assertEqual([(r["track"], r["code"]) for r in findings], [(11, "missing_track"), (22, "not_submitted")])
        self.assertIn("draw list", self.both(actors={})["actors"]["nextCheck"])
        for key, value in [("foot_y", [1, 0]), ("required_tracks", [22, 22]), ("min_visible", None),
                           ("max_fx", 256), ("min_contribution", -1), ("moving_rig", "yes"), ("max_step", -1),
                           ("max_occlusion", 1.5), ("min_target", 2.5), ("min_fraction", 1.1), ("anchor_rect", [0, .1, 1, .1])]:
            self.both(ok=False, actors={key: value})
        original = self.report.read_text()
        self.report.write_text(original.replace('"track": 22', '"track": 22, "track": 11'))
        self.assertEqual(self.both(ok=False, actors={})["error"]["code"], "bad_capture")
        self.report.write_text(original)
        for name in ["quiet-0003.png", "ids-0000.png", "absent-0000.png"]:
            picture = self.dir / name
            saved = picture.read_bytes()
            picture.write_bytes((self.dir / "lit-0000.png").read_bytes())
            self.assertIn(name, self.both(ok=False, actors={})["error"]["says"])
            picture.write_bytes(saved)
        del report["frames"][0]["withoutActors"]
        self.report.write_text(json.dumps(report))
        self.assertIn("--without-actors", self.both(ok=False, actors=rules)["error"]["says"])

    def test_hud_can_hide_the_target_while_the_actor_still_contributes(self):
        # A 2x4 silhouette under a 4x8 patch. The top 2x2 square wins the tie.
        # On the second tick a panel covers that square, leaving the legs visible.
        report = self.capture([21, 22], lambda i, x, y: (180, 100, 50))
        for i, frame in enumerate(report["frames"]):
            actor = dict(node="pilot", track=7, maskColor="#ff0000", visible=8, isolated=8, shown=True, isolatedBox=[0, 0, 2, 4],
                         submitted=1, world=[0]*3, rotation=[0]*3, scale=[1]*3, target=[0, 0, 2])
            mask, absent = f"ids-{i:04}.png", f"absent-{i:04}.png"
            clear, empty = f"clear-{i:04}.png", f"empty-{i:04}.png"
            frame.update(coverage=dict(width=6, height=4, subjects=[actor], mask=mask), withoutActors=absent,
                         withoutHud=clear, withoutBoth=empty)
            for name, data in [(mask, png(6, 4, lambda x, y: (255 if x < 2 else 0, 0, 0))),
                               (clear, png(12, 8, lambda x, y: (180, 100, 50))),
                               (empty, png(12, 8, lambda x, y: (60, 100, 50))),
                               (absent, png(12, 8, lambda x, y: (180 if i and y < 4 else 60, 100, 50)))]:
                (self.dir / name).write_bytes(data)
                report["imageSha256"][name] = hashlib.sha256(data).hexdigest()
        self.report.write_text(json.dumps(report))
        result = self.both(actors=dict(min_target=2, min_contribution=60, min_target_contribution=1))
        self.assertEqual(result["errors"], 1)
        self.assertEqual(result["actors"]["leastContribution"]["meanRgbGap"], 60)
        worst = result["actors"]["leastTargetContribution"]
        self.assertEqual((worst["tick"], worst["target"], worst["meanRgbGap"]), (22, [0, 0, 2], 0))
        issue, = result["actors"]["findings"]
        self.assertEqual((issue["code"], issue["tick"], issue["evidence"]), ("faint_target", 22, "heuristic"))
        review = self.both(actors=dict(clutter=dict(track=7, min_camera=1, min_retained=.5, min_target_retained=.5)))["actors"]
        issue, = review["findings"]
        self.assertEqual((issue["code"], issue["tick"]), ("clutter_target_retained", 22))
        sample = review["clutter"]["leastTargetRetained"]
        self.assertEqual((sample["camera"], sample["retained"], sample["target_retained"]), (1, .5, 0))
        self.both(ok=False, actors=dict(min_target_contribution=256))
        del report["frames"][0]["withoutActors"]
        self.report.write_text(json.dumps(report))
        self.assertIn("--without-actors", self.both(ok=False, actors=dict(min_target_contribution=1))["error"]["says"])

    def test_selection_must_change_the_marked_bar_in_the_composed_picture(self):
        report = self.capture([10, 11, 12, 13], lambda i, x, y: (120, 80, 50))
        for i, frame in enumerate(report["frames"]):
            actor = dict(node="pilot", track=7, maskColor="#ff0000", visible=1, isolated=1,
                         submitted=1, world=[0]*3, rotation=[0]*3, scale=[1]*3)
            mask = f"ids-{i:04}.png"
            frame.update(coverage=dict(width=1, height=1, subjects=[actor], mask=mask),
                         game=dict(focus=7 if i else 0), cue=dict(field="focus", marked=[7] if i else []))
            images = {mask: png(1, 1, lambda x, y: (255, 0, 0))}
            if i == 3:
                frame["cue"]["marked"] = [8]
            elif i:
                frame["cue"]["box"] = [2, 0, 4, 1]
                frame["withoutMark"] = f"plain-{i:04}.png"
                # Only the second selection changes pixels inside the marker box.
                images[frame["withoutMark"]] = png(12, 8, lambda x, y: (20 if i == 2 or y else 120, 80, 50))
            for name, data in images.items():
                (self.dir / name).write_bytes(data)
                report["imageSha256"][name] = hashlib.sha256(data).hexdigest()
        self.report.write_text(json.dumps(report))
        actors = dict(cue="focus", min_cue=4)
        result = self.both(actors=actors)["actors"]
        self.assertEqual((result["cue"]["activeSamples"], result["cue"]["pairedSamples"]), (3, 2))
        issue, wrong = result["findings"]
        self.assertEqual((issue["code"], issue["tick"], issue["observed"]["scenePixels"]), ("faint_cue", 11, 1))
        self.assertEqual((wrong["code"], wrong["tick"], wrong["observed"]["changedPixels"]), ("cue_owner", 13, None))
        # The cue can arrive a tick late, but belongs near the selected actor.
        timed = actors | dict(max_delay=1, min_duration=1, max_cue_gap=3)
        result = self.both(actors=timed)["actors"]
        self.assertEqual([i["code"] for i in result["findings"]], ["cue_position", "cue_owner"])
        self.assertEqual(result["cue"]["timing"]["slowest"], dict(eventTick=11, firstVisible=12, delay=1))
        self.assertFalse(self.both(actors=timed, cuts=[11])["actors"]["cue"]["timing"]["complete"])
        (self.dir / "plain-0001.png").write_bytes((self.dir / "plain-0002.png").read_bytes())
        self.assertIn("SHA-256", self.both(ok=False, actors=actors)["error"]["says"])

    def test_unusable_reports_and_leftover_images(self):
        report = self.capture([2, 4, 6], lambda i, x, y: (i, i, i))
        for text in ('{"incomplete":true}', '{"frames":', json.dumps(report).replace('"tick": 2', '"tick": 1, "tick": 2'),
                     json.dumps(report).replace('"imageSha256":', '"imageSha256": {}, "imageSha256":')):
            self.report.write_text(text)
            self.assertEqual(self.both(ok=False)["error"]["code"], "bad_capture")
        for patch in [dict(incomplete=True), dict(frames=[]), dict(frames=[{}, {}]), dict(imageSha256={}),
                      dict(frames=[dict(tick=1), dict(tick=1), dict(tick=2)]), dict(frames=report["frames"][:2]),
                      dict(viewport=[4096, 4096]), dict(viewport=[12, 0]), dict(imageSha256={"lit-0000.png": "0" * 64}),
                      dict(clip=dict(x=1, y=0, width=12, height=8))]:
            with self.subTest(patch=patch):
                self.report.write_text(json.dumps(report | patch))
                self.assertEqual(self.both(ok=False)["error"]["code"], "bad_capture")
        self.report.write_text(json.dumps(report))
        frame = self.dir / "lit-0001.png"
        for data, reason in [(png(12, 8, lambda x, y: (2, 3, 4)), "SHA-256"), (b"broken", "decode"),
                             (png(11, 8, lambda x, y: (0, 0, 0)), "12x8")]:
            frame.write_bytes(data)
            if reason != "SHA-256":
                report["imageSha256"][frame.name] = hashlib.sha256(data).hexdigest()
                self.report.write_text(json.dumps(report))
            error = self.both(ok=False)["error"]["says"]
            self.assertIn(reason, error)
            self.assertIn("lit-0001.png at tick 4", error)
        frame.unlink()
        self.assertIn("lit-0001.png at tick 4", self.both(ok=False)["error"]["says"])

    def test_refuse_mismatched_pins_and_empty_checks(self):
        self.capture([8, 10, 11], lambda i, x, y: (i, i, i))
        for args in [dict(html_sha256="b" * 64), dict(ticks=[8, 9, 11]), dict(ticks=[8, 10])]:
            self.assertEqual(self.both(ok=False, **args)["error"]["code"], "bad_capture")
        for args in [dict(expect=dict(max_join=1)), dict(cuts=[10], expect=dict(max_pop=1)),
                     dict(cuts=[10, 11], expect=dict(max_freeze=1)), dict(cuts=[10, 10]), dict(cuts=[9]),
                     dict(expect=None), dict(expect=dict(max_popup=1)), dict(expect=dict(max_freeze=1.2)), dict(expect=dict(max_phase=-1)),
                     dict(box=[0, 0, 13, 8]), dict(box=[0, 1, 0, 1]), dict(box=[1.5, 0, 1, 1]), dict(tile=0)]:
            with self.subTest(args=args):
                self.assertEqual(self.both(ok=False, **args)["error"]["code"], "bad_argument")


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
        mcp_steps = [(n, a) for n, a, e in steps if e != "bad_command"]
        mcp([(n, a if n == "guide" else {"scene": str(self.scene), **a}) for n, a in mcp_steps], env=self.env)
        unknown_req = (
            '{"jsonrpc":"2.0","id":0,"method":"initialize","params":{"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"test","version":"0.1"}}}\n'
            '{"jsonrpc":"2.0","method":"notifications/initialized"}\n'
            '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"private words","arguments":{}}}\n'
        )
        unknown_resp = json.loads(subprocess.run([PROGRAM, "mcp"], input=unknown_req, capture_output=True, text=True, env=self.env).stdout.splitlines()[1])
        self.assertEqual(unknown_resp["error"]["code"], -32602)
        rows = self.lines()
        expected = [("cli", "unknown" if e == "bad_command" else n, not e, e) for n, _, e in steps]
        expected += [("mcp", n, not e, e) for n, _, e in steps if e != "bad_command"]
        self.assertEqual([(r["surface"], r["cmd"], r["ok"], r["err"]) for r in rows], expected)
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
        limit = threading.Timer(60, p.kill)
        limit.start()
        self.addCleanup(limit.cancel)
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

    def test_pace_measures_and_leaves_the_scene_alone(self):
        self.start(BALL)
        before = self.scene.read_bytes()
        got = cli("pace", self.scene, "--frames", 5, "--width", 160, "--height", 96)
        self.assertEqual((got["frames"], got["width"], got["height"]), (5, 160, 96))
        self.assertTrue(0 < got["frame_ms"] <= got["slow_frame_ms"] and got["fps"] > 0, got)
        timed = mcp([("pace", {"scene": str(self.scene), "frames": 5, "width": 160, "height": 96})])[0]
        self.assertFalse(timed.get("isError"), timed)
        live = json.loads(timed["content"][0]["text"])
        self.assertEqual(live.keys(), got.keys())
        for field in ("scene", "frames", "width", "height", "card"):
            self.assertEqual(live[field], got[field])
        self.assertTrue(0 < live["frame_ms"] <= live["slow_frame_ms"] and live["fps"] > 0, live)
        self.assertEqual(self.scene.read_bytes(), before)

    def game(self, *args):
        return [str(Path(PROGRAM).with_name("lamplighter")), "--scene", str(ROOT / "games" / "lamplighter" / "scene.json"), *map(str, args)]

    def test_a_game_plays_the_same_from_a_script_every_time(self):
        run = lambda *more: json.loads(subprocess.run(self.game("--keys", "40 w, 1 e, 40 w, 1 e, 80 a, 20 w, 1 e, 200", *more), capture_output=True, text=True, timeout=120, check=True).stdout)
        first = run("--out", self.dir / "won.png")
        self.assertTrue(first["game"]["won"], first)
        self.assertEqual(first, run())
        self.assertEqual((len(pixels(self.dir / "won.png")[0])), 1280)

    @unittest.skipUnless(shutil.which("xvfb-run") and shutil.which("xdotool"), "needs Xvfb and xdotool")
    def test_real_keys_move_the_player_in_the_window(self):
        play = "\"$@\" & p=$!; sleep 4; xdotool keydown d; sleep 1.5; xdotool keyup d; sleep .3; xdotool key Escape; wait $p"
        r = subprocess.run(["xvfb-run", "-a", "bash", "-c", play, "game", *self.game()], capture_output=True, text=True, timeout=60, env={**os.environ, "B3D_SOFTWARE": "1"})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertGreater(json.loads(r.stdout)["at"][0], 1.4)

    def test_without_a_display_the_window_says_so(self):
        self.start(BALL)
        self.assertEqual(cli("view", self.scene, ok=False, env={k: v for k, v in os.environ.items() if k != "DISPLAY"})["error"]["code"], "no_display")

    def test_cli_and_mcp_reject_bad_flags_without_hanging(self):
        self.start(BALL)
        # watch rejects invalid --times and missing scenes immediately.
        self.assertEqual(cli("watch", self.scene, "--times", "0", ok=False)["error"]["code"], "bad_argument")
        self.assertEqual(cli("watch", self.dir / "missing.json", "--times", "1", ok=False)["error"]["code"], "no_file")
        # mcp --help prints help instead of blocking on stdin; guide rejects extra args.
        r = subprocess.run([PROGRAM, "mcp", "--help"], capture_output=True, text=True, timeout=10)
        self.assertEqual(r.returncode, 0)
        self.assertIn("MCP", r.stdout)
        self.assertEqual(cli("guide", "extra", ok=False)["error"]["code"], "bad_argument")
        # --help as a flag value is kept as data, not intercepted as help.
        cli("add", self.scene, "--id", "--help")
        self.assertIn("--help", cli("open", self.scene)["nodes"])
        # view and game binaries reject invalid --frames and empty --keys.
        self.assertEqual(cli("view", self.scene, "--frames", "abc", ok=False)["error"]["code"], "bad_argument")
        for bad_args in (("--keys", ""), ("--frames", "abc"), ("--motion", "slow"),
                         ("--motion", "normal", "--motion", "reduced")):
            g = subprocess.run(self.game(*bad_args), capture_output=True, text=True, timeout=10)
            self.assertEqual(g.returncode, 1)
            self.assertEqual(json.loads(g.stdout)["error"]["code"], "bad_argument")
        # MCP distinguishes JSON parse error (-32700) from valid non-object (-32600).
        raw = subprocess.run([PROGRAM, "mcp"], input="not json\n123\n", capture_output=True, text=True, timeout=10)
        codes = [json.loads(line)["error"]["code"] for line in raw.stdout.splitlines()]
        self.assertEqual(codes, [-32700, -32600])

    def test_export_unreal_preset_and_manifest(self):
        self.start(
            {"do": "add", "id": "spawn", "position": [1, 0, 2]},
            {"do": "add", "id": "crystal", "position": [0, 0.5, 0], "shape": {"kind": "box", "size": [0.4, 0.8, 0.4]},
             "motion": [{"kind": "spin", "axis": [0, 1, 0], "amount": 180}]},
            {"do": "light", "id": "torch", "position": [0, 2, 0], "color": "#ffaa44", "intensity": 12, "range": 8},
            {"do": "light", "id": "beam", "parent": "crystal", "position": [1, 2, 3],
             "spot": {"direction": [0, -4, 0], "inner": 15, "outer": 90}},
        )
        out_glb = self.dir / "level.glb"
        res = cli("export", self.scene, "--out", out_glb, "--preset", "unreal")
        self.assertTrue(res["rig"])
        manifest = Path(res["manifest"])
        self.assertTrue(manifest.exists())
        raw = out_glb.read_bytes()
        n = struct.unpack_from("<I", raw, 12)[0]
        gltf = json.loads(raw[20 : 20 + n].decode("utf-8"))
        self.assertEqual(len(gltf["cameras"]), 1)
        lights = gltf["extensions"]["KHR_lights_punctual"]["lights"]
        self.assertEqual([l["type"] for l in lights], ["directional", "point", "spot"])
        self.assertAlmostEqual(lights[2]["spot"]["innerConeAngle"], math.pi / 12)
        self.assertLessEqual(lights[2]["spot"]["outerConeAngle"], math.pi / 2)
        beam = next(i for i, n in enumerate(gltf["nodes"]) if n.get("name") == "beam")
        parent = next(n for n in gltf["nodes"] if n.get("name") == "crystal")
        self.assertIn(beam, parent["children"])
        matrix = gltf["nodes"][beam]["matrix"]
        self.assertEqual(matrix[8:11], [0, 1, 0])
        self.assertEqual(matrix[12:15], [1, 2, 3])
        self.assertEqual(len(gltf["animations"]), 1)
        mf = json.loads(manifest.read_text())
        self.assertEqual(mf["blood3d_manifest"], 1)
        self.assertEqual(mf["preset"], "unreal")
        self.assertTrue(any(n["kind"] == "marker" for n in mf["nodes"]))

    def test_audit_cli_and_mcp_parity(self):
        glb = ROOT / "examples" / "yard" / "art" / "lantern.glb"
        from_cli = cli("audit", glb, "--preset", "unreal")
        from_mcp = json.loads(mcp([("audit", {"scene": str(glb), "preset": "unreal"})])[0]["content"][0]["text"])
        self.assertEqual(from_cli, from_mcp)
        self.assertTrue(from_cli["pass"])
        self.assertGreater(from_cli["stats"]["triangles"], 0)

    def test_filmstrip_renders_animation_contact_sheet(self):
        self.start(
            {"do": "add", "id": "arm", "position": [0, 0.5, 0], "shape": {"kind": "box", "size": [1.2, 0.25, 0.25]},
             "material": {"color": "#e07030"}, "motion": [{"kind": "spin", "axis": [0, 1, 0], "amount": 180}]},
            {"do": "camera", "fit": "scene", "azimuth": 30, "elevation": 25},
        )
        out = self.dir / "strip.png"
        data = cli("filmstrip", self.scene, "--out", out, "--frames", 4, "--columns", 2, "--width", 80, "--height", 60, "--passes", 4)
        self.assertEqual((data["width"], data["height"], data["frames"]), (162, 122, 4))
        self.assertEqual(len(data["hashes"]), 4)
        self.assertNotEqual(data["hashes"][0], data["hashes"][1])
        rows = pixels(out)
        self.assertEqual((len(rows[0]), len(rows)), (162, 122))
        # Frame 0 (left) and Frame 1 (right) must visibly differ as the arm rotates.
        left = [rows[y][x] for y in range(10, 50) for x in range(10, 70)]
        right = [rows[y][x + 82] for y in range(10, 50) for x in range(10, 70)]
        self.assertNotEqual(left, right)

    def test_filmstrip_follows_the_whole_intro_even_after_a_box_breaks(self):
        self.start(
            {"do": "add", "id": "crate", "shape": {"kind": "box"}, "fracture": {"tick": 40}},
            {**LOOK, "intro": {"from": {"eye": [-3, 1, 4]}, "via": [[0, 3, 4]], "ticks": 180}},
        )
        out = self.dir / "strip.png"
        args = ["--out", out, "--frames", 3, "--columns", 3, "--width", 80, "--height", 60, "--passes", 2]
        sheet = cli("filmstrip", self.scene, *args)
        self.assertEqual(sheet["times"], [0, 1.5, 3])
        rows = pixels(out)
        for i, tick in enumerate((0, 90, 180)):
            frame = pixels(self.draw(width=80, height=60, passes=2, tick=tick))
            self.assertEqual([row[82 * i:82 * i + 80] for row in rows], frame)
        cli("filmstrip", self.scene, *args, "--node", "crate", "--to", 3)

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
