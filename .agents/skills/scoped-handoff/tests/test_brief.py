"""Round trip on a synthetic plan, then one injected fault per guarantee."""
import json, subprocess, sys, tempfile, unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1] / "scripts" / "brief.py"
PLAN = """# Plan
Background that only the planner needs.

## Rules
1. Never use the shared port.
2. Heavy renders run under the
   memory cap.

## Package A
- Add the journal panel.
- **Done when:** the old save still loads.

## Package B
- Unrelated work.
"""


def run(*args):
    return subprocess.run([sys.executable, str(TOOL), *args], capture_output=True, text=True)


class BriefProof(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.plan = self.d / "plan.md"
        self.plan.write_text(PLAN)
        self.ledger, self.brief = self.d / "ledger.json", self.d / "brief.md"
        (self.d / "header.md").write_text("# A\nBuild the journal. Reply COMPLETE or INCOMPLETE.\n")
        r = run("draft", "--package", "A", "--section", f"{self.plan}:4-7",
                "--section", f"{self.plan}:9-11", "--ledger", str(self.ledger))
        self.assertEqual(r.returncode, 0, r.stderr)
        led = self.load()
        self.assertEqual(len(led["items"]), 4)
        led["items"][1].update(scope="out", reason="no rendering in this package")
        self.save(led)
        self.assemble()

    def load(self):
        return json.loads(self.ledger.read_text())

    def save(self, led):
        self.ledger.write_text(json.dumps(led))

    def assemble(self):
        r = run("assemble", "--ledger", str(self.ledger), "--header", str(self.d / "header.md"),
                "--brief", str(self.brief))
        self.assertEqual(r.returncode, 0, r.stderr)

    def check(self):
        return run("check", "--ledger", str(self.ledger), "--brief", str(self.brief))

    def test_clean_brief_is_proven(self):
        r = self.check()
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("PROVEN", r.stdout)
        self.assertNotIn("memory cap", self.brief.read_text())

    def test_reworded_requirement_fails(self):
        self.brief.write_text(self.brief.read_text().replace("old save still loads", "saves work"))
        r = self.check()
        self.assertEqual(r.returncode, 1)
        self.assertIn("exact text is not in the brief", r.stdout)

    def test_dropped_source_line_fails(self):
        led = self.load()
        del led["items"][0]
        self.save(led)
        self.assemble()
        r = self.check()
        self.assertEqual(r.returncode, 1)
        self.assertIn("owned by no item", r.stdout)

    def test_out_of_scope_needs_reason(self):
        led = self.load()
        led["items"][1]["reason"] = ""
        self.save(led)
        self.assertIn("without a reason", self.check().stdout)

    def test_ledger_text_must_be_verbatim(self):
        led = self.load()
        led["items"][2]["text"] = "Add a journal."
        self.save(led)
        self.assemble()
        self.assertIn("not verbatim in any source", self.check().stdout)

    def test_brief_must_not_send_agent_to_source(self):
        self.brief.write_text(self.brief.read_text() + "\nSee plan.md for more.\n")
        self.assertIn("names source file", self.check().stdout)

    def test_hard_line_break_ends_an_item(self):
        """Findings files put one finding per line with two trailing spaces."""
        findings = self.d / "findings.md"
        findings.write_text("# Findings\n1. First defect.  \nsecond line of nothing\n2. Second defect.\n")
        ledger = self.d / "findings-ledger.json"
        r = run("draft", "--package", "X", "--section", f"{findings}:2-4", "--ledger", str(ledger))
        self.assertEqual(r.returncode, 0, r.stderr)
        texts = [i["text"] for i in json.loads(ledger.read_text())["items"]]
        self.assertEqual(texts, ["First defect.", "second line of nothing", "Second defect."])


if __name__ == "__main__":
    unittest.main()
