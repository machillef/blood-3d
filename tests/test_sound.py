"""Native sound through ALSA's file device, so nothing is heard and every sample can be compared."""
import ctypes as c
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_webgpu_abi import wgpu_archive

ROOT = Path(__file__).resolve().parent.parent
# A new process, because ALSA reads its configuration once.
PLAY = """
import ctypes as c, sys
lib = c.CDLL(sys.argv[1])
device = (c.c_uint64 * 1)()
lib.b3d_sound_write.argtypes = [c.c_void_p, c.POINTER(c.c_int16), c.c_size_t]
block = (c.c_int16 * 1600)(*range(-800, 800))
opened = lib.b3d_sound_open(device)
print(opened, lib.b3d_sound_open(device), lib.b3d_sound_write(device, block, 1600), lib.b3d_sound_write(device, block, 3))
copy = (c.c_uint64 * 1)(*device)
lib.b3d_sound_close(device)
print(any(device), lib.b3d_sound_write(device, block, 2))
lib.b3d_sound_close(device)
again = lib.b3d_sound_open(device)
print(lib.b3d_sound_write(copy, block, 2))
lib.b3d_sound_close(copy)  # A copy of a closed device must not reach the new one.
print(again, lib.b3d_sound_write(device, block, 1600))
lib.b3d_sound_close(device)
"""


class Sound(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            c.CDLL("libasound.so.2")
        except OSError:
            raise unittest.SkipTest("needs libasound.so.2")
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.dir = Path(folder.name)
        cls.lib = cls.dir / "libsound.so"
        cls.lib_dir = wgpu_archive() / "lib"
        subprocess.run(["blood", "build", "b3d_app", "--emit", "cdylib", "-o", cls.lib], cwd=ROOT, check=True, capture_output=True)

    def play(self, config):
        (self.dir / "asound.conf").write_text(config)
        env = dict(os.environ, ALSA_CONFIG_PATH=str(self.dir / "asound.conf"), LD_LIBRARY_PATH=str(self.lib_dir))
        run = subprocess.run(["python3", "-c", PLAY, self.lib], env=env, check=True, capture_output=True, text=True, timeout=30)
        self.assertEqual(run.stderr, "")
        return run.stdout.split()

    def test_samples_reach_the_device_unchanged(self):
        out = self.dir / "out.raw"
        said = self.play('pcm.!default { type file slave.pcm { type null } file "%s" format raw }\n' % out)
        self.assertEqual(said, ["1", "1", "800", "-1", "False", "-1", "-1", "1", "800"])
        self.assertEqual(out.read_bytes(), b"".join(n.to_bytes(2, "little", signed=True) for n in range(-800, 800)))

    def test_a_missing_device_stays_off_quietly(self):
        said = self.play("pcm.!default { type hw card 77 }\n")
        self.assertEqual(said, ["0", "0", "-1", "-1", "False", "-1", "-1", "0", "-1"])


if __name__ == "__main__":
    unittest.main()
