"""Pixel probes for the real WebGL2 passes, independent of the games' content.

    tools/build.sh
    tools/build-web.sh starter_web games/starter/scene.json starter
    python3 tests/verify_renderer.py -v

Uses the same browser and B3D_HEADED/B3D_CHROME settings as blood-3d capture.
"""
import hashlib
import json
import math
import os
import statistics
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_program import (ROOT, atlas_pair, behind_wall, board, channel, check_channel, check_rain,
                          check_glass, check_priority, check_silhouette, inclined_glass, priority_wall,
                          lacquer, light_chart, pixels, rain_plate, reflected_chart, check_reflected_chart,
                          reflector, rough_reflector, check_spot, spotlight, png)


class Renderer(unittest.TestCase):
    def setUp(self):
        # A CI runner can retain this small suite until the failure upload.
        if output := os.environ.get("B3D_SMOKE_DIR"):
            self.dir = Path(output).resolve() / self._testMethodName
            self.dir.mkdir(parents=True, exist_ok=False)
        else:
            folder = tempfile.TemporaryDirectory(dir=ROOT / "build")
            self.addCleanup(folder.cleanup)
            self.dir = Path(folder.name)
        # Starter has six optional actors. Leave them out of the camera's view.
        self.nodes = [dict(id=name, position=[0, 0, -16]) for name in
                      ("hero", "hunter", "gem-0", "gem-1", "gem-2", "gem-3")]
        (self.dir / "hud.css").write_text("#hud {display:none}")

    def picture(self, size, clip, *, camera, sun, quality="high", view="lit", floor=False, haze=0, inspect=None, **more):
        scene = dict(blood3d=1, name="Light study", nodes=self.nodes, camera=camera, sun=sun,
                     floor=dict(show=floor, height=0), environment=dict(zenith="#000000", horizon="#000000",
                     ambient=0, bloom=0, contact=0, haze=haze, clouds=0, probe=1), **more)
        src = self.dir / "scene.json"
        src.write_text(json.dumps(scene))
        subprocess.run(["build/b3d-pack", "build/starter.wasm", src, self.dir / "study"],
                       cwd=ROOT, check=True, stdout=subprocess.DEVNULL, timeout=60)
        args = ["--inspect", inspect] if inspect else ["--clip", clip]
        subprocess.run(["build/blood-3d", "capture", self.dir / "study.html", self.dir,
                        "--quality", quality, "--views", view, "--size", size, *args],
                       cwd=ROOT, check=True, stdout=subprocess.DEVNULL, timeout=120)
        return pixels(self.dir / (view + "-0000.png"))

    def test_agx_atlas_orientation_exposure_and_view_changes(self):
        # Each channel reports its grid coordinate in display codes. The
        # blue axis crosses tile rows; PNG scanlines start at the top.
        atlas = self.dir / "cube.png"
        src = self.dir / "scene.json"
        self.nodes.append(dict(id="patch", position=[0, -.5, 0], shape=dict(kind="box", size=[1, 1, .1]),
                               material=dict(glow="#ff8040", strength=3)))
        scene = dict(blood3d=1, name="Display", nodes=self.nodes, sun=dict(intensity=0),
                     camera=dict(eye=[0, 0, 4], target=[0, 0, 0], ortho=1),
                     floor=dict(show=False), environment=dict(look="agx", ambient=0, bloom=0))
        src.write_text(json.dumps(scene))
        pack = ["build/b3d-pack", "build/starter.wasm", src, self.dir / "study"]
        atlas.write_bytes(png(8, 8, lambda x, y: (x, y, 0)))
        for path, reason in [("", "B3D_AGX"), (atlas, "512 x 512")]:
            bad = subprocess.run(pack, cwd=ROOT, capture_output=True, text=True,
                                 env=dict(os.environ, B3D_AGX=str(path)), timeout=60)
            self.assertNotEqual(bad.returncode, 0)
            self.assertIn(reason, bad.stdout + bad.stderr)
        trials = self.dir / "trials.json"
        trials.write_text(json.dumps([dict(environment=dict(look="agx"))]))
        subprocess.run([*pack[:2], "games/starter/scene.json", self.dir / "plain"],
                       cwd=ROOT, env=dict(os.environ, B3D_AGX=""), check=True, timeout=60)
        missing = subprocess.run(["build/blood-3d", "capture", self.dir / "plain.html", self.dir / "missing",
                                  "--size", "320x180", "--relight", trials], cwd=ROOT,
                                 capture_output=True, text=True, timeout=120)
        self.assertNotEqual(missing.returncode, 0)
        self.assertIn("B3D_AGX", missing.stdout)
        self.assertFalse((self.dir / "missing/lit-0000-light-1.png").exists())
        atlas.write_bytes(png(512, 512, lambda x, y: (4*(x % 64), 4*(63-y % 64), 4*(x//64 + 8*(7-y//64)))))
        subprocess.run(pack, cwd=ROOT, env=dict(os.environ, B3D_AGX=str(atlas)), check=True, timeout=60)
        self.assertEqual((self.dir / "study/art/agx-srgb.png").read_bytes(), atlas.read_bytes())
        changes = [dict(look="filmic"), {}, dict(exposure=2), dict(saturation=0), dict(contrast=1.3),
                   dict(warmth=1), dict(look="neutral"), {}]
        trials.write_text(json.dumps([dict(environment=e) for e in changes]))
        subprocess.run(["build/blood-3d", "capture", self.dir / "study.html", self.dir,
                        "--size", "320x180", "--quality", "high", "--no-hud", "--clip", "156,86,8,8",
                        "--relight", trials], cwd=ROOT, check=True, stdout=subprocess.DEVNULL, timeout=120)
        base, film, again, bright, grey, contrast, warm, neutral, last = [
            pixels(self.dir / ("lit-0000" + (f"-light-{i}" if i else "") + ".png"))[4][4] for i in range(9)]
        for rgb, exposure in [(base, 1), (bright, 2)]:
            for code, linear in zip(rgb, [1, .21586, .05127]):
                light = linear * 3 * exposure
                self.assertAlmostEqual(code, 252 * math.sqrt(light / (1.9 + light)), delta=3)
        self.assertEqual(base, again)
        self.assertEqual(base, last)
        self.assertGreater(min(abs(base[0]-other[0]) for other in [film, neutral]), 8)
        self.assertLessEqual(max(grey)-min(grey), 1)
        self.assertGreater(contrast[0], base[0]+5)
        self.assertGreater(warm[0], base[0]+3)
        self.assertLess(warm[2], base[2]-3)
        fallback = self.dir / "fixed"
        subprocess.run(["build/blood-3d", "capture", self.dir / "study.html", fallback,
                        "--size", "320x180", "--quality", "low", "--ldr", "--no-hud", "--clip", "156,86,8,8"],
                       cwd=ROOT, check=True, stdout=subprocess.DEVNULL, timeout=120)
        self.assertEqual(json.loads((fallback / "report.json").read_text())["colorBuffer"], "ldr")
        for got, expected in zip(pixels(fallback / "lit-0000.png")[4][4], base):
            self.assertAlmostEqual(got, expected, delta=3)

    def test_glb_vertex_colour_scales_linear_base_once(self):
        paint = png(4, 4, lambda x, y: (128, 128, 128))
        board(self.dir / "tint.glb", [paint], vertex_color=(.25, .5, 1),
              pbrMetallicRoughness=dict(baseColorFactor=[.8, .8, .8, 1], baseColorTexture=dict(index=0)))
        self.nodes.append(dict(id="tint", position=[0, 0, 0], shape=dict(kind="model", file="tint.glb")))
        sample = self.picture("640x360", "316,176,8,8", view="albedo", sun=dict(intensity=0),
                              camera=dict(eye=[0, 1, 5], target=[0, 1, 0], ortho=2))[4][4]
        # The diagnostic view uses a 2.2 power after the material multiply.
        for code, factor in zip(sample, [.25, .5, 1]):
            self.assertAlmostEqual(code, 255 * (.21586 * .8 * factor)**(1/2.2), delta=2)

    def test_black_world_has_no_solar_reflection_under_a_blocker(self):
        # The oblique sun reflects toward the camera. A small opaque box
        # covers only the middle of the glossy receiver's reflected light.
        self.nodes.extend([
            dict(id="plate", position=[0, 0, 0], shape=dict(kind="box", size=[4, 3, .1]),
                 material=dict(color="#ffffff", metallic=1, roughness=.48)),
            dict(id="blocker", position=[.7, 0, .75], shape=dict(kind="box", size=[.55, 2, .1]))])
        row = self.picture("640x360", "240,120,160,4", camera=dict(eye=[-4, 0, 4], target=[0, 0, .05], ortho=1),
                           sun=dict(azimuth=45, elevation=2, intensity=3, color="#ffffff", size=1))[2]
        self.assertLess(max(max(rgb) for rgb in row[65:95]), 3)
        self.assertGreater(min(row[5][0], row[155][0]), 180)

    def test_relight_cannot_publish_a_previous_frame_when_packing_fails(self):
        # A hidden room may share fill slots. The scene and the edit are
        # both valid separately; the error only surfaces on the trial draw.
        scene = json.loads((ROOT / "games/starter/scene.json").read_text())
        scene["nodes"].extend([dict(id="room", hidden=True), dict(id="lamp", parent="room")])
        scene["lights"] = [dict(id=f"fill-{i}", shadows=False) for i in range(23)]
        scene["lights"].extend([dict(id="cold", parent="lamp"), dict(id="warm", parent="lamp", shadows=False)])
        src = self.dir / "scene.json"
        src.write_text(json.dumps(scene))
        subprocess.run(["build/b3d-pack", "build/starter.wasm", src, self.dir / "rooms"],
                       cwd=ROOT, check=True, stdout=subprocess.DEVNULL, timeout=60)
        trials = self.dir / "trials.json"
        trials.write_text(json.dumps([{"sun": {"intensity": 0}}, {"nodes": [{"id": "room", "hidden": False}]}]))
        result = subprocess.run(["build/blood-3d", "capture", self.dir / "rooms.html", self.dir,
                                 "--size", "320x180", "--quality", "high", "--relight", trials],
                                cwd=ROOT, capture_output=True, text=True, timeout=120)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("at most 24 light slots, 25 required", result.stdout)
        self.assertTrue(json.loads((self.dir / "report.json").read_text())["incomplete"])
        self.assertNotEqual((self.dir / "lit-0000.png").read_bytes(), (self.dir / "lit-0000-light-1.png").read_bytes())
        self.assertFalse((self.dir / "lit-0000-light-2.png").exists())

    def test_thin_bright_wires_keep_coverage_on_a_shallow_diagonal(self):
        # One metre spans 100 pixels. Each wire crosses many pixel phases
        # along its length. Normalize against the broad wire's interior
        # so the test measures coverage independently of the tone curve.
        wires = [(1, 6), (1.3, 9), (12, 5)]
        for i, (width, angle) in enumerate(wires):
            slope = math.tan(math.radians(angle))
            self.nodes.append(dict(id=f"wire{i}", position=[i - 1 + 1.4*slope, -1.4, 0],
                                   rotation=[0, 0, angle], shape=dict(kind="box", size=[width/100, 3.4, .05], bevel=0),
                                   material=dict(glow="#ffffff", strength=1.8)))
        rows = self.picture("400x240", "50,40,300,160", camera=dict(eye=[0, 0, 5], target=[0, 0, 0], ortho=1.2),
                            sun=dict(intensity=0))
        black, white = rows[80][0][0], rows[80][250][0]
        self.assertGreater(white - black, 150)
        for i, (width, angle) in enumerate(wires):
            slope = math.tan(math.radians(angle))
            half = .5 * width / math.cos(math.radians(angle))
            error, coverage = 0, 0
            for y, row in enumerate(rows):
                center = 50 + i*100 + (y - 79.5)*slope
                for x in range(int(center)-9, int(center)+10):
                    actual = (row[x][0]-black)/(white-black)
                    # At this angle the horizontal overlap at mid-row
                    # approximates the covered area of a square pixel.
                    expected = max(0, min(x+1, center+half) - max(x, center-half))
                    error += (actual - expected)**2
                    coverage += actual
            self.assertAlmostEqual(coverage / len(rows), 2*half, delta=.16)
            self.assertLess(math.sqrt(error / len(rows)), .27 if i == 0 else .19)

    def test_software_cannot_satisfy_a_hardware_request(self):
        env = dict(os.environ, B3D_SOFTWARE="1", B3D_GPU="ffff:ffff")
        env.pop("B3D_HEADED", None)
        run = subprocess.run(["build/blood-3d", "capture", "dist/starter.html", self.dir, "--states"],
                             cwd=ROOT, env=env, text=True, capture_output=True, timeout=120)
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("Hardware WebGL2 unconfirmed", run.stdout)
        report = json.loads((self.dir / "report.json").read_text())
        self.assertTrue(report["incomplete"])
        self.assertIn("SwiftShader", report["renderer"])
        self.assertFalse(report["gpu"]["hardware"])

    def test_shallow_steps_have_consistent_coverage_across_brightness(self):
        # The right edge crosses an integer column every four rows. On
        # rows 0 and 3 the closest turn lies 1.5 px away and the other is
        # at 2.5 px, exactly halfway through the bilinear search footprint.
        angle = math.atan(.25)
        levels = [.23, .45, .82, 1.4, 2.4]
        for i, level in enumerate(levels):
            self.nodes.append(dict(id=f"back{i}", position=[i - 2, -1.5, -.2],
                                   shape=dict(kind="box", size=[1, 3, .05], bevel=0),
                                   material=dict(glow="#ffffff", strength=.009 * (i+1))))
            self.nodes.append(dict(id=f"step{i}", position=[i - 2 + .35, -1.4, 0],
                                   rotation=[0, 0, math.degrees(angle)],
                                   shape=dict(kind="box", size=[.24*math.cos(angle), 3.4, .05], bevel=0),
                                   material=dict(glow="#ffffff", strength=level)))
        rows = self.picture("500x240", "0,40,500,160", camera=dict(eye=[0, 0, 5], target=[0, 0, 0], ortho=1.2),
                            sun=dict(intensity=0))
        for i in range(len(levels)):
            for y, row in enumerate(rows):
                if y % 4 in (0, 3):
                    x = 62 + i*100 + (y - 80)//4
                    dark, bright = row[x+10][0], row[x-10][0]
                    fraction = (row[x][0] - dark) / (bright - dark)
                    self.assertAlmostEqual(fraction, .125 if y % 4 == 0 else .875, delta=.03)

    def test_silhouettes_do_not_accumulate_or_cover_visible_actors(self):
        actors, scene = behind_wall()
        self.nodes.extend(actors)
        for quality in ("low", "high"):
            check_silhouette(self, self.picture("200x120", "0,60,200,1", quality=quality, **scene)[0])

    def test_priority_silhouette(self):
        actors, scene = priority_wall()
        self.nodes.extend(actors)
        for quality in ("low", "high"):
            image = self.picture("200x120", None, inspect="actor3,actor4", quality=quality, **scene)
            check_priority(self, image[60])
            frame = json.loads((self.dir / "report.json").read_text())["frames"][0]
            front, behind = frame["coverage"]["subjects"]
            self.assertGreater(front["visible"], 0)
            self.assertEqual(behind["visible"], 0)
            self.assertEqual(behind["blockedBy"], [{"node": "actor3", "pixels": behind["isolated"]}])

    def test_priority_silhouette_under_floor_preserves_cutouts(self):
        # No ordinary marks. Only the solid can tint the floor. The cutout
        # fails its alpha test and the glass belongs to a later pass.
        board(self.dir / "hole.glb", alphaMode="MASK", alphaCutoff=.5,
              pbrMetallicRoughness=dict(baseColorFactor=[1, 1, 1, .25]))
        mark = dict(silhouette="#ff0000", silhouette_priority=True)
        box = dict(kind="box", size=[.75, .7, .25], bevel=0)
        self.nodes.extend([
            dict(id="solid", position=[-1.3, -1, 0], shape=box, material=mark),
            dict(id="cut", position=[0, -1.3, 0], scale=.35, shape=dict(kind="model", file="hole.glb"), material=mark),
            dict(id="pane", position=[1.3, -1, 0], shape=box, material=dict(mark, opacity=.5)),
        ])
        row = self.picture("240x120", "0,60,240,1", floor=True, sun=dict(intensity=0),
                           camera=dict(eye=[0, 4, 6], target=[0, -.8, 0], fov=30))[0]
        self.assertGreater(max(r - g for r, g, b in row[:100]), 65)
        self.assertLess(max(r - g for r, g, b in row[100:]), 6)

    def test_glass_is_not_an_opaque_silhouette_blocker(self):
        actors, scene = behind_wall()
        actors[-1]["material"]["opacity"] = 0.5
        self.nodes.extend(actors)
        check_glass(self, self.picture("200x120", "0,60,200,1", **scene)[0])

    def test_camera_depth_attributes_occlusion_and_excludes_glass(self):
        actors, scene = behind_wall()
        self.nodes.extend(actors)
        for glass in (False, True):
            if glass:
                actors[-1]["material"]["opacity"] = .5
            image = self.picture("200x120", None, inspect="actor0,actor3,actor4,wall", **scene)
            (check_glass if glass else check_silhouette)(self, image[60])
            frame = json.loads((self.dir / "report.json").read_text())["frames"][0]
            behind, front, twice, wall = frame["coverage"]["subjects"]
            self.assertEqual(front["visible"], 32*40)
            self.assertEqual(front["visibleBox"], [104, 40, 32, 40])
            self.assertEqual(front["target"], [104, 40, 32])
            self.assertIsNone(twice["target"])
            self.assertEqual(twice["blockedBy"], [{"node": "actor3", "pixels": 32*40}])
            self.assertEqual(behind["isolated"], 32*40)
            self.assertEqual(behind["submitted"], 1)
            self.assertEqual(behind["fraction"], 1 if glass else 0)
            self.assertEqual(behind["blockedBy"], [] if glass else [{"node": "wall", "pixels": 32*40}])
            self.assertEqual(wall["opaqueParts"], 0 if glass else 1)
            self.assertEqual(wall["status"], "no_opaque_parts" if glass else "visible")
            self.assertEqual(behind["status"], "visible" if glass else "occluded")
            self.assertEqual(behind["target"] is not None, glass)
            self.assertLess(front["readPixels"], 200*120//4)
            self.assertAlmostEqual(front["bounds"]["min"][1], 0, places=4)
            mask = pixels(self.dir / frame["coverage"]["mask"])
            rgb = bytes.fromhex(front["maskColor"][1:])
            self.assertEqual(sum(bytes(px[:3]) == rgb for row in mask for px in row), front["visible"])

    def test_owner_matches_lit_winner_at_a_depth_tie_and_when_separated(self):
        # Both actors write camera depth. At an exact tie the last opaque
        # colour draw wins. Read the lit interior independently of the mask.
        actors, scene = behind_wall()
        shape = actors[0]["shape"]
        red = dict(id="red", shape=shape, position=[0, 0, 0], material=dict(glow="#bb0000"))
        green = dict(id="green", shape=shape, position=[0, 0, 0], material=dict(glow="#00bb00"))
        for order, closer, winner in [([red, green], False, 1), ([green, red], False, 0),
                                       ([red, green], True, 0)]:
            self.nodes[6:] = order
            red["position"][2] = .01 if closer else 0
            image = self.picture("200x120", None, inspect="red,green", **scene)
            self.assertGreater(image[60][100][winner], 120)
            self.assertLess(image[60][100][1-winner], 6)
            subjects = json.loads((self.dir / "report.json").read_text())["frames"][0]["coverage"]["subjects"]
            self.assertEqual(subjects[winner]["visible"], 32*40)
            loser = subjects[1-winner]
            self.assertEqual((loser["submitted"], loser["status"], loser["visible"]), (1, "occluded", 0))
            self.assertEqual(loser["blockedBy"], [dict(node=subjects[winner]["node"], pixels=32*40)])

    def starter_at_tick_19(self):
        scene = json.loads((ROOT / "games/starter/scene.json").read_text())
        src = self.dir / "scene.json"
        src.write_text(json.dumps(scene | {"tick": 19}))
        subprocess.run(["build/b3d-pack", "build/starter.wasm", src, self.dir / "start"],
                       cwd=ROOT, check=True, stdout=subprocess.DEVNULL, timeout=60)
        return self.dir / "start.html"

    def test_capture_hash_identifies_the_opened_page_during_replacement(self):
        page = self.starter_at_tick_19()
        (self.dir / "relative.js").write_text("window.manual = location.hash === '#manual';")
        original = page.read_bytes().replace(
            b"</head>", b'<script src="relative.js"></script><script>if (!window.manual) throw Error("context")</script></head>', 1)
        page.write_bytes(original)
        replacement = (ROOT / "dist/starter.html").read_bytes()
        (self.dir / "next.html").write_bytes(replacement)
        # Swap the build after fingerprinting, just before the real browser starts.
        browser = self.dir / "browser"
        browser.write_text("""#!/bin/bash
folder=${0%/*}
mv "$folder/next.html" "$folder/start.html"
for name in "$REAL_CHROME" google-chrome-stable google-chrome chromium chromium-browser; do
  if command -v "$name" >/dev/null; then exec "$name" "$@"; fi
done
exit 1
""")
        browser.chmod(0o755)
        env = dict(os.environ, REAL_CHROME=os.environ.get("B3D_CHROME", ""), B3D_CHROME=str(browser))
        subprocess.run(["build/blood-3d", "capture", page, self.dir, "--states"],
                       cwd=ROOT, env=env, check=True, stdout=subprocess.DEVNULL, timeout=120)
        report = json.loads((self.dir / "report.json").read_text())
        self.assertEqual(page.read_bytes(), replacement)
        self.assertEqual(report["htmlSha256"], hashlib.sha256(original).hexdigest())
        self.assertEqual(report["bytes"], len(original))
        self.assertEqual(report["frames"][0]["tick"], 19)

    def test_a_stuck_page_fails_and_closes_the_browser(self):
        page = self.dir / "stuck.html"
        for script, says in [("for (;;);", "stopped responding"),
                             ("addEventListener('load', () => setTimeout(() => { for (;;); }))", "stopped responding")]:
            with self.subTest(says=says):
                page.write_text(f"<!doctype html><body><script>{script}</script>")
                run = subprocess.run(["build/blood-3d", "capture", page, self.dir, "--states"],
                                     cwd=ROOT, capture_output=True, text=True, timeout=75)
                self.assertNotEqual(run.returncode, 0)
                self.assertIn(says, run.stdout)

    def test_omit_uses_reported_tick(self):
        cmd = ["build/blood-3d", "capture", self.starter_at_tick_19(), self.dir, "--size", "320x180",
               "--states", "--keys", "2 a", "--at", "0,1,2", "--inspect", "hero"]
        report = self.dir / "report.json"
        with self.subTest(tick=20):
            subprocess.run([*cmd, "--omit", "hero@20"], cwd=ROOT, check=True, stdout=subprocess.DEVNULL, timeout=120)
            frames = json.loads(report.read_text())["frames"]
            self.assertEqual([f["tick"] for f in frames], [19, 20, 21])
            self.assertEqual([f["coverage"]["subjects"][0]["submitted"] for f in frames], [3, 0, 3])
        with self.subTest(tick=1):
            run = subprocess.run([*cmd, "--omit", "hero@1"], cwd=ROOT, capture_output=True, text=True, timeout=120)
            self.assertNotEqual(run.returncode, 0)
            self.assertIn("--omit", run.stdout)
            self.assertTrue(json.loads(report.read_text())["incomplete"])

    def test_matched_checks_actor_omissions(self):
        for node in ("hero", "hunter"):
            for name, args in [(node, ["--without-actors"]), ("drop-" + node, ["--omit", node + "@0"])]:
                subprocess.run(["build/blood-3d", "capture", "dist/starter.html", self.dir / name,
                                "--size", "320x180", "--quality", "high", "--inspect", node, *args],
                               cwd=ROOT, check=True, stdout=subprocess.DEVNULL, timeout=120)
        compare = [sys.executable, "tools/compare-frames.py", "--matched", "--art"]
        for name, other, view, match in [("hero", "hunter", "lit", True),
                                         ("hero", "hero", "absent", True),
                                         ("drop-hero", "drop-hero", "lit", True),
                                         ("hero", "drop-hero", "lit", False),
                                         ("drop-hero", "drop-hunter", "lit", False),
                                         ("hero", "hunter", "absent", False)]:
            with self.subTest(name=name, other=other, view=view):
                run = subprocess.run([*compare, self.dir / name, self.dir / other, "--view", view],
                                     cwd=ROOT, capture_output=True, text=True, timeout=30)
                if match:
                    self.assertEqual(run.returncode, 0, run.stderr)
                    self.assertTrue(json.loads(run.stdout)["settingsChecked"])
                else:
                    self.assertNotEqual(run.returncode, 0)
                    self.assertIn("matching omit", run.stderr)

    def test_one_tick_omission_changes_pixels_with_same_game_and_pose(self):
        def play(*args, page="dist/starter.html"):
            subprocess.run(["build/blood-3d", "capture", page, self.dir, "--size", "480x270",
                            "--quality", "high", "--keys", "12 a", "--at", "10,11,12", *args],
                           cwd=ROOT, check=True, stdout=subprocess.DEVNULL, timeout=120)
            return json.loads((self.dir / "report.json").read_text())

        clean = play("--pace", "3")
        self.assertTrue(clean["profile"]["queryFree"])
        self.assertEqual(clean["profile"]["animationMs"]["n"], 3)
        self.assertIsNone(clean["profile"]["motionGpuMs"])
        self.assertGreaterEqual(clean["startupMs"]["ready"], clean["startupMs"]["firstDraw"])
        paired = play("--inspect", "hero", "--without-actors")
        # Move a solid HUD panel over the hero. Both the simulation and the
        # depth pass still see the actor, but none of its pixels reach the player.
        page = self.dir / "panel.html"
        panel = "<style>#hud::after{content:'';position:fixed;inset:152px auto auto 192px;width:56px;height:56px;background:#204060;z-index:99}</style>"
        page.write_text((ROOT / "dist/starter.html").read_text().replace("</head>", panel + "</head>", 1))
        covered = play("--inspect", "hero", "--without-actors", page=page)
        for i, frame in enumerate(covered["frames"]):
            x, y, w, h = frame["coverage"]["subjects"][0]["visibleBox"]
            for path in (f"lit-{i:04}.png", frame["withoutActors"]):
                rows = pixels(self.dir / path)
                self.assertEqual({tuple(rgb[:3]) for row in rows[y:y+h] for rgb in row[x:x+w]}, {(32, 64, 96)})
        fault = play("--inspect", "hero", "--omit", "hero@11", "--without-fx")
        scan = play("--inspect", "hero", "--omit", "hero@11", "--states")
        self.assertTrue(scan["states"])
        self.assertEqual(scan["imageSha256"], {})
        for i, (a, b) in enumerate(zip(clean["frames"], fault["frames"], strict=True)):
            self.assertEqual(scan["frames"][i]["coverage"], {k: v for k, v in b["coverage"].items() if k != "mask"})
            for field in ("tick", "hash", "game", "camera"):
                self.assertEqual(a[field], b[field])
                self.assertEqual(a[field], covered["frames"][i][field])
            actor, = b["coverage"]["subjects"]
            self.assertEqual(actor["opaqueParts"], 3)  # empty parent, body and two eyes
            self.assertGreater(actor["isolated"], 300)
            self.assertEqual(actor["visible"], 0 if i == 1 else actor["isolated"])
            self.assertEqual(actor["submitted"], 0 if i == 1 else 3)
            name = f"lit-{i:04}.png"
            self.assertEqual(clean["imageSha256"][name], paired["imageSha256"][name])
            missing = paired["imageSha256"][paired["frames"][i]["withoutActors"]]
            self.assertNotEqual(missing, clean["imageSha256"][name])
            self.assertEqual(paired["frames"][i]["coverage"], covered["frames"][i]["coverage"])
            self.assertNotEqual(covered["imageSha256"][name], clean["imageSha256"][name])
            if i == 1:
                self.assertEqual(missing, fault["imageSha256"][name])
            self.assertEqual(clean["imageSha256"][name] == fault["imageSha256"][name], i != 1)
            for path in (name, b["coverage"]["mask"], b["withoutFx"]):
                self.assertEqual(fault["imageSha256"][path], hashlib.sha256((self.dir / path).read_bytes()).hexdigest())

    def test_spotlight_follows_parent(self):
        nodes, scene = spotlight()
        self.nodes.extend(nodes)
        check_spot(self, self.picture("800x480", "0,240,800,2", **scene)[0])

        # Match the footprint at the wall with a perspective camera.
        # Even a fill without a shadow map must retain its cone.
        scene["lights"][0]["shadows"] = False
        camera = scene["camera"]
        camera["fov"] = math.degrees(2 * math.atan(camera.pop("ortho") / 5))
        check_spot(self, self.picture("800x480", "0,240,800,2", **scene)[0])

    def test_seven_spotlights_resolve_slender_shadows_in_separate_cells(self):
        # Include a dark bulb reserving the first row. Vary the wire
        # position so looking up a neighbouring lamp also fails the probe.
        lights = [dict(id="off", intensity=0)]
        self.nodes.append(dict(id="wall", position=[0, -2, -.15], shape=dict(kind="box", size=[9, 6, .3]),
                               material=dict(color="#bfbfbf", roughness=.85)))
        checks = []
        for i in range(7):
            x, y = (i % 4 - 1.5)*2, 2*(i // 4)
            offset = (i-3)*.047
            lights.append(dict(id=f"key{i}", position=[x-.9, y, 4], intensity=47, range=6, size=0,
                               spot=dict(direction=[.9, 0, -4], inner=8, outer=10)))
            self.nodes.append(dict(id=f"wire{i}", position=[x-.45+offset, y-.23, 2],
                                   shape=dict(kind="box", size=[.015, .46, .008])))
            checks.append((round(400+100*(x+2*offset)), 340-100*y))
        rows = self.picture("800x480", "0,0,800,480", lights=lights, sun=dict(intensity=0),
                            camera=dict(eye=[0, 1, 5], target=[0, 1, 0], ortho=2.4))
        for x, y in checks:
            self.assertLess(min(rows[y][u][0] for u in range(x-2, x+2)), 32)
            self.assertGreater(rows[y][x+7][0], 110)

    def test_haze_clips_the_beam_against_a_shadow(self):
        self.nodes.extend([
            dict(id="wall", position=[0, -4, -1.15], shape=dict(kind="box", size=[10, 10, .3])),
            dict(id="block", position=[-.9, .76, 1.1], shape=dict(kind="box", size=[.16, .48, 1.1])),
        ])
        lamp = dict(id="lamp", position=[-2.6, 1, 1.1], color="#fff2df", intensity=34, range=6, size=.5,
                    spot=dict(direction=[1, 0, 0], inner=12, outer=18))
        beam = dict(view="haze", haze=.12, lights=[lamp], sun=dict(intensity=0),
                    camera=dict(eye=[0, 1, 5], target=[0, 1, 0], ortho=2.4))
        rows = self.picture("800x480", "0,120,640,140", **beam)
        self.assertLess(rows[119][85][0], 2)       # behind the source
        self.assertGreater(rows[119][212][0], 90)  # in the beam
        self.assertLess(rows[119][462][0], 4)      # beyond the post
        self.assertGreater(rows[57][462][0], 15)   # over the top
        self.assertLess(rows[1][462][0], 3)        # outside the outer cone

        # Low retains the shaft without allocating a local shadow map.
        low = self.picture("800x480", "0,120,640,140", quality="low", **beam)
        self.assertGreater(low[119][462][0], 15)
        self.assertLess(low[1][462][0], 3)

    def test_haze_beam_crosses_the_skyline(self):
        # The lower half of a horizontal beam has a black wall behind
        # it. The upper half has open sky. Neither blocks any of the light.
        self.nodes.append(dict(id="wall", position=[0, -4, -8], shape=dict(kind="box", size=[10, 5, .3]),
                               material=dict(color="#000000")))
        lamp = dict(id="lamp", position=[-2.6, 1, 1], intensity=45, range=6, size=.5, shadows=False,
                    spot=dict(direction=[1, 0, 0], inner=12, outer=18))
        rows = self.picture("800x480", "395,200,10,80", view="haze", haze=.1, lights=[lamp],
                            sun=dict(intensity=0), camera=dict(eye=[0, 1, 5], target=[0, 1, 0], ortho=2.4))
        top, bottom = rows[20][5][0], rows[59][5][0]
        self.assertGreater(min(top, bottom), 45, (top, bottom))
        self.assertAlmostEqual(top, bottom, delta=9)

    def test_floor_depth_across_a_long_scene(self):
        # Distant scenery grows the procedural plane. Its depth still has to
        # separate thin markings just above the floor from buried geometry.
        self.nodes.append(dict(id="ridge", position=[78, 0, -280], shape=dict(kind="box", size=[30, 42, 98])))
        fixed = self.nodes.copy()
        for buried, side in ((False, 1), (True, 1), (True, -1)):
            with self.subTest(buried=buried, side=side):
                self.nodes = fixed.copy()
                for i, height in enumerate((0, .035, .08, .1, .12, .16, .2, .24, .3)):
                    y = -height - .02 if buried else height
                    self.nodes.append(dict(id=f"strip{i}", position=[2*i - 8, y, -145],
                                           shape=dict(kind="box", size=[.35, .01, 310]),
                                           material=dict(glow="#15ded9", strength=2)))
                crop = "0,250,800,170" if side > 0 else "0,30,800,170"
                rows = self.picture("800x450", crop, floor=True, sun=dict(intensity=0),
                                    camera=dict(eye=[0, 9.5*side, 6.2], target=[0, 7*side, -11], fov=54))
                if buried and side > 0:
                    self.assertLessEqual(max(min(g, b) for row in rows for r, g, b in row), 145)
                    continue
                # Count contiguous cyan spans. A single bright pixel cannot
                # stand in for a whole strip, or a whole strip for two.
                for y in (10, 60, 120, 160):
                    lit = [min(g, b) > 145 for r, g, b in rows[y]]
                    starts = [x for x in range(1, len(lit)) if lit[x] and not lit[x - 1]]
                    self.assertEqual(len(starts), 9, (y, starts))
                    self.assertTrue(all(lit[x + 1] for x in starts))

    def test_procedural_floor_after_haze_without_local_reflections(self):
        # The haze pass leaves the camera depth texture on unit zero.
        # The floor has no albedo texture that would replace it.
        row = self.picture("800x480", "395,235,10,10", floor=True, haze=.01, sun=dict(intensity=6),
                           camera=dict(eye=[0, 4, 4], target=[0, 0, 0], fov=38))[5]
        self.assertGreater(min(px[0] for px in row), 30)

    def test_water_bends_rays_and_filters_by_travel_distance(self):
        strips, scene = channel()
        self.nodes.extend(strips)
        rows = self.picture("800x480", "0,0,800,480", **scene)
        check_channel(self, [row[2::4] for row in rows[2::4]])

    def test_sunlight_collects_in_the_shallows(self):
        self.nodes.extend([
            dict(id="water", shape=dict(kind="plane", size=[5, 3]),
                 material=dict(color="#000000", water=dict(filter="#ffffff", caustics=1))),
            dict(id="sand", position=[0, -.7, 0], shape=dict(kind="plane", size=[5, 3]),
                 material=dict(color="#888888")),
        ])
        rows = self.picture("800x480", "200,129,400,198", camera=dict(eye=[0, 6, 0], target=[0, 0, 0], ortho=1.5),
                            sun=dict(elevation=63, azimuth=140, color="#ffffff", intensity=2.85))
        bright = [p[0] for row in rows for p in row]
        self.assertGreater(statistics.pstdev(bright), 16)
        self.assertTrue(85 < statistics.mean(bright) < 120)

    def test_repeated_meshes_keep_their_paint_and_winding_across_draws(self):
        # Cross the instance limit twice and reverse just one of the boxes.
        for k in range(20):
            self.nodes.append(dict(id=f"block{k}", shape=dict(kind="box", size=[0.75, 1, 1]),
                                   scale=[-1 if k == 17 else 1, 1, 1], position=[k - 9.5, 0, 0],
                                   material=dict(color=("#ff0000", "#00ff00", "#0000ff")[k % 3])))
        row = self.picture("800x480", "0,218,800,4", view="albedo", quality="low", sun=dict(intensity=0),
                           camera=dict(eye=[0, 0, 9], target=[0, 0, 0], ortho=6, fov=45))[2]
        for k in range(20):
            for channel, level in enumerate(row[k * 40 + 20][:3]):
                self.assertLess(abs(level - (255 if channel == k % 3 else 0)), 3, (k, channel))

    def test_interleaved_surfaces_keep_coplanar_winners_and_instance_paint(self):
        # A2 covers B0, not B1. A check against only the most recent
        # intervening surface would put B0 in front of A2.
        for i in range(6):
            for name, y, size in (("a", .6, .8), ("b", -.6, .6)):
                color = ("#ff0000", "#00ff00") if name == "a" else ("#0000ff", "#ffff00")
                self.nodes.append(dict(id=f"{name}{i}", shape=dict(kind="box", size=[size, size, .2], bevel=0),
                                       position=[-2.5, -.6, 0] if (name, i) == ("a", 2) else [i-2.5, y, 0],
                                       scale=[.5 if i == 1 else -1 if i == 5 else 1, 1, 1],
                                       material=dict(color=color[i % 2], glow="#ff0000" if name == "a" else "#0000ff",
                                                     roughness=.8 if i == 3 else .4, clearcoat=.5 if name == "b" else 0)))
        # Glass is submitted in a later pass. The second pane must stay on top.
        for i, glow in enumerate(("#ff0000", "#0000ff")):
            self.nodes.insert(7+i*3, dict(id=f"glass{i}", shape=dict(kind="box", size=[.6, .6, .2], bevel=0),
                                          position=[-.5, .6, 0], material=dict(glow=glow, opacity=.5)))
        image = self.picture("240x120", None, inspect="a2,b0", quality="low", sun=dict(intensity=0),
                             camera=dict(eye=[0, 0, 7], target=[0, 0, 0], ortho=1.5))
        front, back = json.loads((self.dir / "report.json").read_text())["frames"][0]["coverage"]["subjects"]
        self.assertEqual(front["visible"], 32*32)
        self.assertEqual(back["blockedBy"], [dict(node="a2", pixels=24*24)])
        self.assertGreater(image[72][20][0], image[72][20][2] + 100)
        self.assertLess(max(image[20][72][:3]), 10)  # scaled A1
        r, g, b = image[20][100][:3]
        self.assertGreater(b, r+20)
        self.assertGreater(r, g+20)

        # Profile separately. A3 and B3 have a different material, and
        # A5 and B5 reverse winding. Neither may use the preceding group.
        subprocess.run(["build/blood-3d", "capture", self.dir / "study.html", self.dir,
                        "--size", "240x120", "--quality", "low", "--views", "albedo,roughness,lit", "--profile", "1"],
                       cwd=ROOT, check=True, stdout=subprocess.DEVNULL, timeout=120)
        base = pixels(self.dir / "albedo-0000.png")
        for y, expected in ((20, "rg-grg"), (72, "rybyby")):
            for i, color in enumerate(expected):
                if color == "-":
                    continue
                self.assertEqual(tuple(v > 100 for v in base[y][20+40*i][:3]),
                                 (color in "ry", color in "gy", color == "b"), (i, y, color))
        rough = pixels(self.dir / "roughness-0000.png")[72]
        for i in range(6):
            self.assertAlmostEqual(rough[20+40*i][0], 255*(.8 if i == 3 else .4), delta=3)
        calls = json.loads((self.dir / "report.json").read_text())["profile"]["calls"]
        # Shadow and depth each submit two batches and one mirrored draw.
        # Colour batches A0/1/4 and B0/1/2/4. A2, the two overrides,
        # the two mirrored draws and both glass panes stay separate.
        self.assertEqual((calls["drawElementsInstanced"], calls["drawElements"]), (6, 9))

    def test_local_shadows_cross_cube_edges_and_leave_fill_lights_alone(self):
        # A vertical post between the lamp and the wall. View it from the
        # other side, clear of its own shadow. The centre ray is on -X/-Z.
        self.nodes.extend([
            dict(id="wall", position=[0,0,-1], shape=dict(kind="box",size=[6,4,0.2]),
                 material=dict(color="#c0c0c0", roughness=0.9)),
            dict(id="post", position=[1.4,0,0.5], shape=dict(kind="box", size=[0.3,3,0.1])),
        ])
        light = dict(id="lamp", position=[2.4,1.5,1.5], intensity=30, range=9, size=0)
        def sample():
            row = self.picture("800x480", "380,238,38,4", sun=dict(intensity=0),
                               camera=dict(eye=[5,1.5,6], target=[0,1.5,-0.9], fov=30),
                               lights=[dict(id="off", intensity=0), light])[2]
            return [px[0] for px in row]
        self.assertLess(max(sample()), 5)
        light["shadows"] = False
        self.assertGreater(min(sample()), 95)
        light["shadows"] = True
        self.nodes[-1]["material"] = dict(glow="#ffffff")
        self.assertGreater(min(sample()), 95)

    def test_gloss_resolves_the_size_of_a_lamp(self):
        plate, scene = reflector()
        self.nodes.append(plate)
        row = [p[0] for p in self.picture("800x480", "0,238,800,4", **scene)[2]]
        self.assertGreater(row[240], row[560] + 35)
        self.assertLess(row[200], 40)
        self.assertGreater(row[520], 90)

    def test_a_large_source_on_rough_metal_matches_the_integral(self):
        plate, scene = rough_reflector()
        self.nodes.append(plate)
        row = self.picture("160x96", "0,48,160,1", **scene)[0]
        self.assertGreater(row[48][0], 45)
        self.assertAlmostEqual(row[48][0], row[112][0], delta=4)

    def test_a_prism_refracts_light_from_outside_its_tile(self):
        plate, scene = inclined_glass()
        self.nodes.append(plate)
        row = [rgb[0] for rgb in self.picture("160x96", "0,46,160,4", **scene)[2]]
        self.assertGreater(max(row), 175)
        self.assertAlmostEqual(row.index(max(row)), 108, delta=2)

    def test_a_reflection_box_projects_the_set_without_game_actors(self):
        # One emitter and two sunlit walls. Emissive panes alone
        # would not catch a reversal of winding in a cube capture.
        self.nodes.append(dict(id="walls", reflection_box=dict(size=[8, 6, 4])))
        for i, (x, color) in enumerate([(-1.35, "#ff1400"), (0.65, "#0fc700"), (2.65, "#001fff")]):
            self.nodes.append(dict(id=f"window{i}", parent="walls", position=[x, -1.5, 2.025],
                                   shape=dict(kind="box", size=[2, 3, 0.05]),
                                   material=dict(glow=color, color="#000000") if i == 0 else dict(color=color)))
        # Behind the eye, a white wall would cover every window if included.
        self.nodes.append(dict(id="actor", position=[0, -2, 1.68], shape=dict(kind="box", size=[8, 4, 0.02]),
                               material=dict(glow="#ffffff", strength=5)))
        for i, r in enumerate([0.04, 0.8]):
            self.nodes.append(dict(id=f"mirror{i}", position=[0, 0.04 - i * 0.8, -0.1],
                                   shape=dict(kind="box", size=[7, 0.76, 0.2]),
                                   material=dict(color="#ffffff", metallic=1, roughness=r)))
        rows = self.picture("800x480", "0,110,800,210", camera=dict(eye=[0, 0, 1.5], target=[0, 0, 0], fov=60),
                            sun=dict(intensity=4, azimuth=180, elevation=43, color="#ffffff"))
        # The virtual camera sees the two transitions 1.5 + 2 metres away.
        sharp, rough = rows[40], rows[200]
        for channel, x in enumerate([-0.35, 1.65]):
            at = 400 + 240 * x / (3.5 * math.tan(math.pi / 6))
            crossing = next(i for i, rgb in enumerate(sharp) if rgb[channel + 1] > max(rgb[channel], 80))
            self.assertAlmostEqual(at, crossing, delta=9)
        self.assertGreater(sharp[465][1] - rough[465][1], 45)
        self.assertLess(max(sharp[465][0], sharp[465][2]), 55)

    def test_irradiance_lights_the_pigment_on_a_separate_uv(self):
        self.nodes.append(light_chart(self.dir))
        row = self.picture("800x480", "340,237,120,6", camera=dict(eye=[0, 1, 7], target=[0, 1, 0], ortho=7.5),
                           sun=dict(intensity=0))[3]
        self.assertAlmostEqual(row[44][0], 198, delta=4)
        self.assertAlmostEqual(row[76][1], 106, delta=4)
        self.assertLess(max(row[44][1], row[76][0]), 5)
        # Red occlusion runs in the same UV direction but stays linear.
        ao = self.picture("800x480", "340,237,120,6", camera=dict(eye=[0, 1, 7], target=[0, 1, 0], ortho=7.5),
                          sun=dict(intensity=0), view="ao")[3]
        self.assertAlmostEqual(ao[44][0], 64, delta=1)
        self.assertAlmostEqual(ao[76][0], 192, delta=1)

    def test_reflected_irradiance_reads_the_metal_texture(self):
        nodes, camera = reflected_chart(self.dir)
        self.nodes.extend(nodes)
        row = self.picture("800x480", "270,342,260,6", camera=camera, sun=dict(intensity=0))[3]
        check_reflected_chart(self, row, 85)

    def test_linear_sampler_does_not_filter_across_light_charts(self):
        self.nodes.extend(atlas_pair(self.dir))
        row = self.picture("800x480", "340,237,120,6", camera=dict(eye=[0, 1, 7], target=[0, 1, 0], ortho=7.5),
                           sun=dict(intensity=0))[3]
        self.assertGreater(row[12][0] - row[12][1], 155)
        self.assertGreater(min(row[108][:2]), 160)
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

    def test_rain_lands_on_the_coat(self):
        nodes, scene = rain_plate()
        # A thin coated surface outside the sampled strip must leave
        # the solid coat's rain uniforms and highlight intact.
        nodes.append(dict(id="leaf", position=[-1.45, .3, 0], shape=dict(kind="plane", size=[.4, .4]),
                          material=dict(translucency=.5, clearcoat=.7)))
        self.nodes.extend(nodes)
        check_rain(self, self.picture("800x480", "310,238,180,4", **scene)[2])

    def test_a_lamp_picks_out_the_polished_band_of_a_clearcoat(self):
        plate, scene = lacquer(self.dir)
        self.nodes.append(plate)
        scene["sun"]["intensity"] = 0
        lamp = dict(id="key", position=[-0.25, 1, 4], color="#ffffff", intensity=6, range=8, size=0.14)
        row = self.picture("800x480", "0,238,800,4", lights=[lamp], **scene)[2]
        self.assertGreater(row[350][0], 190)
        self.assertLess(max(row[250] + row[450] + row[550]), 10)

    def test_only_thin_dielectrics_transmit_the_backlight(self):
        board(self.dir / "cloth.glb", doubleSided=True, pbrMetallicRoughness={"metallicFactor": 0},
              extensions={"KHR_materials_diffuse_transmission": {
                  "diffuseTransmissionFactor": 0.51, "diffuseTransmissionColorFactor": [1, 0.2, 0.02]}})
        for x, material in [(-2.4, {"translucency": 0}), (0, {}), (2.4, {"metallic": 1})]:
            self.nodes.append(dict(id=f"sail{len(self.nodes)}", shape=dict(kind="model", file="cloth.glb"),
                                   position=[x, 0, 0], material=material))
        scene = dict(camera=dict(eye=[0, 1, 7], target=[0, 1, 0], fov=33),
                     sun=dict(intensity=3, azimuth=180, elevation=18))
        row = self.picture("800x480", "0,237,800,6", **scene)[3]
        self.assertLess(max(row[122] + row[678]), 8)
        self.assertGreater(row[400][0], max(105, row[400][1] * 1.3))

        # With the metal outside the view the same cloth takes the plain sheet path.
        self.nodes[-1]["position"][0] = 30
        cloth = self.picture("800x480", "398,237,4,6", **scene)[3][2]
        for before, after in zip(row[400], cloth):
            self.assertAlmostEqual(before, after, delta=1)

    def test_mixed_coats_keep_transmission_in_both_camera_passes(self):
        for name, mode in (("cloth", "OPAQUE"), ("veil", "BLEND")):
            board(self.dir / f"{name}.glb", alphaMode=mode, doubleSided=True,
                  pbrMetallicRoughness={"metallicFactor": 0})
        for x, name, thin in [(-2.4, "cloth", 0), (0, "cloth", .65), (2.4, "veil", .65)]:
            self.nodes.append(dict(id=f"panel{len(self.nodes)}", position=[x, 0, 0],
                                   shape=dict(kind="model", file=f"{name}.glb"),
                                   material=dict(color="#ff4008", clearcoat=.5, translucency=thin,
                                                 opacity=.5 if name == "veil" else 1)))
        row = self.picture("800x480", "0,237,800,6", quality="low",
                           camera=dict(eye=[0, 1, 7], target=[0, 1, 0], fov=33),
                           sun=dict(intensity=3, azimuth=180, elevation=18))[3]
        self.assertLess(max(row[122]), 8, row[122])
        for pixel in (row[400], row[678]):
            self.assertGreater(pixel[0], max(85, pixel[1] * 1.3), pixel)
        self.assertGreater(row[400][0] - row[678][0], 15)


if __name__ == "__main__":
    unittest.main()
