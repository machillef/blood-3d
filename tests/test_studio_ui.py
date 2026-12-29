"""Deterministic verification tests for the Blood Studio 3-pane UI (Lane S4)."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UI_DIR = ROOT / "studio" / "ui"
FFI_BLOOD = ROOT / "web" / "src" / "ffi.blood"

REQUIRED_FILES = [
    UI_DIR / "index.html",
    UI_DIR / "studio.css",
    UI_DIR / "studio-host.js",
    UI_DIR / "studio-f3d.js",
    UI_DIR / "studio.js",
]

NODE = shutil.which("node")


def extract_ffi_imports() -> list[str]:
    text = FFI_BLOOD.read_text(encoding="utf-8")
    return sorted(set(re.findall(r'=\s*"((?:gl|page|audio)_[a-zA-Z0-9_]+)"', text)))


class StudioUiTests(unittest.TestCase):
    def test_required_files_exist_and_are_offline_hygienic(self):
        banned_urls = [
            "https://cdn",
            "http://cdn",
            "unpkg.com",
            "fonts.googleapis",
            "fonts.gstatic",
            "jsdelivr",
            "cdnjs",
        ]
        banned_terms = [
            re.compile(r"\bthree\.js\b", re.IGNORECASE),
            re.compile(r"backdrop-filter", re.IGNORECASE),
            re.compile(r"\bFSR\b"),
            re.compile(r"slide\s+mm/m", re.IGNORECASE),
            re.compile(r"\bL0-L3\b"),
            re.compile(r"\bFPS\b"),
            re.compile(r"/home/"),
            re.compile(r"192\.168\."),
        ]

        for path in REQUIRED_FILES:
            self.assertTrue(path.is_file(), f"Missing required UI file: {path}")
            content = path.read_text(encoding="utf-8")
            self.assertGreater(len(content.strip()), 0, f"Empty UI file: {path}")
            low = content.lower()
            for needle in banned_urls:
                self.assertNotIn(needle, low, f"External CDN URL '{needle}' found in {path.name}")
            for pat in banned_terms:
                self.assertIsNone(pat.search(content), f"Banned pattern {pat.pattern!r} found in {path.name}")

    def test_css_design_tokens_and_font_scale(self):
        css = (UI_DIR / "studio.css").read_text(encoding="utf-8")
        expected_tokens = [
            "--bg-app: #0b0c0e",
            "--bg-viewport: #26282b",
            "--bg-left: #15161a",
            "--bg-right: #1a1b20",
            "--bg-control: #24262c",
            "--line: #2b2e35",
            "--line-strong: #3b3f48",
            "--text-1: #f1f2f4",
            "--text-2: #b9bec8",
            "--text-3: #858b96",
            "--text-4: #5f6570",
            "--accent: #5e6ad2",
            "100dvh",
            "tabular-nums",
        ]
        for token in expected_tokens:
            self.assertIn(token, css, f"Missing CSS token/rule: {token}")

        sizes = set(re.findall(r"font-size:\s*(\d+px)", css))
        self.assertTrue(sizes.issubset({"11px", "12px", "13px", "15px"}), f"Unexpected font sizes: {sizes}")

    def test_html_contains_required_controls_and_zero_external_refs(self):
        html = (UI_DIR / "index.html").read_text(encoding="utf-8")
        self.assertNotRegex(html, re.compile(r'https?://', re.IGNORECASE))
        required_ids = [
            "gl",
            "view-seg",
            "check-seg",
            "btn-scale-ref",
            "btn-backdrop",
            "btn-reset-view",
            "asset-search",
            "project-filter",
            "category-filter",
            "tag-filter",
            "rig-filters",
            "asset-grid",
            "btn-play-pause",
            "renderer",
            "timeline",
            "previous-frame",
            "next-frame",
            "decision",
            "humanoid-motion-list",
            "motion-seg",
            "btn-hit",
            "slider-speed",
            "posture-seg",
            "slider-arm-space",
            "slider-arm-swing",
            "btn-save-a",
            "btn-save-b",
            "compare-seg",
            "director-note",
            "btn-copy-recipe",
            "split-left",
            "split-right",
            "btn-folders",
            "btn-refresh",
            "folder-panel",
            "folder-path-input",
            "btn-add-folder",
            "btn-browse-folder",
            "shortcut-bar",
        ]
        for dom_id in required_ids:
            self.assertIn(f'id="{dom_id}"', html, f"Missing element id={dom_id!r} in index.html")

    def test_perf_optimizations_and_dead_code_removal(self):
        css = (UI_DIR / "studio.css").read_text(encoding="utf-8")
        host_src = (UI_DIR / "studio-host.js").read_text(encoding="utf-8")
        studio_src = (UI_DIR / "studio.js").read_text(encoding="utf-8")

        self.assertIn("content-visibility: auto", css)
        self.assertIn("transform-origin: left center", css)
        self.assertIn("prefers-reduced-motion: reduce", css)
        self.assertIn("compileStreaming", host_src)
        self.assertNotIn("reloadAssetWithClip", studio_src)
        self.assertIn("MAX_GLB_CACHE = 16", studio_src)
        self.assertIn("TEXT_ENCODER", studio_src)
        self.assertIn("assetFetchInFlight", studio_src)
        for hook in ("getFolders", "refreshCatalog", "addFolder", "removeFolder", "getCacheStats"):
            self.assertIn(f"{hook}:", studio_src)

    def test_all_ffi_imports_implemented_in_studio_host(self):
        imports = extract_ffi_imports()
        self.assertGreater(len(imports), 40, "Expected full set of gl_*/page_*/audio_* imports from ffi.blood")
        host_src = (UI_DIR / "studio-host.js").read_text(encoding="utf-8")

        missing = []
        for sym in imports:
            if not re.search(rf"\b{re.escape(sym)}\s*[:(]", host_src):
                missing.append(sym)
        self.assertEqual(missing, [], f"Missing FFI implementations in studio-host.js: {missing}")

        for export_name in ("createStudioHost", "buildSceneJson", "computeAssetScale"):
            self.assertIn(f"export function {export_name}", host_src)

    @unittest.skipUnless(NODE is not None, "node is required for ES module syntax checks")
    def test_node_es_module_syntax(self):
        for js_name in ("studio-host.js", "studio.js", "studio-f3d.js"):
            js_path = UI_DIR / js_name
            res = subprocess.run(
                [NODE, "--check", str(js_path)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, f"node --check failed for {js_name}: {res.stderr}")

    @unittest.skipUnless(NODE is not None, "node is required for recipe formatter unit tests")
    def test_format_agent_recipe_schema_and_variants(self):
        studio_url = (UI_DIR / "studio.js").as_uri()
        host_url = (UI_DIR / "studio-host.js").as_uri()
        script = f"""
