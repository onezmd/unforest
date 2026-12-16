from hashlib import sha256
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import construction
import executer
import redaction
from runner import Runner
from common import noms


class E17Test(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.out = root / "out"
        self.decisions = root / "decisions"
        self.decisions.mkdir()
        self.enterContext(patch.object(redaction, "DECISIONS", self.decisions))
        self.runner = Runner(io.StringIO(), self.out, "redacteur")
        self.runner.add_secret("secret-fictif")
        self.enterContext(patch("runner.subprocess.run", side_effect=self.command))
        self.which = self.enterContext(patch("redaction.shutil.which", return_value=None))
        self.ask = self.enterContext(patch.object(redaction.llm, "ask_claude", return_value=("Bilan court.", {})))
        self.doc = self.out / "E17/document-gerant.md"
        self.dirs = {"E12": "/srv/labo/sauvegardes/E12-b",
                     "E15": "/srv/donnees/unforest-conservation/E15-a",
                     "avant-E16": "/srv/labo/sauvegardes/avant-E16-b"}
        self.backups = "E12-b\nE12-a\navant-E16-a\navant-E16-b"
        for step in ("E10", "E12", "E14", "E15", "E16"):
            (self.out / step).mkdir(parents=True)
            files = [{"chemin": self.dirs[step] + "/archive", "sha256": "b" * 64}] if step in self.dirs else []
            (self.out / step / "resultat.json").write_text(json.dumps({
                "etape": step, "titre": "Étape " + step, "verdict": "fait", "debut": "hier", "fin": "ce matin",
                "checks": [{"ok": True}], "artefacts": files}))
        (self.out / "etat.json").write_text('{"E16":"fait","E17":"en cours"}')
        for i, name in enumerate(redaction.APPROVALS):
            (self.decisions / name).write_text(json.dumps({
                "approuve_par": "Camille", "date": f"2026-12-1{i}", "decision": "go", "comptes": []}))
        (self.out / "E10/correspondance-gpo.json").write_text(json.dumps([
            {"gpo": "Domaine", "reglage": {"name": setting}, "classement": setting, "detail": "Explication"}
            for setting in ("équivalent Samba", "sans objet", "écart à traiter")] + [
            {"gpo": "Contrôleurs", "reglage": {"name": name}, "classement": "écart à traiter", "detail": "Non établi"}
            for name in ("SeDebugPrivilege", "SeMachineAccountPrivilege", "TicketValidateClient")] + [
            {"gpo": "Domaine", "reglage": {"name": "SecurityOptions", "value": "<q1:SystemAccessPolicyName>"
             "ForceLogoffWhenHourExpire</q1:SystemAccessPolicyName>"}, "classement": "écart à traiter",
             "detail": "Non établi"}]))
        for name in ("E14/revue-securite.md", "E15/conservation.md", "E16/retour-arriere.md", "E16/compte-rendu.md"):
            (self.out / name).write_text("Observation historique secret-fictif")
        self.network = '[{"network_interface":"br-test"}]'

    def command(self, cmd, **kwargs):
        replies = {
            "sudo -n podman ps --format json": json.dumps([
                {"Names": [name], "State": "running", "Image": "image-" + name}
                for name in (*redaction.SERVICES, "hors-labo")]),
            f"sudo -n podman network inspect {noms.NETWORK}": self.network,
            "sudo -n podman exec dc02 samba-tool fsmo show": "\n".join(
                f"{role} owner: CN=NTDS Settings,CN=DC02,DC=pme" for role in construction.FSMO_ROLES),
            f"virsh -c qemu:///system domstate {noms.VM}": "shut off",
            "sudo -n nft list ruleset": '''table inet filter {
chain forward {
iifname "tailscale0" accept
iifname "br-test" counter packets 12 bytes 456 accept
ip saddr 10.50.0.0/24 accept
}
}''',
            "sudo -n ls -1 /srv/labo/sauvegardes": self.backups,
            **{"sudo -n ls -1 " + path: "archive" for path in self.dirs.values()},
        }
        if cmd[0] == "/fake/pandoc":
            self.assertIn("--standalone", cmd)
            self.assertEqual(cmd[-1], str(self.doc))
            return subprocess.CompletedProcess(cmd, 0, "<html>Bilan</html>", "")
        self.assertIn(" ".join(cmd), replies)
        return subprocess.CompletedProcess(cmd, 0, replies[" ".join(cmd)], "")

    def report(self, success=True):
        executer.RUNBOOKS["E17"](self.runner, refaire=False)
        failed = [c["nom"] for c in self.runner.checks if not c["ok"]]
        self.assertEqual(not failed, success, failed)
        self.assertEqual(self.runner.artefacts[0]["sha256"], sha256(self.doc.read_bytes()).hexdigest())
        return self.doc.read_text()

    def section(self, doc, heading):
        return doc.split(heading, 1)[1].split("\n## ", 1)[0]

    def test_complete_without_pandoc(self):
        # An unreviewed GPO setting is reported "à examiner" but is not a failed check.
        self.assertIn("Bilan court.", self.report())

    def test_sections_and_plain_summary(self):
        doc = self.report()
        headings = [line for line in doc.splitlines() if line.startswith("## ")]
        self.assertEqual(headings, ["## En bref", "## Points d’attention", "## Revenir en arrière",
                                    "## Annexes techniques"])
        for heading in ("État final", "Services et adresses IP", "Règles de pare-feu (nft)",
                        "Réglages des GPO par défaut sans équivalent direct", "Décisions humaines", "Sauvegardes",
                        "Historique des étapes"):
            self.assertIn("### " + heading, doc)
        summary = self.section(doc, "## En bref")
        for value in ("sha256", "b" * 64, "table inet", "10.50.0.", "Privilege", "`", ".json"):
            self.assertNotIn(value, summary)
        self.assertIn("1 réglage encore à examiner", summary)
        for value in ("1 réglage propre à Windows", "1 équivalent vérifié", "1 réglage où Samba est plus strict",
                      "1 réglage désactivé sous Windows aussi", "1 contrôles réussis sur 1", "Camille"):
            self.assertIn(value, summary)
        attention = self.section(doc, "## Points d’attention")
        self.assertIn("Ajouter un ordinateur au domaine : Samba est plus strict", attention)
        self.assertIn("Réglage encore à examiner : écart à traiter.", attention)
        for i, name in enumerate(redaction.APPROVALS):
            self.assertTrue(any(name in line and f"2026-12-1{i}" in line for line in doc.splitlines()))
        annex = self.section(doc, "## Annexes techniques")
        for value in ("Observation historique", "br-test", "10.50.0.0/24", "image-fichiers", "1/1",
                      "b" * 64, *self.dirs.values(), "| Domaine | ForceLogoffWhenHourExpire |",
                      "| Domaine | écart à traiter | à examiner |", "| Domaine | sans objet | sans objet |"):
            self.assertIn(value, annex)
        for value in ("tailscale0", "packets", "bytes 456", "hors-labo", "secret-fictif"):
            self.assertNotIn(value, doc + self.runner.journal.getvalue() + str(self.ask.call_args))
        self.assertFalse(self.doc.with_suffix(".html").exists())

    def test_rollback_order(self):
        rollback = self.section(self.report(), "## Revenir en arrière")
        steps = [line for line in rollback.splitlines() if line[:2] in ("1.", "2.", "3.")]
        self.assertIn(self.dirs["avant-E16"] + "/restaurer.sh --verifier", steps[0])
        self.assertIn(self.dirs["E15"], steps[1])
        self.assertIn(self.dirs["E12"], steps[2])
        self.assertIn("rallume DC01", steps[2])

    def test_rollback_without_avant_e16(self):
        self.backups = "E12-b\nE12-a"
        doc = self.report(False)
        self.assertIn("Aucun point de retour avant-E16 trouvé", self.section(doc, "## Revenir en arrière"))
        self.assertIn("Dossier de sauvegarde avant-E16", self.section(doc, "## Points d’attention"))

    def test_legacy_admins_and_stale_html(self):
        (self.decisions / "admins.json").write_text(json.dumps({
            "approuve_par": "Camille", "comptes": [{"login": "alex", "nom": "Alex"}]}))
        self.doc.parent.mkdir()
        self.doc.with_suffix(".html").write_text("ancienne version")
        doc = self.report()
        self.assertIn("date du fichier UTC, accord non daté", doc)
        self.assertIn("alex", doc)
        self.assertFalse(self.doc.with_suffix(".html").exists())

    def test_fallback(self):
        self.ask.side_effect = RuntimeError("secret-fictif")
        self.network = "[]"
        doc = self.report()
        self.assertIn("Ce bilan présente", doc)
        self.assertNotIn("br-test", doc)
        self.assertIn("10.50.0.0/24", doc)

    def test_missing_result_and_decision(self):
        (self.out / "E16/resultat.json").unlink()
        (self.decisions / "accord-retrait-E16.json").unlink()
        doc = self.report(False)
        self.assertIn("| E16 | non disponible", doc)
        self.assertIn("accord-retrait-E16.json", doc)
        for name in ("E16/resultat.json", "accord-retrait-E16.json"):
            self.assertTrue(any(name in c["nom"] and not c["ok"] for c in self.runner.checks))

    def test_html_and_long_answer(self):
        self.which.return_value = "/fake/pandoc"
        self.ask.return_value = ("ligne\n" * 9, {})
        self.assertIn("Ce bilan présente", self.report())
        self.assertIn("Bilan", self.doc.with_suffix(".html").read_text())
        self.assertEqual(len(self.runner.artefacts), 2)
