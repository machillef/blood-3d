"""The native renderer through its exported functions: errors come back as words, and a closed one stays closed."""
import ctypes as c
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from test_webgpu_abi import wgpu_archive

ROOT = Path(__file__).resolve().parent.parent
# A new process, because a mistake here can end it.
USE = """
import ctypes as c, sys
lib = c.CDLL(sys.argv[1])
lib.b3d_new.restype = c.c_uint64
room = c.create_string_buffer(600)
size = c.c_size_t
quad = b"@vertex fn overlay_vs(@location(0) a: vec4f, @location(1) b: vec3u) -> @builtin(position) vec4f { return a; } @fragment fn overlay_fs() -> @location(0) vec4f { return vec4f(1); }"
def error(card):
    n = lib.b3d_error(c.byref(card), room, size(600))
    return room.raw[:n].decode()
def open_card(card, shader=b""): return lib.b3d_open(c.byref(card), None, c.c_uint64(0), shader, size(len(shader)), room, size(200))
def overlay(card, shader): return lib.b3d_overlay(c.byref(card), shader, size(len(shader)), (c.c_uint32 * 7)(), size(1))
for _ in range(3):
    card = c.c_uint64(lib.b3d_new())
    copy = c.c_uint64(card.value)
    print(overlay(card, quad), error(card))
    print(open_card(card) > 0, open_card(card) > 0)
    print(overlay(card, b"nonsense"), "parsing" in error(card), repr(error(card)))
    print(overlay(card, quad), repr(error(card)))
    print(open_card(card, b"fn unused() {}"), "sun_vs" in error(card))
    print(open_card(card) > 0, repr(error(card)))
    lib.b3d_close(c.byref(card))
    print(open_card(copy), overlay(copy, quad), lib.b3d_finish(c.byref(copy), 0, None, size(0)), repr(error(copy)))
    lib.b3d_close(c.byref(copy))
"""
SAID = """0 invalid screen batch
True True
0 True ''
1 ''
0 True
True ''
0 0 0 ''
"""


class Card(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.lib = Path(folder.name) / "libcard.so"
        cls.lib_dir = wgpu_archive() / "lib"
        subprocess.run(["blood", "build", "b3d_app", "--emit", "cdylib", "-o", cls.lib], cwd=ROOT, check=True, capture_output=True)

    def use(self, code, **env):
        env = dict(os.environ, LD_LIBRARY_PATH=str(self.lib_dir), **env)
        run = subprocess.run([sys.executable, "-c", code, self.lib], env=env, capture_output=True, text=True, timeout=120)
        self.assertEqual(run.returncode, 0, run.stderr)
        return run.stdout

    def test_errors_are_words_and_a_closed_card_stays_closed(self):
        self.assertEqual(self.use(USE), SAID * 3)

    def test_a_machine_without_a_card_is_told_so(self):
        last = USE.split("for _ in")[0] + "card = c.c_uint64(lib.b3d_new()); print(open_card(card), error(card))"
        said = self.use(last, VK_DRIVER_FILES="/nonexistent.json", VK_ICD_FILENAMES="/nonexistent.json")
        self.assertTrue(said.startswith("0 no Vulkan graphics card: "), said)


if __name__ == "__main__":
    unittest.main()