import assert from "node:assert/strict";
import {{ formatAgentRecipe, glbFacts }} from {json.dumps(studio_url)};
import {{ buildSceneJson, computeAssetScale }} from {json.dumps(host_url)};

const extractJson = (md) => {{
  const m = md.match(/```json\\n([\\s\\S]+?)\\n```/);
  assert.ok(m, "Expected fenced json block");
  return JSON.parse(m[1]);
}};

// 1. Humanoid with note
const hAsset = {{ id: "vault:guard", name: "Guard", project: "Iron", rig: "humanoid", height_m: 1.9, clips: [] }};
const hState = {{ walk_idx: 2, speed: 1.25, motion: 1, arm_posture: 3, arm_space: -0.15, arm_swing: 85, view: 1, check: 1, note: "arms tighter" }};
const hMd = formatAgentRecipe(hState, hAsset);
const hJson = extractJson(hMd);
assert.equal(hJson.schema, "blood3d.studio_recipe.v1");
assert.equal(hJson.asset.id, "vault:guard");
assert.equal(hJson.asset.rig, "humanoid");
assert.equal(hJson.walk, "heroic");
assert.equal(hJson.speed, 1.25);
assert.equal(hJson.motion, "track");
assert.deepEqual(hJson.arms, {{ posture: "guard", space: -0.15, swing: 0.85 }});
assert.equal(hJson.view, "in_game_iso");
assert.equal(hJson.check, "values");
assert.equal(hJson.note, "arms tighter");
assert.ok(hMd.includes("Update character look/animation for Guard"));
assert.ok(hMd.includes("- Note: arms tighter"));

