"""Unit tests for tools/anim-studio.sh using synthetic temporary GLB files."""
import json
import os
import shutil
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
    pos_min: list[float] | None = None,
    pos_max: list[float] | None = None,
    with_mesh: bool = True,
    extensions_required: list[str] | None = None,
    extensions_used: list[str] | None = None,
    nodes: list[dict] | None = None,
    scenes: list[dict] | None = None,
    scene: int | None = None,
    skins: list[dict] | None = None,
    extra_accessors: list[dict] | None = None,
    buffer_views: list[dict] | None = None,
    bin_data: bytes = b"",
) -> Path:
    """Write a minimal valid glTF 2.0 binary (.glb) file for header inspection tests."""
    gltf: dict = {"asset": {"version": "2.0"}}
    accessors: list[dict] = []
    if with_mesh:
        acc: dict = {"componentType": 5126, "count": 3, "type": "VEC3"}
        if pos_min is not None and pos_max is not None:
            acc["min"] = pos_min
            acc["max"] = pos_max
        elif height is not None:
            acc["min"] = [-0.5, 0.0, -0.25]
            acc["max"] = [0.5, height, 0.25]
        accessors.append(acc)
        gltf["meshes"] = [{"primitives": [{"attributes": {"POSITION": 0}}]}]
    if extra_accessors:
        accessors.extend(extra_accessors)
    if accessors:
        gltf["accessors"] = accessors
    if nodes is not None:
        gltf["nodes"] = nodes
    if scenes is not None:
        gltf["scenes"] = scenes
    if scene is not None:
        gltf["scene"] = scene
    if skins is not None:
        gltf["skins"] = skins
    if buffer_views is not None:
        gltf["bufferViews"] = buffer_views
    if bin_data:
        gltf["buffers"] = [{"byteLength": len(bin_data)}]
    if extensions_required:
        gltf["extensionsRequired"] = extensions_required
    if extensions_used:
        gltf["extensionsUsed"] = extensions_used

    json_bytes = json.dumps(gltf).encode("utf-8")
    pad = (4 - (len(json_bytes) % 4)) % 4
    json_bytes += b" " * pad

    bin_chunk = b""
    if bin_data:
        bpad = (4 - (len(bin_data) % 4)) % 4
        padded_bin = bin_data + b"\x00" * bpad
        bin_chunk = struct.pack("<II", len(padded_bin), 0x004E4942) + padded_bin

    total_len = 12 + 8 + len(json_bytes) + len(bin_chunk)
    header = struct.pack("<4sII", b"glTF", 2, total_len)
    chunk_hdr = struct.pack("<II", len(json_bytes), 0x4E4F534A)
    path.write_bytes(header + chunk_hdr + json_bytes + bin_chunk)
    return path


def identity_mat4_bytes() -> bytes:
    return struct.pack(
        "<16f",
        1.0, 0.0, 0.0, 0.0,
        0.0, 1.0, 0.0, 0.0,
        0.0, 0.0, 1.0, 0.0,
        0.0, 0.0, 0.0, 1.0,
    )


class AnimStudioTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def run_cli(
        self,
        *args: str,
        env: dict[str, str] | None = None,
        script: Path | None = None,
    ) -> subprocess.CompletedProcess:
        return subprocess.run(
            [str(script or SCRIPT), *args],
            capture_output=True,
            text=True,
            cwd=str(self.tmp),
            env=env,
            check=False,
        )

    def make_fake_engine(self) -> Path:
        engine = self.tmp / "fake_engine"
        for rel in (
            "tools",
            "core/src",
            "app/src",
            "web/src",
            "pack/src",
            "games/anim_sandbox/rules",
            "build",
        ):
            (engine / rel).mkdir(parents=True, exist_ok=True)
        dst_script = engine / "tools" / "anim-studio.sh"
        shutil.copy2(SCRIPT, dst_script)
        dst_script.chmod(dst_script.stat().st_mode | stat.S_IXUSR)
        shutil.copy2(BASE_SCENE, engine / "games" / "anim_sandbox" / "scene.json")
        (engine / "workspace.blood").write_text("// workspace\n", encoding="utf-8")
        (engine / "package.lock").write_text("{}\n", encoding="utf-8")
        (engine / "core/src/core.blood").write_text("// core\n", encoding="utf-8")
        (engine / "app/src/main.blood").write_text("// app\n", encoding="utf-8")
        (engine / "web/src/gpu.blood").write_text("// web\n", encoding="utf-8")
        (engine / "pack/src/main.blood").write_text("// pack\n", encoding="utf-8")
        (engine / "games/anim_sandbox/rules/play.blood").write_text("// play\n", encoding="utf-8")
        return engine

    def test_help_exits_zero_and_documents_options(self):
        res = self.run_cli("--help")
        self.assertEqual(res.returncode, 0, res.stderr)
        for flag in ("--web", "--native", "--rebuild", "--no-open", "--dry-run", "--scale", "--out", "-h, --help"):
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

    def test_finding7_node_scale_transform_changes_computed_scale(self):
        scaled = make_glb(
            self.tmp / "scaled.glb",
            height=1.0,
            nodes=[{"mesh": 0, "scale": [2.0, 2.0, 2.0]}],
            scenes=[{"nodes": [0]}],
            scene=0,
        )
        out = self.tmp / "scaled_out"
        res = self.run_cli("--dry-run", "--scale", "1.85", "--out", str(out), str(scaled))
        self.assertEqual(res.returncode, 0, res.stderr)
        scene = json.loads((out / "studio_scene.json").read_text(encoding="utf-8"))
        u0 = next(n for n in scene["nodes"] if n["id"] == "u0")
        self.assertEqual(u0["scale"], [0.925, 0.925, 0.925])

    def test_finding7_node_rotation_90x_computes_y_height_from_z(self):
        rotated = make_glb(
            self.tmp / "rotated.glb",
            pos_min=[-0.2, -0.2, -1.0],
            pos_max=[0.2, 0.2, 1.0],
            nodes=[{"mesh": 0, "rotation": [0.70710678, 0.0, 0.0, 0.70710678]}],
            scenes=[{"nodes": [0]}],
            scene=0,
        )
        out = self.tmp / "rotated_out"
        res = self.run_cli("--dry-run", "--scale", "1.85", "--out", str(out), str(rotated))
        self.assertEqual(res.returncode, 0, res.stderr)
        scene = json.loads((out / "studio_scene.json").read_text(encoding="utf-8"))
        u0 = next(n for n in scene["nodes"] if n["id"] == "u0")
        self.assertEqual(u0["scale"], [0.925, 0.925, 0.925])

    def test_finding7_skinned_mesh_with_ibm_and_scaled_armature_root(self):
        bin_data = identity_mat4_bytes()
        skinned = make_glb(
            self.tmp / "skinned.glb",
            height=1.0,
            nodes=[
                {"mesh": 0, "skin": 0},
                {"scale": [2.0, 2.0, 2.0], "children": [2]},
                {"name": "root_bone"},
            ],
            scenes=[{"nodes": [0, 1]}],
            scene=0,
            skins=[{"joints": [2], "inverseBindMatrices": 1}],
            extra_accessors=[
                {"bufferView": 0, "componentType": 5126, "count": 1, "type": "MAT4"},
            ],
            buffer_views=[{"buffer": 0, "byteOffset": 0, "byteLength": len(bin_data)}],
            bin_data=bin_data,
        )
        out = self.tmp / "skinned_out"
        res = self.run_cli("--dry-run", "--scale", "1.85", "--out", str(out), str(skinned))
        self.assertEqual(res.returncode, 0, res.stderr)
        scene = json.loads((out / "studio_scene.json").read_text(encoding="utf-8"))
        u0 = next(n for n in scene["nodes"] if n["id"] == "u0")
        self.assertEqual(u0["scale"], [0.925, 0.925, 0.925])

    def test_finding7_prefers_blood_inspect_bounds_when_available(self):
        engine = self.make_fake_engine()
        cli = engine / "build" / "blood-3d"
        cli.write_text(
            '#!/bin/bash\n'
            'echo \'{"bounds": {"min": [-0.5, 0.0, -0.5], "max": [0.5, 2.0, 0.5], "size": [1.0, 2.0, 1.0]}}\'\n',
            encoding="utf-8",
        )
        cli.chmod(cli.stat().st_mode | stat.S_IXUSR)

        hero = make_glb(self.tmp / "raw1m.glb", height=1.0)
        out = self.tmp / "inspect_out"
        res = self.run_cli(
            "--dry-run", "--scale", "1.85", "--out", str(out), str(hero),
            script=engine / "tools" / "anim-studio.sh",
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        scene = json.loads((out / "studio_scene.json").read_text(encoding="utf-8"))
        u0 = next(n for n in scene["nodes"] if n["id"] == "u0")
        self.assertEqual(u0["scale"], [0.925, 0.925, 0.925])

    def test_finding8_default_out_uses_private_xdg_cache_dir(self):
        xdg_cache = self.tmp / "xdg_cache"
        env = os.environ.copy()
        env["XDG_CACHE_HOME"] = str(xdg_cache)
        res = self.run_cli("--dry-run", env=env)
        self.assertEqual(res.returncode, 0, res.stderr)

        scene_line = next(line for line in res.stdout.splitlines() if line.startswith("Scene: "))
        scene_path = Path(scene_line.removeprefix("Scene: ").strip())
        out_dir = scene_path.parent

        self.assertTrue(out_dir.is_relative_to(xdg_cache / "blood-3d" / "anim-studio"))
        self.assertNotIn("/tmp/b3d-anim-studio-", str(out_dir))
        self.assertEqual(stat.S_IMODE(os.lstat(out_dir).st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(os.lstat(out_dir.parent).st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(os.lstat(out_dir.parent.parent).st_mode), 0o700)

    def test_finding8_rejects_symlink_out_dir(self):
        real_dir = self.tmp / "real_target"
        real_dir.mkdir()
        link_dir = self.tmp / "symlink_out"
        link_dir.symlink_to(real_dir)

        res = self.run_cli("--dry-run", "--out", str(link_dir))
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("symlink", res.stderr.lower())

    def test_finding8_does_not_overwrite_victim_via_scene_symlink(self):
        out = self.tmp / "safe_out"
        out.mkdir(mode=0o700)
        victim = self.tmp / "victim.txt"
        victim.write_text("KEEP_ME", encoding="utf-8")
        (out / "studio_scene.json").symlink_to(victim)

        res = self.run_cli("--dry-run", "--out", str(out))
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(victim.read_text(encoding="utf-8"), "KEEP_ME")
        self.assertFalse((out / "studio_scene.json").is_symlink())
        self.assertTrue((out / "studio_scene.json").is_file())

    def test_finding9_rejects_more_than_nine_mesh_glbs(self):
        glbs = [str(make_glb(self.tmp / f"m{i}.glb", height=1.85)) for i in range(10)]
        out = self.tmp / "ten_out"
        res = self.run_cli("--dry-run", "--out", str(out), *glbs)
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("9", res.stderr)
        self.assertIn("10", res.stderr)

    def test_finding9_allows_nine_mesh_glbs_plus_meshless_anim_glbs(self):
        glbs = [str(make_glb(self.tmp / f"m{i}.glb", height=1.85)) for i in range(9)]
        anims = [str(make_glb(self.tmp / f"anim{i}.glb", with_mesh=False)) for i in range(2)]
        out = self.tmp / "nine_plus_anim_out"
        res = self.run_cli("--dry-run", "--out", str(out), *glbs, *anims)
        self.assertEqual(res.returncode, 0, res.stderr)
        manifest = json.loads((out / "studio_manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(len(manifest), 9)

    def test_finding10_cache_invalidates_on_content_hash_even_with_older_mtime(self):
        dir_a = self.tmp / "a"
        dir_b = self.tmp / "b"
        dir_a.mkdir()
        dir_b.mkdir()
        src_a = make_glb(
            dir_a / "hero.glb",
            height=1.0,
            extensions_required=["EXT_meshopt_compression"],
        )
        src_b = make_glb(
            dir_b / "hero.glb",
            height=3.0,
            extensions_required=["EXT_meshopt_compression"],
        )
        # Ensure second file has an OLDER mtime than the first.
        os.utime(src_a, (2_000_000_000, 2_000_000_000))
        os.utime(src_b, (1_000_000_000, 1_000_000_000))

        raw_a = make_glb(self.tmp / "raw_a.glb", height=1.0)
        raw_b = make_glb(self.tmp / "raw_b.glb", height=2.0)
        call_log = self.tmp / "dequant_calls.txt"

        fake_bin = self.tmp / "fake_dequant_bin"
        fake_bin.mkdir()
        mock_tool = fake_bin / "gltf-transform"
        mock_tool.write_text(
            "#!/bin/bash\n"
            "set -euo pipefail\n"
            f"echo \"$2\" >> {str(call_log)!r}\n"
            f"if [[ \"$2\" == {str(src_a)!r} ]]; then cp {str(raw_a)!r} \"$3\"; "
            f"else cp {str(raw_b)!r} \"$3\"; fi\n",
            encoding="utf-8",
        )
        mock_tool.chmod(mock_tool.stat().st_mode | stat.S_IXUSR)

        env = os.environ.copy()
        env["PATH"] = f"{fake_bin}:{env.get('PATH', '')}"

        out = self.tmp / "cache_out"
        res1 = self.run_cli("--dry-run", "--out", str(out), str(src_a), env=env)
        self.assertEqual(res1.returncode, 0, res1.stderr)
        scene1 = json.loads((out / "studio_scene.json").read_text(encoding="utf-8"))
        u0_1 = next(n for n in scene1["nodes"] if n["id"] == "u0")
        self.assertEqual(u0_1["scale"], [1.85, 1.85, 1.85])

        res2 = self.run_cli("--dry-run", "--out", str(out), str(src_b), env=env)
        self.assertEqual(res2.returncode, 0, res2.stderr)
        scene2 = json.loads((out / "studio_scene.json").read_text(encoding="utf-8"))
        u0_2 = next(n for n in scene2["nodes"] if n["id"] == "u0")
        self.assertEqual(u0_2["scale"], [0.925, 0.925, 0.925])

        calls = call_log.read_text(encoding="utf-8").splitlines()
        self.assertEqual(calls, [str(src_a), str(src_b)])

        # Sidecar metadata must be present and non-symlink.
        sidecar = out / "assets" / ".hero_raw.glb.cache.json"
        self.assertTrue(sidecar.is_file())
        self.assertFalse(sidecar.is_symlink())

        # Re-running same src_b hits the cache.
        res3 = self.run_cli("--dry-run", "--out", str(out), str(src_b), env=env)
        self.assertEqual(res3.returncode, 0, res3.stderr)
        self.assertIn("Using cached decompressed GLB", res3.stderr)
        self.assertEqual(len(call_log.read_text(encoding="utf-8").splitlines()), 2)

    def test_finding11_native_freshness_and_rebuild_flag(self):
        engine = self.make_fake_engine()
        build_log = self.tmp / "native_build.log"
        build_sh = engine / "tools" / "build.sh"
        build_sh.write_text(
            "#!/bin/bash\n"
            "set -euo pipefail\n"
            f"echo rebuilt >> {str(build_log)!r}\n"
            "touch build/anim_sandbox\n"
            "chmod +x build/anim_sandbox\n",
            encoding="utf-8",
        )
        build_sh.chmod(build_sh.stat().st_mode | stat.S_IXUSR)

        artifact = engine / "build" / "anim_sandbox"
        artifact.write_text("#!/bin/bash\nexit 0\n", encoding="utf-8")
        artifact.chmod(artifact.stat().st_mode | stat.S_IXUSR)

        fake_bin = self.tmp / "fake_blood_bin"
        fake_bin.mkdir()
        stub_blood = fake_bin / "blood"
        stub_blood.write_text("#!/bin/bash\nexit 0\n", encoding="utf-8")
        stub_blood.chmod(stub_blood.stat().st_mode | stat.S_IXUSR)

        env = os.environ.copy()
        env.pop("BLOOD_ENV", None)
        env["PATH"] = f"{fake_bin}:{env.get('PATH', '')}"

        # Make artifact strictly newer than all sources -> no rebuild.
        for p in engine.rglob("*"):
            if p.is_file() and p != artifact:
                os.utime(p, (1_500_000_000, 1_500_000_000))
        os.utime(artifact, (1_600_000_000, 1_600_000_000))

        out = self.tmp / "native_out"
        res_fresh = self.run_cli(
            "--native", "--no-open", "--out", str(out),
            env=env, script=engine / "tools" / "anim-studio.sh",
        )
        self.assertEqual(res_fresh.returncode, 0, res_fresh.stderr)
        self.assertFalse(build_log.exists())

        # Touch play.blood newer than artifact -> rebuild triggers.
        play_blood = engine / "games" / "anim_sandbox" / "rules" / "play.blood"
        os.utime(play_blood, (1_700_000_000, 1_700_000_000))
        res_stale = self.run_cli(
            "--native", "--no-open", "--out", str(out),
            env=env, script=engine / "tools" / "anim-studio.sh",
        )
        self.assertEqual(res_stale.returncode, 0, res_stale.stderr)
        self.assertEqual(build_log.read_text(encoding="utf-8").splitlines(), ["rebuilt"])

        # With artifact newest again, --rebuild forces another rebuild.
        os.utime(artifact, (1_800_000_000, 1_800_000_000))
        res_force = self.run_cli(
            "--native", "--rebuild", "--no-open", "--out", str(out),
            env=env, script=engine / "tools" / "anim-studio.sh",
        )
        self.assertEqual(res_force.returncode, 0, res_force.stderr)
        self.assertEqual(len(build_log.read_text(encoding="utf-8").splitlines()), 2)

    def test_finding11_web_freshness_and_rebuild_flag(self):
        engine = self.make_fake_engine()
        blood_log = self.tmp / "web_blood.log"

        fake_bin = self.tmp / "fake_web_blood_bin"
        fake_bin.mkdir()
        stub_blood = fake_bin / "blood"
        stub_blood.write_text(
            "#!/bin/bash\n"
            "set -euo pipefail\n"
            f"echo \"$*\" >> {str(blood_log)!r}\n"
            "if [[ \"$1\" == build && \"$2\" == anim_sandbox_web ]]; then touch build/anim_sandbox.wasm; fi\n"
            "if [[ \"$1\" == build && \"$2\" == b3d_pack.main ]]; then touch build/b3d-pack && chmod +x build/b3d-pack; fi\n",
            encoding="utf-8",
        )
        stub_blood.chmod(stub_blood.stat().st_mode | stat.S_IXUSR)

        wasm = engine / "build" / "anim_sandbox.wasm"
        packer = engine / "build" / "b3d-pack"
        wasm.write_bytes(b"wasm")
        packer.write_text("#!/bin/bash\ntouch \"$(dirname \"$3\")/studio.html\"\n", encoding="utf-8")
        packer.chmod(packer.stat().st_mode | stat.S_IXUSR)

        for p in engine.rglob("*"):
            if p.is_file() and p not in (wasm, packer):
                os.utime(p, (1_500_000_000, 1_500_000_000))
        os.utime(wasm, (1_600_000_000, 1_600_000_000))
        os.utime(packer, (1_600_000_000, 1_600_000_000))

        env = os.environ.copy()
        env.pop("BLOOD_ENV", None)
        env["PATH"] = f"{fake_bin}:{env.get('PATH', '')}"

        out = self.tmp / "web_out"
        res_fresh = self.run_cli(
            "--web", "--no-open", "--out", str(out),
            env=env, script=engine / "tools" / "anim-studio.sh",
        )
        self.assertEqual(res_fresh.returncode, 0, res_fresh.stderr)
        self.assertFalse(blood_log.exists())

        # Editing games/anim_sandbox/rules/play.blood makes wasm stale, not b3d-pack.
        play_blood = engine / "games" / "anim_sandbox" / "rules" / "play.blood"
        os.utime(play_blood, (1_700_000_000, 1_700_000_000))
        res_stale = self.run_cli(
            "--web", "--no-open", "--out", str(out),
            env=env, script=engine / "tools" / "anim-studio.sh",
        )
        self.assertEqual(res_stale.returncode, 0, res_stale.stderr)
        lines = blood_log.read_text(encoding="utf-8").splitlines()
        self.assertTrue(any("anim_sandbox_web" in line for line in lines))
        self.assertFalse(any("b3d_pack.main" in line for line in lines))

        # --rebuild forces both wasm and b3d-pack.
        blood_log.unlink()
        os.utime(wasm, (1_800_000_000, 1_800_000_000))
        os.utime(packer, (1_800_000_000, 1_800_000_000))
        res_force = self.run_cli(
            "--web", "--rebuild", "--no-open", "--out", str(out),
            env=env, script=engine / "tools" / "anim-studio.sh",
        )
        self.assertEqual(res_force.returncode, 0, res_force.stderr)
        lines = blood_log.read_text(encoding="utf-8").splitlines()
        self.assertTrue(any("anim_sandbox_web" in line for line in lines))
        self.assertTrue(any("b3d_pack.main" in line for line in lines))


if __name__ == "__main__":
    unittest.main()
