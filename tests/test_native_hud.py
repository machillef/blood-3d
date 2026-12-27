"""Window pixels and real pointer input. Build with B3D_TARGET=tempest tools/build.sh."""
import ctypes
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import tempfile
import time
import unittest

from test_program import PROGRAM, ROOT, pixels


class ReplayHud(unittest.TestCase):
    def test_window_layout_and_pointer_at_the_last_requested_tick(self):
        env = {**os.environ, "DISPLAY": ""}
        with tempfile.TemporaryDirectory(dir=ROOT / "build") as folder:
            shot = Path(folder) / "replay.png"
            game = Path(PROGRAM).with_name("tempest")
            args = [game, "--keys", "209, 2 @0.6875:0.644, 1 _", "--at", "0,210"]
            plain = json.loads(subprocess.check_output(args, env=env, timeout=30))
            ready = json.loads(subprocess.check_output([*args, "--out", shot, "--hud", "640x360"], env=env, timeout=90))
            self.assertEqual(plain, ready)
            self.assertEqual(ready[-1]["game"]["phase"], "ready")
            frame = pixels(shot)
            self.assertEqual((len(frame[0]), len(frame)), (640, 360))
            self.assertEqual(frame[232][440], (255, 247, 223))  # Highlight at the scripted pointer.
            self.assertEqual(frame[222][116], (255, 247, 223))  # Space shortcut on the same button.
            started = json.loads(subprocess.check_output(
                [game, "--keys", "1 _", "--out", shot, "--hud", "384x384"], env=env, timeout=90))
            self.assertEqual(started["game"]["phase"], "play")
            self.assertGreater(started["camera"]["fov"], ready[-1]["camera"]["fov"])
            frame = pixels(shot)
            self.assertEqual((len(frame[0]), len(frame)), (384, 384))
            self.assertEqual(frame[10][8], (109, 228, 207))  # Stats, at single scale.

    def test_invalid_capture_does_not_replace_a_picture(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "build") as folder:
            pic = Path(folder) / "existing.png"
            pic.write_bytes(b"previous")
            game = Path(PROGRAM).with_name("tempest")
            script, out, size = ["--keys", "1"], ["--out", pic], ["--hud", "640x360"]
            for args in [script + size, out + size, script + out + size * 2,
                         *(script + out + ["--hud", v] for v in ["", "64x", "0x48", "64x48x4", "4097x80",
                                                                 "4096x4096", "18446744073709551615x80"])]:
                result = subprocess.run([game, *args], text=True, capture_output=True, timeout=10)
                self.assertEqual(result.returncode, 1, result)
                self.assertEqual(json.loads(result.stdout)["error"]["code"], "bad_argument")
                self.assertEqual(pic.read_bytes(), b"previous")


