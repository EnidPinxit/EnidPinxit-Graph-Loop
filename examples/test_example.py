"""End-to-end example, alternate valid forms and invalid reports."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from verify_report import verify


class ExampleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name) / "example with spaces"
        here = Path(__file__).resolve().parent
        cls.controller = here.parent / "skills/graph-loop/scripts/loop_state.py"
        subprocess.run([sys.executable, "-B", str(here / "paired_comparison.py"),
                        "--workspace", str(cls.root)], check=True, capture_output=True)
        cls.report = (cls.root / "report.md").read_text(encoding="utf-8")

    def view(self, kind):
        return json.loads(subprocess.check_output([sys.executable, "-B", str(self.controller), kind,
                                                  str(self.root / "state.json")]))

    def trial(self, body):
        path = self.root / "candidate.md"
        path.write_text(body, encoding="utf-8")
        return verify(self.root / "scores.csv", path)

    def test_negative_finding_preserved(self):
        audit = self.view("audit")
        self.assertEqual(audit["next_action_kind"], "finished")
        self.assertEqual(len(audit["checks"]), 7)
        self.assertEqual(audit["probes"][0]["comparison"]["differs_from"], ["improvement"])
        self.assertEqual(self.view("lesson")["kind"], "candidate-only")

    def test_valid_reformat(self):
        title, *lines = self.report.replace("-1.00", "-1").splitlines()
        self.assertEqual(self.trial("\n".join([title, *reversed(lines)]))["mean"], "-1")

    def test_all_claims_checked(self):
        for line in self.report.splitlines():
            if ":" in line:
                field = line.split(":")[0]
                with self.subTest(field=field), self.assertRaises(ValueError):
                    self.trial(self.report.replace(line, field + ": 99"))

    def test_six_wins_with_right_mean_rejected(self):
        with self.assertRaises(ValueError):
            self.trial(self.report.replace("Wins: 0", "Wins: 6"))

    def test_ambiguous_or_missing_fields(self):
        for body in (self.report + "Mean: 1\n", self.report.replace("Wins: 0", ""),
                     self.report + "This always works."):
            with self.assertRaises(ValueError):
                self.trial(body)


if __name__ == "__main__":
    unittest.main()
