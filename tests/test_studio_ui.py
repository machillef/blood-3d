"""Deterministic verification tests for the Blood Studio 3-pane UI (Lane S4)."""
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UI_DIR = ROOT / "studio" / "ui"

REQUIRED_FILES = [
    UI_DIR / "index.html",
    UI_DIR / "studio.css",
    ROOT / "web" / "host" / "gl.js",
    UI_DIR / "studio-f3d.js",
    UI_DIR / "studio.js",
]

NODE = shutil.which("node")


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

    def test_page_loads_shared_bindings_first(self):
        html = (UI_DIR / "index.html").read_text(encoding="utf-8")
        self.assertLess(html.index('src="./gl.js"'), html.index('src="./studio.js"'))
        self.assertIn("compileStreaming", (UI_DIR / "studio.js").read_text(encoding="utf-8"))

    def test_css_keeps_scrolling_cheap(self):
        css = (UI_DIR / "studio.css").read_text(encoding="utf-8")
        self.assertIn("content-visibility: auto", css)
        self.assertIn("transform-origin: left center", css)
        self.assertIn("prefers-reduced-motion: reduce", css)

    def test_every_page_import_is_implemented(self):
        blood = (ROOT / "games" / "studio" / "web" / "browser.blood").read_text(encoding="utf-8")
        names = re.findall(r'=\s*"(dom_[a-z0-9_]+)"', blood)
        self.assertGreater(len(names), 10)
        js = (UI_DIR / "studio.js").read_text(encoding="utf-8")
        self.assertEqual([n for n in names if not re.search(rf"\b{n}\s*[:(]", js)], [])

    def test_every_control_the_controller_names_exists(self):
        html = (UI_DIR / "index.html").read_text(encoding="utf-8")
        desk = (ROOT / "games" / "studio" / "rules" / "desk.blood").read_text(encoding="utf-8")
        ids = set(re.findall(r'"#([a-z][a-z0-9-]*)[" ]', desk))
        self.assertGreater(len(ids), 50)
        self.assertEqual([i for i in sorted(ids) if f'id="{i}"' not in html], [])

    @unittest.skipUnless(NODE is not None, "node is required for ES module syntax checks")
    def test_node_es_module_syntax(self):
        for js_path in [p for p in REQUIRED_FILES if p.suffix == ".js"]:
            res = subprocess.run(
                [NODE, "--check", str(js_path)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, f"node --check failed for {js_path.name}: {res.stderr}")


if __name__ == "__main__":
    unittest.main()