@unittest.skipUnless(shutil.which("Xvfb") and shutil.which("xdotool"), "needs Xvfb and xdotool")
class X11Window(unittest.TestCase):
    def launch(self, game, title, *game_args):
        server = subprocess.Popen(["Xvfb", "-displayfd", "1", "-screen", "0", "1280x720x24", "-nolisten", "tcp"],
                                  stdout=subprocess.PIPE, text=True)
        self.addCleanup(server.communicate)
        self.addCleanup(server.kill)
        display = ":" + server.stdout.readline().strip()
        self.env = {**os.environ, "DISPLAY": display}
        # Sample the displayed X11 surface without requiring an image library.
        self.x = ctypes.CDLL("libX11.so.6")
        p, n, i = ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int
        for name, result, args in [("XOpenDisplay", p, [ctypes.c_char_p]), ("XDefaultRootWindow", n, [p]),
                                   ("XGetImage", p, [p, n, i, i, i, i, n, i]), ("XGetPixel", n, [p, i, i]),
                                   ("XDestroyImage", i, [p]), ("XCloseDisplay", i, [p])]:
            getattr(self.x, name).restype, getattr(self.x, name).argtypes = result, args
        self.display = self.x.XOpenDisplay(display.encode())
        self.assertTrue(self.display)
        self.addCleanup(self.x.XCloseDisplay, self.display)
        self.root = self.x.XDefaultRootWindow(self.display)
        self.game = subprocess.Popen([Path(PROGRAM).with_name(game), *game_args], env=self.env, cwd=ROOT,
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.addCleanup(self.game.communicate)
        self.addCleanup(self.game.kill)
        self.window = self.do("search", "--sync", "--onlyvisible", "--name", title)
        self.do("windowfocus", self.window, "mousemove", 20, 20)

    def do(self, *args):
        return subprocess.check_output(["xdotool", *map(str, args)], env=self.env, text=True, timeout=15).strip()

    def expect(self, x, y, color):
        end = time.monotonic() + 45
        while True:
            if self.game.poll() is not None:
                self.fail(self.game.communicate())
            image = self.x.XGetImage(self.display, self.root, x, y, 1, 1, 0xffffffff, 2)
            self.assertTrue(image)
            pixel = self.x.XGetPixel(image, 0, 0) & 0xffffff
            self.x.XDestroyImage(image)
            if pixel == color:
                return
            if time.monotonic() > end:
                self.fail(f"pixel ({x}, {y}): expected #{color:06x}, got #{pixel:06x}")
            time.sleep(0.05)

    def finish(self):
        self.do("key", "Escape")
        out, err = self.game.communicate(timeout=30)
        self.assertEqual(self.game.returncode, 0, err)
        state = json.loads(out)
        self.assertEqual(state["phase"], "play", state)
        return state


class NativeHud(X11Window):
    def setUp(self):
        # Skip the long camera flight on software Vulkan. Leave the game's
        # menu, movement rules, controls and real scene geometry in place.
        folder = tempfile.TemporaryDirectory(dir=ROOT / "build")
        self.addCleanup(folder.cleanup)
        scene = json.loads((ROOT / "games/tempest/scene.json").read_text())
        scene["intro"]["ticks"] = 1
        self.origin = next(n["position"] for n in scene["nodes"] if n["id"] == "rover")
        path = Path(folder.name) / "scene.json"
        path.write_text(json.dumps(scene))
        self.launch("tempest", "Tempest Ridge", "--scene", path)
        self.do("windowsize", self.window, 800, 450)
        self.expect(520, 276, 0xffcd65)  # Start
        self.do("windowsize", self.window, 640, 360)
        self.expect(440, 232, 0xffcd65)
        self.expect(310, 232, 0x102034)  # Label ink
        self.expect(116, 222, 0xffcd65)  # Space shortcut

    def test_start_consumes_the_press_and_drag(self):
        # Enter from a non-action part of the menu. Releasing over Start
        # and right-clicking it should only preview the button.
        self.do("mousemove", 120, 162, "mousedown", 1, "mousemove", 320, 230, "mouseup", 1)
        self.expect(440, 232, 0xfff7df)
        self.do("click", 3, "mousemove", 25, 90)
        self.expect(440, 232, 0xffcd65)
        self.do("mousemove", 440, 232, "mousedown", 1, "mousemove", 560, 60)
        self.expect(39, 35, 0xffdb73)  # Crystals
        self.expect(155, 35, 0x80f6e2)  # Hull
        # Capture must survive a resize, even when the pointer moves
        # from the dismissed menu to a valid point in the world.
        self.do("windowsize", self.window, 384, 216, "mousemove", 263, 139)
        self.expect(8, 10, 0x6de4cf)
        self.do("mouseup", 1, "mousemove", 20, 18, "click", 1)
        state = self.finish()
        self.assertEqual(state["waypoints"], 0, state)
        self.assertEqual(state["at"], self.origin, state)

    def test_space_starts_and_the_same_point_then_moves_the_rover(self):
        self.do("key", "space")
        self.expect(39, 35, 0xffdb73)
        self.do("mousemove", 440, 232, "click", 1, "windowsize", self.window, 384, 216)
        self.expect(8, 10, 0x6de4cf)  # A new frame at single-pixel scale.
        state = self.finish()
        self.assertNotEqual(state["at"], self.origin, state)

    def test_focus_loss_cancels_a_pending_menu_press_and_held_key(self):
        # Queue the whole interaction before the game can tick. A stale
        # menu tap or movement key would dismiss the title after refocus.
        self.game.send_signal(signal.SIGSTOP)
        try:
            _, status = os.waitpid(self.game.pid, os.WUNTRACED)
            self.assertTrue(os.WIFSTOPPED(status))
            self.do("mousemove", 440, 232, "mousedown", 1, "keydown", "d",
                    "windowfocus", self.root, "keyup", "d", "mouseup", 1,
                    "windowfocus", self.window, "mousemove", 20, 20,
                    "windowsize", self.window, 800, 450)
        finally:
            self.game.send_signal(signal.SIGCONT)
        self.expect(520, 276, 0xffcd65)
        self.do("mousemove", 520, 276, "click", 1)
        self.expect(39, 35, 0xffdb73)
        self.assertEqual(self.finish()["at"], self.origin)


if __name__ == "__main__":
    unittest.main()