// 2. Custom rig (arms must be null)
const cAsset = {{ id: "vault:hound", name: "Hound", project: "Wild", rig: "custom", height_m: 0.9, clips: ["trot", "howl"] }};
const cState = {{ walk_idx: 0, native_clip: "howl", speed: 1.0, motion: 0, arm_posture: 1, arm_space: 0.2, arm_swing: 120, view: 0, check: 2, note: "" }};
const cMd = formatAgentRecipe(cState, cAsset);
const cJson = extractJson(cMd);
assert.equal(cJson.schema, "blood3d.studio_recipe.v1");
assert.equal(cJson.walk, "howl");
assert.equal(cJson.arms, null);
assert.equal(cJson.check, "silhouette");
assert.ok(!cMd.includes("- Arms:"));
assert.ok(!cMd.includes("- Note:"));

// 3. Static mesh (arms and motion null)
const sAsset = {{ id: "vault:crate", name: "Crate", project: "Props", rig: "static", height_m: 1.0, clips: [] }};
const sMd = formatAgentRecipe({{ speed: 1.0, view: 3, check: 0, note: "" }}, sAsset);
const sJson = extractJson(sMd);
assert.equal(sJson.schema, "blood3d.studio_recipe.v1");
assert.equal(sJson.walk, null);
assert.equal(sJson.motion, null);
assert.equal(sJson.arms, null);
assert.equal(sJson.view, "front");
assert.ok(sMd.includes("Static mesh"));

// Export metadata is not evidence of modeling, animation or execution method.
const metadata = new TextEncoder().encode(JSON.stringify({{
  asset: {{generator:"Blender exporter", extras:{{bloodStudio:{{animation:"Hand keyed"}}}}}}
}}));
const bytes = new Uint8Array(metadata.length + 20);
new DataView(bytes.buffer).setUint32(12, metadata.length, true);
bytes.set(metadata, 20);
const facts = glbFacts(bytes);
assert.deepEqual(facts.provenance, {{modeling:"Unknown", animation:"Hand keyed", execution:"Unknown", exporter:"Blender exporter"}});
const rigid = extractJson(formatAgentRecipe(
  {{native_clip:"Spin", native_index:0, renderer:"F3D", decision:"Keep", note:"Test"}},
  {{...facts, name:"Rotor", rig:"rigid", clips:["Spin"], filename:"rotor.glb"}},
  {{time:0.25, duration:1, paused:true, loop:false, walk:"Spin"}}
));
assert.equal(rigid.walk,"Spin");
assert.equal(rigid.motion,null);
assert.equal(rigid.asset.filename,"rotor.glb");
assert.equal(rigid.renderer,"F3D");
assert.equal(rigid.decision,"Keep");
assert.equal(rigid.animation.time,0.25);
assert.equal(rigid.animation.source,"embedded");

// 4. Scene builder + auto scale sanity
const builtinScene = buildSceneJson({{ id: "builtin:heavy", name: "Heavy" }});
assert.equal(builtinScene.blood3d, 1);
assert.equal(builtinScene.nodes[0].id, "actor");
assert.equal(builtinScene.nodes[0].shape.kind, "biped");
assert.equal(builtinScene.environment.zenith, "#767676");

const glbScene = buildSceneJson({{ id: "u:tiny", name: "Tiny", rig: "static", max_dim: 0.05 }});
assert.equal(glbScene.nodes[0].id, "actor");
assert.equal(glbScene.nodes[0].shape.kind, "model");
assert.equal(glbScene.nodes[0].shape.file, "asset.glb");
assert.deepEqual(glbScene.nodes[0].scale, [20.0, 20.0, 20.0]);
assert.equal(computeAssetScale({{ rig: "humanoid", height_m: 3.7 }}), 0.5);
console.log("OK");
"""
        res = subprocess.run(
            [NODE, "--input-type=module", "-e", script],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res.returncode, 0, f"Recipe test failed:\nSTDOUT: {res.stdout}\nSTDERR: {res.stderr}")
        self.assertIn("OK", res.stdout)


if __name__ == "__main__":
    unittest.main()
