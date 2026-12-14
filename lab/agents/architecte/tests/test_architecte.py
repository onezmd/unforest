import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import architecte  # noqa: E402

WORK = {"W1": {}, "W2": {}, "W3": {}}
GOOD = {
    "resume": "r",
    "plan_markdown": "# Plan",
    "services": [
        {"id": "ad", "hote": "dc02", "ip": "10.50.0.20", "ram_mb": 256, "nouveau": False},
        {"id": "fichiers", "hote": "fs01", "ip": "10.50.0.30", "ram_mb": 256, "nouveau": True},
        {"id": "nextcloud", "hote": "nc01", "ip": "10.50.0.40", "ram_mb": 768, "nouveau": True},
    ],
    "reseau": {"segments": [], "regles_parefeu": []},
    "etapes": [
        {"id": "E1", "agent": "retour-arriere", "work_items": [], "depend_de": [], "outils": ["virsh"],
         "verification": "snapshot listé", "retour_arriere": "aucun"},
        {"id": "E2", "agent": "migrateur", "work_items": ["W1"], "depend_de": ["E1"], "outils": ["samba-tool"],
         "verification": "showrepl ok", "retour_arriere": "revert E1"},
        {"id": "E3", "agent": "construction", "work_items": ["W2"], "depend_de": ["E2"], "outils": ["podman"],
         "verification": "smbclient ok", "retour_arriere": "podman rm"},
    ],
    "reportes": [{"work_item": "W3", "raison": "décision client"}],
    "decisions_humaines": [],
}


class GuardTests(unittest.TestCase):
    def errors(self, mutate):
        plan = copy.deepcopy(GOOD)
        mutate(plan)
        return architecte.check_plan(plan, WORK)

    def test_good_plan_passes_with_topological_order_and_ram(self):
        plan = copy.deepcopy(GOOD)
        self.assertEqual(architecte.check_plan(plan, WORK), [])
        self.assertEqual(plan["_ordre"], ["E1", "E2", "E3"])
        self.assertEqual(plan["_ram_nouveaux_mb"], 1024)

    def test_uncovered_work_item(self):
        self.assertIn("non couvertes", " ".join(self.errors(lambda p: p.update(reportes=[]))))

    def test_deferral_needs_a_reason(self):
        self.assertIn("W3", " ".join(self.errors(lambda p: p["reportes"][0].update(raison=" "))))

    def test_cycle_and_unknown_dependency(self):
        errs = " ".join(self.errors(lambda p: p["etapes"][0].update(depend_de=["E3"])))
        self.assertIn("circulaires", errs)
        self.assertIn("n'existe pas", " ".join(self.errors(lambda p: p["etapes"][1].update(depend_de=["E9"]))))

    def test_step_needs_verification_rollback_tools_and_known_agent(self):
        self.assertIn("'verification' vide", " ".join(self.errors(lambda p: p["etapes"][1].update(verification=""))))
        self.assertIn("'retour_arriere' vide", " ".join(self.errors(lambda p: p["etapes"][1].update(retour_arriere=""))))
        self.assertIn("aucun outil", " ".join(self.errors(lambda p: p["etapes"][1].update(outils=[]))))
        self.assertIn("agent inconnu", " ".join(self.errors(lambda p: p["etapes"][1].update(agent="claude"))))

    def test_invented_work_item(self):
        self.assertIn("pas dans la passation", " ".join(self.errors(lambda p: p["etapes"][1].update(work_items=["W9"]))))

    def test_ip_rules(self):
        self.assertIn("réservée", " ".join(self.errors(lambda p: p["services"][1].update(ip="10.50.0.10"))))
        self.assertIn("hors de", " ".join(self.errors(lambda p: p["services"][1].update(ip="192.168.1.5"))))
        self.assertIn("invalide", " ".join(self.errors(lambda p: p["services"][1].update(ip="10.50.0.999"))))
        self.assertIn("déjà utilisée", " ".join(self.errors(lambda p: p["services"][2].update(ip="10.50.0.30"))))

    def test_ram_budget(self):
        self.assertIn("budget", " ".join(self.errors(lambda p: p["services"][2].update(ram_mb=4096))))

    def test_approval_is_bound_to_the_exact_plan(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            (out / "plan-cible.json").write_text(json.dumps(GOOD), encoding="utf-8")
            self.assertFalse(architecte.is_approved(out))
            architecte.approve(out, "test")
            self.assertTrue(architecte.is_approved(out))
            (out / "plan-cible.json").write_text(json.dumps({**GOOD, "resume": "changé"}), encoding="utf-8")
            self.assertFalse(architecte.is_approved(out))


if __name__ == "__main__":
    unittest.main()
