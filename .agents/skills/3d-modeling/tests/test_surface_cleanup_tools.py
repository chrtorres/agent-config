"""Tests for the surface-cleanup operators, capped runner and studio viewer asset.

    python3 -m unittest discover -s <skill-dir>/tests -p test_surface_cleanup_tools.py -v

The Blender end-to-end test runs only when `blender` is on PATH; it is run
under a 4 GB cap through run_capped.py when systemd-run is available.
"""
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
SCRIPTS = SKILL / "scripts"
VIEWER = SKILL / "assets" / "studio-graphics-viewer"


def load_run_capped():
    spec = importlib.util.spec_from_file_location("run_capped", SCRIPTS / "run_capped.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class RunCappedCommand(unittest.TestCase):
    def setUp(self):
        self.rc = load_run_capped()

    def test_caps_memory_and_swap(self):
        cmd = self.rc.build_command(["blender", "-b"], memory="6G", swap="512M")
        self.assertIn("MemoryMax=6G", cmd)
        self.assertIn("MemorySwapMax=512M", cmd)
        self.assertEqual(cmd[:2], ["systemd-run", "--user"])

    def test_paths_become_absolute(self):
        with tempfile.TemporaryDirectory() as tmp:
            cmd = self.rc.build_command(["blender", "-b", "--python", "build.py"], workdir=tmp, log="logs/b.log")
            work = [c for c in cmd if c.startswith("WorkingDirectory=")][0].split("=", 1)[1]
            self.assertTrue(Path(work).is_absolute())
            self.assertTrue(Path(cmd[-1]).is_absolute() and cmd[-1].endswith("build.py"))
            self.assertTrue(any(c.startswith("StandardOutput=append:/") for c in cmd))

    def test_wait_and_unit_are_optional(self):
        plain = self.rc.build_command(["true"])
        self.assertNotIn("--wait", plain)
        named = self.rc.build_command(["true"], unit="job-1", wait=True)
        self.assertIn("--wait", named)
        self.assertEqual(named[named.index("--unit") + 1], "job-1")

    def test_dry_run_prints_json(self):
        out = subprocess.run([sys.executable, str(SCRIPTS / "run_capped.py"), "--dry-run", "--", "echo", "hi"],
                             capture_output=True, text=True, check=True).stdout
        self.assertEqual(json.loads(out)[-2:], ["echo", "hi"])


class StudioViewerAsset(unittest.TestCase):
    def test_controls_and_state_contract(self):
        html = (VIEWER / "index.html").read_text()
        for ident in ("surface", "detail", "shadows", "exposure", "light", "clip", "play", "morph", "links", "status", "title"):
            self.assertIn(f'id="{ident}"', html)
        js = (VIEWER / "viewer.js").read_text()
        for key in ("maps:", "clips:", "probe:", "toneMapping:", "environment:", "morph:"):
            self.assertIn(key, js)
        self.assertIn('"three":"./vendor/build/three.module.js"', html)
        self.assertTrue((VIEWER / "vendor" / "LICENSE").exists())

    def test_no_project_specific_values(self):
        text = "\n".join((VIEWER / name).read_text() for name in ("index.html", "viewer.js", "metadata.example.json"))
        text += (SCRIPTS / "check_studio_viewer.mjs").read_text()
        for pattern in (r"/home/[a-z]", r"/Users/[A-Za-z]", r"version-\d{3}/review/model", r"[A-Za-z]+Spring\.[LR]\b"):
            self.assertIsNone(re.search(pattern, text), pattern)

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_scripts_parse(self):
        with tempfile.TemporaryDirectory() as tmp:
            for path in (VIEWER / "viewer.js", SCRIPTS / "check_studio_viewer.mjs"):
                copy = Path(tmp, path.stem + ".mjs")       # both are ES modules
                copy.write_text(path.read_text())
                subprocess.run(["node", "--check", str(copy)], check=True)


@unittest.skipUnless(shutil.which("blender"), "Blender not on PATH")
class SurfaceCleanupDemo(unittest.TestCase):
    def test_synthetic_repairs_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            job = ["blender", "-b", "--python-exit-code", "1", "--python", str(SCRIPTS / "surface_cleanup_demo.py"), "--", tmp]
            if shutil.which("systemd-run"):
                job = [sys.executable, str(SCRIPTS / "run_capped.py"), "--memory", "4G", "--wait", "--workdir", tmp,
                       "--log", str(Path(tmp, "demo.log")), "--"] + job
            subprocess.run(job, capture_output=True, text=True, timeout=600)
            report = json.loads(Path(tmp, "report.json").read_text())
            failed = [name for name, ok in report["checks"].items() if not ok]
            self.assertEqual(failed, [], report)
            self.assertEqual(report["open_edges_after_weld"], 0)
            for name in ("one-sided ridge found and cut by at least 70 % by mirroring", "column width restored within 1.5 mm",
                         "feature push reaches its amount at the centre"):
                self.assertIn(name, report["checks"])


    def test_profile_reshapers_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            job = ["blender", "-b", "--python-exit-code", "1", "--python", str(SCRIPTS / "profile_reshape_demo.py"), "--", tmp]
            if shutil.which("systemd-run"):
                job = [sys.executable, str(SCRIPTS / "run_capped.py"), "--memory", "4G", "--wait", "--workdir", tmp,
                       "--log", str(Path(tmp, "demo.log")), "--"] + job
            subprocess.run(job, capture_output=True, text=True, timeout=600)
            report = json.loads(Path(tmp, "report.json").read_text())
            failed = [name for name, ok in report["checks"].items() if not ok]
            self.assertEqual(failed, [], report)
            self.assertEqual(len(report["checks"]), 11)
            self.assertLess(report["shelf_steepest_deg_after"], report["shelf_steepest_deg_before"])


if __name__ == "__main__":
    unittest.main()
