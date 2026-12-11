"""Static checks for the print-cost-ab asset, plus its parser and arithmetic run under Node when available.
The 18 browser checks need Chrome and the asset's requirements.txt; run assets/print-cost-ab/reproduce.sh for those."""
import json, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

ASSET = Path(__file__).resolve().parents[1] / "assets" / "print-cost-ab"


class PrintCostAsset(unittest.TestCase):
    def test_python_compiles(self):
        for f in list((ASSET / "tools").glob("*.py")) + list((ASSET / "fixture").glob("*.py")) + list((ASSET / "tests").glob("*.py")):
            compile(f.read_text(encoding="utf-8"), str(f), "exec")

    def test_reproduce_script_syntax(self):
        r = subprocess.run(["bash", "-n", str(ASSET / "reproduce.sh")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_no_network_or_upload(self):
        for f in (ASSET / "app").iterdir():
            text = f.read_text(encoding="utf-8")
            for bad in ("https://", "http://", "fetch(", "XMLHttpRequest", "sendBeacon"):
                self.assertNotIn(bad, text, f"{f.name} contains {bad}")

    @unittest.skipUnless(shutil.which("node"), "node not on PATH")
    def test_parser_and_costs_on_fixture(self):
        d = Path(tempfile.mkdtemp(prefix="cost-fixture-"))
        subprocess.run([sys.executable, str(ASSET / "fixture" / "make_fixture.py"), str(d)], check=True, capture_output=True)
        js = f"""
import {{ parseGcode, costOf, parseDuration, formatDuration }} from {json.dumps((ASSET / 'app' / 'gcode.js').as_uri())};
import {{ readFileSync }} from 'node:fs';
const r = (n) => parseGcode(readFileSync({json.dumps(str(d))} + '/' + n, 'utf8'));
const a = r('part-a__smooth.gcode'), b = r('part-a__bridge-slow.gcode'), big = r('bracket__gyroid.gcode'), o = r('orca-style.gcode'), bad = r('not-gcode.gcode');
const c = costOf(b, {{priceKg: 20, watts: 120, priceKwh: 0.15, buffer: 12}});
console.log(JSON.stringify({{a: [a.timeS, a.grams, a.settings.bridge_speed, a.slicer], b: [b.timeS, b.grams, b.settings.bridge_speed, b.settings.thick_bridges],
  big: big.timeS, orca: [o.timeS, o.grams, o.settings.sparse_infill_pattern], bad: [bad.ok, bad.error], marker: 'prusaslicer_config' in a.settings,
  cost: [c.bufferedS, c.material, c.energy], fmt: [formatDuration(4754), formatDuration(65)], nan: Number.isNaN(parseDuration('soon'))}}));
"""
        p = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        v = json.loads(p.stdout)
        self.assertEqual(v["a"], [4593, 10.29, "25", "PrusaSlicer"])
        self.assertEqual(v["b"], [4754, 10.15, "10", "0"])
        self.assertEqual(v["big"], 2 * 86400 + 3600 + 300)
        self.assertEqual(v["orca"], [2530, 7.25, "gyroid"])
        self.assertEqual(v["bad"][0], False)
        self.assertIn("no slicer time", v["bad"][1])
        self.assertFalse(v["marker"])
        self.assertAlmostEqual(v["cost"][0], 4754 * 1.12)
        self.assertAlmostEqual(v["cost"][1], 10.15 / 1000 * 20)
        self.assertAlmostEqual(v["cost"][2], 120 * 4754 * 1.12 / 3600 / 1000 * 0.15)
        self.assertEqual(v["fmt"], ["1h 19m", "1m 05s"])
        self.assertTrue(v["nan"])


if __name__ == "__main__":
    unittest.main()
