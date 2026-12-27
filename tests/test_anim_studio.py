"""Unit tests for tools/anim-studio.sh using synthetic temporary GLB files."""
import json
import os
import stat
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "tools" / "anim-studio.sh"
BASE_SCENE = ROOT / "games" / "anim_sandbox" / "scene.json"


def make_glb(
    path: Path,
    *,
    height: float | None = 1.0,
    with_mesh: bool = True,
    extensions_required: list[str] | None = None,
    extensions_used: list[str] | None = None,
) -> Path:
    """Write a minimal valid glTF 2.0 binary (.glb) file for header inspection tests."""
    gltf: dict = {"asset": {"version": "2.0"}}
    if with_mesh:
        acc: dict = {"componentType": 5126, "count": 3, "type": "VEC3"}
        if height is not None:
            acc["min"] = [-0.5, 0.0, -0.25]
            acc["max"] = [0.5, height, 0.25]
        gltf["accessors"] = [acc]
        gltf["meshes"] = [{"primitives": [{"attributes": {"POSITION": 0}}]}]
    if extensions_required:
        gltf["extensionsRequired"] = extensions_required
    if extensions_used:
        gltf["extensionsUsed"] = extensions_used

    json_bytes = json.dumps(gltf).encode("utf-8")
    pad = (4 - (len(json_bytes) % 4)) % 4
    json_bytes += b" " * pad
    total_len = 12 + 8 + len(json_bytes)
    header = struct.pack("<4sII", b"glTF", 2, total_len)
    chunk_hdr = struct.pack("<II", len(json_bytes), 0x4E4F534A)
    path.write_bytes(header + chunk_hdr + json_bytes)
    return path


class AnimStudioTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def run_cli(self, *args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
        return subprocess.run(
            [str(SCRIPT), *args],
            capture_output=True,
            text=True,
            cwd=str(self.tmp),
            env=env,
            check=False,
        )

    def test_help_exits_zero_and_documents_options(self):
        res = self.run_cli("--help")
        self.assertEqual(res.returncode, 0, res.stderr)
        for flag in ("--web", "--native", "--no-open", "--dry-run", "--scale", "--out", "-h, --help"):
            self.assertIn(flag, res.stdout)

    def test_dry_run_no_args_uses_builtin_biped(self):
        out = self.tmp / "builtin_out"
        res = self.run_cli("--dry-run", "--out", str(out))
        self.assertEqual(res.returncode, 0, res.stderr)

        scene_path = out / "studio_scene.json"
        self.assertTrue(scene_path.is_file())
        self.assertFalse((out / "studio_manifest.json").exists())

        actual = json.loads(scene_path.read_text(encoding="utf-8"))
        expected = json.loads(BASE_SCENE.read_text(encoding="utf-8"))
        self.assertEqual(actual, expected)

        units = [n for n in actual["nodes"] if n.get("id", "").startswith("u") and n["id"][1:].isdigit()]
        self.assertEqual(len(units), 9)
        self.assertTrue(all(n["shape"]["kind"] == "biped" for n in units))

    def test_dry_run_two_glbs_and_skips_meshless_anim_glb(self):
        short_glb = make_glb(self.tmp / "alpha.glb", height=1.0)
        tall_glb = make_glb(self.tmp / "beta.glb", height=2.0)
        anim_only = make_glb(self.tmp / "idle_clip.glb", with_mesh=False)
        out = self.tmp / "two_out"

        res = self.run_cli("--dry-run", "--out", str(out), str(short_glb), str(anim_only), str(tall_glb))
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("idle_clip.glb", res.stderr)

        scene_path = out / "studio_scene.json"
        manifest_path = out / "studio_manifest.json"
        self.assertTrue(scene_path.is_file())
        self.assertTrue(manifest_path.is_file())

        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(
            manifest,
            [
                {"index": 0, "name": "alpha", "file": "assets/alpha.glb", "scale": 1.85},
                {"index": 1, "name": "beta", "file": "assets/beta.glb", "scale": 0.925},
            ],
        )
        self.assertTrue((out / "assets" / "alpha.glb").is_file())
        self.assertTrue((out / "assets" / "beta.glb").is_file())
        self.assertFalse((out / "assets" / "idle_clip.glb").exists())

        scene = json.loads(scene_path.read_text(encoding="utf-8"))
        by_id = {n["id"]: n for n in scene["nodes"]}
        for i in range(9):
            node = by_id[f"u{i}"]
            expected_entry = manifest[i % 2]
            self.assertEqual(node["shape"], {"kind": "model", "file": expected_entry["file"]})
            self.assertEqual(node["scale"], [expected_entry["scale"]] * 3)
            self.assertEqual(node["rotation"], [0, 0, 0])

        # Arena landmarks and shadows remain intact.
        for kept in ("lane-0", "frost-curb-w", "haste-curb-e", "limp-curb", "sh0", "sh8"):
            self.assertIn(kept, by_id)

    def test_dry_run_single_glb_assigns_all_nine_slots(self):
        hero = make_glb(self.tmp / "hero.glb", height=1.85)
        out = self.tmp / "one_out"
        res = self.run_cli("--dry-run", "--out", str(out), str(hero))
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertFalse((out / "studio_manifest.json").exists())

        scene = json.loads((out / "studio_scene.json").read_text(encoding="utf-8"))
        by_id = {n["id"]: n for n in scene["nodes"]}
        for i in range(9):
            self.assertEqual(by_id[f"u{i}"]["shape"], {"kind": "model", "file": "assets/hero.glb"})
            self.assertEqual(by_id[f"u{i}"]["scale"], [1.0, 1.0, 1.0])

    def test_directory_discovery_skips_hidden_dirs_and_sorts(self):
        asset_dir = self.tmp / "chars"
        hidden_dir = asset_dir / ".cache"
        nested_dir = asset_dir / "sub"
        hidden_dir.mkdir(parents=True)
        nested_dir.mkdir(parents=True)
        make_glb(asset_dir / "zeta.glb", height=1.85)
        make_glb(nested_dir / "alpha.glb", height=1.0)
        make_glb(hidden_dir / "secret.glb", height=1.0)
        make_glb(asset_dir / "clip_only.glb", with_mesh=False)

        out = self.tmp / "dir_out"
        res = self.run_cli("--dry-run", "--out", str(out), str(asset_dir))
        self.assertEqual(res.returncode, 0, res.stderr)

        manifest = json.loads((out / "studio_manifest.json").read_text(encoding="utf-8"))
        self.assertEqual([m["name"] for m in manifest], ["alpha", "zeta"])

    def test_detects_meshopt_compression_and_reports_missing_dequantizer(self):
        compressed = make_glb(
            self.tmp / "tripo.glb",
            height=1.0,
            extensions_required=["EXT_meshopt_compression", "KHR_mesh_quantization"],
        )
        out = self.tmp / "meshopt_missing_out"

        # Provide only python3/coreutils in PATH (no gltf-transform or npx) to test the hint cleanly.
        minimal_bin = self.tmp / "minimal_bin"
        minimal_bin.mkdir()
        for tool in ("bash", "python3", "dirname", "pwd"):
            found = subprocess.run(["which", tool], capture_output=True, text=True, check=False).stdout.strip()
            if found:
                (minimal_bin / tool).symlink_to(found)
        env = {"PATH": str(minimal_bin)}

        res = self.run_cli("--dry-run", "--out", str(out), str(compressed), env=env)
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("EXT_meshopt_compression", res.stderr)
        self.assertIn("gltf-transform", res.stderr)

    def test_meshopt_decompression_uses_raw_cache_and_scales(self):
        compressed = make_glb(
            self.tmp / "tripo_unit.glb",
            height=1.0,
            extensions_required=["EXT_meshopt_compression"],
        )
        fake_bin = self.tmp / "fake_bin"
        fake_bin.mkdir()
        raw_template = make_glb(self.tmp / "raw_template.glb", height=2.0)
        mock_tool = fake_bin / "gltf-transform"
        mock_tool.write_text(
            f"#!/bin/bash\nset -euo pipefail\n[[ \"$1\" == dequantize ]] || exit 2\ncp {str(raw_template)!r} \"$3\"\n",
            encoding="utf-8",
        )
        mock_tool.chmod(mock_tool.stat().st_mode | stat.S_IXUSR)

        env = os.environ.copy()
        env["PATH"] = f"{fake_bin}:{env.get('PATH', '')}"

        out = self.tmp / "meshopt_ok_out"
        res = self.run_cli("--dry-run", "--out", str(out), str(compressed), env=env)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("EXT_meshopt_compression", res.stderr)
        self.assertTrue((out / "assets" / "tripo_unit_raw.glb").is_file())

        scene = json.loads((out / "studio_scene.json").read_text(encoding="utf-8"))
        u0 = next(n for n in scene["nodes"] if n["id"] == "u0")
        self.assertEqual(u0["shape"], {"kind": "model", "file": "assets/tripo_unit_raw.glb"})
        # Scale must be derived from the decompressed 2.0 m GLB (1.85 / 2.0 = 0.925), not the 1.0 m header.
        self.assertEqual(u0["scale"], [0.925, 0.925, 0.925])


if __name__ == "__main__":
    unittest.main()
