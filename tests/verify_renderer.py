"""Pixel probes for the real WebGL2 passes, independent of the games' content.

    tools/build-web.sh starter_web games/starter/scene.json starter
    python3 tests/verify_renderer.py -v

Uses the same Playwright install and B3D_HEADED/B3D_CHROME settings as web-frame.
"""
import json
import math
import statistics
import subprocess
import tempfile
import unittest
from pathlib import Path

from test_program import ROOT, atlas_pair, board, pixels, reflector


class Renderer(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(dir=ROOT / "build")
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)
        # Starter has six optional actors. Leave them out of the camera's view.
        self.nodes = [dict(id=name, position=[0, 0, -16]) for name in
                      ("hero", "hunter", "gem-0", "gem-1", "gem-2", "gem-3")]
        (self.dir / "hud.css").write_text("#hud {display:none}")

    def picture(self, size, clip, *, camera, sun, quality="high", view="lit", floor=False, **more):
        scene = dict(blood3d=1, name="Light study", nodes=self.nodes, camera=camera, sun=sun,
                     floor=dict(show=floor, height=0), environment=dict(zenith="#000000", horizon="#000000",
                     ambient=0, bloom=0, contact=0, haze=0, clouds=0, probe=1), **more)
        src = self.dir / "scene.json"
        src.write_text(json.dumps(scene))
        subprocess.run(["build/b3d-pack", "build/starter.wasm", src, self.dir / "study"],
                       cwd=ROOT, check=True, stdout=subprocess.DEVNULL, timeout=60)
        subprocess.run(["node", "tools/web-frame.mjs", self.dir / "study.html", self.dir,
                        "--quality", quality, "--views", view, "--size", size, "--clip", clip],
                       cwd=ROOT, check=True, stdout=subprocess.DEVNULL, timeout=120)
        return pixels(self.dir / (view + "-0000.png"))

    def test_gloss_resolves_the_size_of_a_lamp(self):
        plate, scene = reflector()
        self.nodes.append(plate)
        row = [p[0] for p in self.picture("800x480", "0,238,800,4", **scene)[2]]
        self.assertGreater(row[240], row[560] + 35)
        self.assertLess(row[200], 40)
        self.assertGreater(row[520], 90)

    def test_linear_sampler_does_not_filter_across_light_charts(self):
        self.nodes.extend(atlas_pair(self.dir))
        row = self.picture("800x480", "340,237,120,6", camera=dict(eye=[0, 1, 7], target=[0, 1, 0], ortho=7.5),
                           sun=dict(intensity=0))[3]
        self.assertGreater(row[12][0] - row[12][1], 155)
        self.assertLess(abs(row[108][0] - row[108][1]), 8)

    def test_low_draws_sorted_glass_after_the_sky(self):
        board(self.dir / "pane.glb", alphaMode="BLEND")
        for z, glow in [(1, "#0000ff"), (0, "#ff0000")]:
            self.nodes.append(dict(id=f"pane{z}", shape=dict(kind="model", file="pane.glb"),
                                   position=[0, 0, z], material=dict(glow=glow, opacity=0.5,
                                                                    translucency=0.2*z)))
        pixel = self.picture("800x480", "398,238,4,4", quality="low", sun=dict(intensity=0),
                             camera=dict(eye=[0, 1, 7], target=[0, 1, 0], fov=33))[2][2]
        self.assertGreater(pixel[0], pixel[1] + 45, pixel)
        self.assertGreater(pixel[2], pixel[0] + 15, pixel)

    def test_lens_crosses_half_a_pixel_without_popping(self):
        # Project the same high-contrast comb at two depths just either
        # side of a half-pixel foreground disc. It must stay equally sharp.
        scale = 2 * math.tan(math.radians(15)) / 720
        for left, radius in ((560, 0.49), (640, 0.51)):
            distance = 1 / (0.2 + radius * 4 * scale / 0.1)
            for i in range(8):
                m = scale * distance
                x = left + 7 + i * 9
                self.nodes.append(dict(id=f"bar{x}", shape=dict(kind="box", size=[3*m, 80*m, 0.001]),
                                       position=[(x - 640) * m, 1, 5 - distance], material=dict(glow="#ffffff")))
        row = self.picture("1280x720", "560,354,160,12", quality="ultra", sun=dict(intensity=0),
                           camera=dict(eye=[0, 1, 5], target=[0, 1, 0], fov=30, aperture=0.1, focus=5))[6]
        values = [rgb[0] for rgb in row]
        self.assertGreater(max(values) - min(values), 80)
        self.assertLess(statistics.mean(abs(values[i] - values[i + 80]) for i in range(6, 73)), 5)

    def test_penumbra_grows_with_separation_even_without_contact_shading(self):
        # Slide each card along the sun direction, keeping its shadow on the same grid.
        for i, y in enumerate((0, 0.35, 1.35, 2.75)):
            self.nodes.append(dict(id=f"card{i}", shape=dict(kind="box", size=[0.75, 0.24, 2.5]),
                                   position=[-4 + i*2.5 + y + (0.5 if not i else 0.4), y, 0]))
        row = self.picture("1080x540", "0,266,1080,8", view="shadow", floor=True,
                           camera=dict(eye=[0, 10, 0], target=[0, 0, 0], ortho=3.15, fov=40),
                           sun=dict(azimuth=90, elevation=45, size=3, shadow_center=[0, 1, 0], shadow_radius=12))[4]
        widths = [sum(15 < rgb[0] < 240 for rgb in row[x-18:x+19]) for x in (188, 394, 609, 824)]
        self.assertLess(widths[0], 7, widths)
        self.assertGreater(widths[3], widths[0] + 7, widths)
        self.assertGreater(widths[2], widths[1] + 2, widths)

    def test_only_thin_dielectrics_transmit_the_backlight(self):
        board(self.dir / "cloth.glb", doubleSided=True, pbrMetallicRoughness={"metallicFactor": 0},
              extensions={"KHR_materials_diffuse_transmission": {
                  "diffuseTransmissionFactor": 0.51, "diffuseTransmissionColorFactor": [1, 0.2, 0.02]}})
        for x, material in [(-2.4, {"translucency": 0}), (0, {}), (2.4, {"metallic": 1})]:
            self.nodes.append(dict(id=f"sail{len(self.nodes)}", shape=dict(kind="model", file="cloth.glb"),
                                   position=[x, 0, 0], material=material))
        row = self.picture("800x480", "0,237,800,6", camera=dict(eye=[0, 1, 7], target=[0, 1, 0], fov=33),
                           sun=dict(intensity=3, azimuth=180, elevation=18))[3]
        self.assertLess(max(row[122] + row[678]), 8)
        self.assertGreater(row[400][0], max(105, row[400][1] * 1.3))


if __name__ == "__main__":
    unittest.main()
