"""Native Sunfin pictures and input. Build with B3D_TARGET=sunfin tools/build.sh."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_native_hud import X11Window
from test_program import PROGRAM, ROOT, light_chart, pixels


class SpriteWindow(X11Window):
    def test_resize_and_catch_under_the_hud(self):
        self.launch("sunfin", "Sunfin")
        self.expect(34, 24, 0xffcd65)  # The title covers the reef.
        self.do("key", "r", "windowsize", self.window, 900, 360)
        # 320x180 at 2x leaves 130 pixels on each side.
        self.expect(129, 141, 0x0b1530)
        self.expect(770, 141, 0x0b1530)
        self.expect(237, 97, 0xffab12)  # First fish.
        self.do("mousemove", 237, 97, "click", 1)
        self.expect(34, 62, 0xfff7df)  # The score changed from 0 to 1.
        self.assertEqual(self.finish()["score"], 1)


class NativeSprites(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(dir=ROOT / "build")
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def render(self, tick, *args, keys="1"):
        out = self.folder / "frame.png"
        out.unlink(missing_ok=True)
        run = subprocess.run([Path(PROGRAM).with_name("sunfin"), "--keys", keys,
                              "--at", str(tick), "--out", out, *args], cwd=ROOT,
                             capture_output=True, text=True, timeout=180)
        self.assertEqual(run.returncode, 0, run.stderr + run.stdout)
        frame, = json.loads(run.stdout)
        self.assertEqual(frame["tick"], tick)
        self.assertRegex(frame["sprite_hash"], r"^[0-9a-f]{16}$")
        return frame, pixels(out)

    def test_catch_changes_the_pixels_without_changing_the_3d_pose(self):
        start, reef = self.render(1)
        self.assertEqual(reef[194][210], (255, 171, 18))  # Opaque fish over its tinted glow.
        self.assertEqual(reef[202][822], (255, 255, 255))  # Mirrored eye.
        caught, after = self.render(1, keys="1 @0.1625:0.26667:left")
        self.assertEqual((start["game"]["score"], caught["game"]["score"]), (0, 1))
        self.assertEqual(start["hash"], caught["hash"])
        self.assertNotEqual(start["sprite_hash"], caught["sprite_hash"])
        self.assertLess(after[194][210][0], 200)
        self.assertEqual(after[202][822], reef[202][822])

    def test_window_capture_composites_letters_above_the_reef(self):
        before, reef = self.render(1, "--hud", "900x360")
        self.assertEqual((len(reef[0]), len(reef)), (900, 360))
        self.assertEqual(reef[24][34], (255, 205, 101))  # Sunfin title
        self.assertEqual(reef[141][129], (11, 21, 48))  # Left margin
        self.assertEqual(reef[97][237], (255, 171, 18))
        caught, after = self.render(1, "--hud", "900x360", keys="1 @0.26:0.26667:left")
        self.assertEqual((before["game"]["score"], caught["game"]["score"]), (0, 1))
        self.assertEqual(after[62][34], (255, 247, 223))  # Updated score
        self.assertNotEqual(after[97][237], reef[97][237])

    def test_scaled_clipped_fish_over_a_textured_wall(self):
        scene = self.folder / "mixed.json"
        scene.write_text(json.dumps(dict(blood3d=1, name="Sunfin", nodes=[light_chart(self.folder)],
                                         floor=dict(show=False), sun=dict(intensity=0),
                                         camera=dict(eye=[0, 1, 7], target=[0, 1, 0], ortho=1),
                                         environment=dict(zenith="#000000", horizon="#000000", ambient=0,
                                                          bloom=0, contact=0, haze=0, clouds=0, probe=1))))
        _, image = self.render(0, "--scene", scene)
        red, green = image[616][460], image[616][820]
        self.assertTrue(abs(red[0] - 198) <= 4 and max(red[1:]) < 5, red)
        self.assertTrue(abs(green[1] - 106) <= 4 and max(green[0], green[2]) < 5, green)
        self.assertEqual(image[208][852], (255, 171, 18))
        # The first fish starts at (-5.25,34). Row 5 begins at screen y=171.
        # The transparent cell above shows the yellow glow over black:
        # 170/255 atlas coverage times 60% opacity, applied once.
        for actual, expected in zip(image[170][13], (102, 95, 42)):
            self.assertAlmostEqual(actual, expected, delta=2)
        self.assertEqual(image[171][13], (69, 29, 67))
        self.assertEqual(image[213][14], (255, 219, 181))


if __name__ == "__main__":
    unittest.main()
