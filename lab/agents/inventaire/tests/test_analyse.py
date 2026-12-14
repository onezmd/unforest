import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import analyse  # noqa: E402


class AnalyseTests(unittest.TestCase):
    def test_parse_answer_accepts_surrounding_text_and_rejects_missing_parts(self):
        body = {"report_markdown": "# Inventaire", "handoff": {"work_items": []}}
        self.assertEqual(analyse.parse_answer("voici :\n" + json.dumps(body) + "\nfin")["report_markdown"], "# Inventaire")
        with self.assertRaises(ValueError):
            analyse.parse_answer(json.dumps({"report_markdown": "x"}))
        with self.assertRaises(ValueError):
            analyse.parse_answer("pas de json")

    def test_work_items_must_cite_existing_findings(self):
        answer = {"report_markdown": "", "handoff": {"work_items": [
            {"id": "W1", "finding_ids": ["sysvol-copy-1"]},
            {"id": "W2", "finding_ids": ["sysvol-copy-1", "invented-9"]},
            {"id": "W3", "finding_ids": []},
            {"id": "W4"},
        ]}}
        rejected = analyse.check_grounding(answer, {"sysvol-copy-1"})
        self.assertEqual([w["id"] for w in answer["handoff"]["work_items"]], ["W1"])
        self.assertEqual([w["id"] for w in rejected], ["W2", "W3", "W4"])

    def test_compact_drops_bulky_fields(self):
        inventory = {"gpos": [{"id": "g", "rawXmlBase64": "QUJD"}],
                     "sysvol": [{"gpoId": "g", "files": [{"path": "a", "sha256": "x"}]}],
                     "dns": [{"name": "pme.lan", "records": [1, 2, 3]}]}
        data = analyse.compact(inventory)
        self.assertNotIn("rawXmlBase64", data["gpos"][0])
        self.assertEqual(data["sysvol"][0]["fileCount"], 1)
        self.assertEqual(data["dns"][0]["recordCount"], 3)
        self.assertIn("rawXmlBase64", inventory["gpos"][0])  # input untouched

    def test_claude_runs_without_tools_or_user_settings(self):
        source = (Path(analyse.__file__).parent.parent / "common" / "llm.py").read_text(encoding="utf-8")
        self.assertIn('"--tools", ""', source)
        self.assertIn('"--setting-sources", ""', source)
        self.assertIn("--system-prompt", source)


if __name__ == "__main__":
    unittest.main()
