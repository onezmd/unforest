"""Offline coverage for the data boundary used by La Traversée."""

from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import exporter


class ExporterTests(unittest.TestCase):
    def setUp(self):
        self.inventory = exporter.extract_inventory((exporter.AGENTS / exporter.FIXTURE).read_bytes())

    def test_fixture_objects_and_steps(self):
        expected = {
            "utilisateur": (15, "E1"), "groupe": (5, "E1"), "ou": (7, "E1"),
            "zone-dns": (1, "E1"), "dns": (3, "E1"), "fsmo": (5, "E3"),
            "gpo": (6, "E4"), "politique": (3, "E5"), "partage": (5, "E7"), "lecteur": (4, "E8"),
        }
        items = exporter.build_objects(self.inventory)
        self.assertEqual(Counter(item["type"] for item in items), {key: value[0] for key, value in expected.items()})
        self.assertEqual(len({item["id"] for item in items}), len(items))
        for item in items:
            self.assertEqual(item["etape"], expected[item["type"]][1])
        self.inventory["domain"]["fsmo"]["DomainDnsZonesMasterRole"] = "dc01.pme.lan"
        self.assertEqual(sum(item["type"] == "fsmo" for item in exporter.build_objects(self.inventory)), 6)

    def test_links_resolve_case_insensitively_and_track_acl_denials(self):
        self.inventory["users"][0]["directGroups"][0] = self.inventory["users"][0]["directGroups"][0].lower()
        self.inventory["shares"][0]["shareAcl"][0]["account"] = "pme\\TOUS"
        items = exporter.build_objects(self.inventory)
        by_id = {item["id"]: item for item in items}
        by_key = {(item["type"], item["nom"]): item for item in items}

        def targets(kind, name):
            return {by_id[link]["nom"] for link in by_key[kind, name]["liens"]}

        self.assertEqual(targets("utilisateur", "Marie Dupont"), {"Direction", "Tous"})
        self.assertEqual(targets("utilisateur", "Julien Morel"), {"Commercial", "Tous"})
        self.assertEqual(targets("groupe", "Comptabilite"), {"Compta"})
        self.assertEqual(targets("groupe", "Tous"), {"Commun"})
        self.assertEqual(targets("groupe", "Commercial"), {"Commercial", "Compta"})
        self.assertEqual(by_key["partage", "Compta"]["attributs"]["groupesAcl"],
                         {"partage": ["Comptabilite"], "racine": ["Comptabilite"], "refus": ["Commercial"]})
        self.assertEqual(by_key["lecteur", "P: · Compta"]["attributs"],
                         {"partage": "Compta", "groupes": ["Comptabilite"]})

    def test_inventory_fields_are_whitelisted(self):
        self.inventory["users"][0]["detail"] = "sensitive check output"
        self.inventory["users"][0]["title"] = "/srv/forbidden"
        self.inventory["dns"][0]["records"].append({"name": "text", "type": "TXT", "data": {"Text": "private DNS value"}})
        self.inventory["shares"].append({"name": "SYSVOL", "system": True})
        allowed = {
            "utilisateur": {"sam", "displayName", "title", "department", "enabled", "ou", "groupes", "adminCount"},
            "groupe": {"sam", "groupes"}, "ou": set(), "zone-dns": set(), "dns": {"zone", "type", "cible", "port"},
            "fsmo": {"detenteurSource"}, "gpo": {"nom", "reglages"}, "partage": {"nom", "fileCount", "groupesAcl"},
            "lecteur": {"partage", "groupes"}, "politique": {
                "minPasswordLength", "complexityEnabled", "passwordHistoryCount", "minPasswordAge", "maxPasswordAge",
                "lockoutThreshold", "lockoutDuration", "lockoutObservationWindow", "maxticketage", "maxrenewage",
                "maxserviceage", "maxclockskew", "ticketvalidateclient",
            },
        }
        items = exporter.build_objects(self.inventory)
        for item in items:
            self.assertEqual(set(item), {"id", "type", "nom", "attributs", "liens", "etape"})
            self.assertLessEqual(item["attributs"].keys(), allowed[item["type"]])
            if item["type"] == "partage":
                self.assertEqual(set(item["attributs"]["groupesAcl"]), {"partage", "racine", "refus"})
        payload = json.dumps(items, ensure_ascii=False)
        for private in ("detail", "forbidden", "private DNS value", "S-1-", "Archives/", "SYSVOL", "Partages",
                        "rawXmlBase64", "targetingXml", "pwdLastSet", "servicePrincipalNames", "64fe56fe0a564482"):
            self.assertNotIn(private, payload)

    def test_demo_defaults_and_cli(self):
        data = exporter.build(demo=True)
        self.assertIs(data["demo"], True)
        self.assertEqual(data["domaine"]["nom"], "pme.lan")
        self.assertEqual(len(data["etapes"]), 17)
        self.assertEqual({step["etat"] for step in data["etapes"]}, {"a faire"})
        self.assertEqual(data["evenements"], [])
        with TemporaryDirectory() as work, patch.object(exporter, "HERE", Path(work)), redirect_stdout(StringIO()):
            exporter.main(["--demo", "--fait", "E1,E2,E3,E4,E5"])
            payload = (Path(work) / "donnees.js").read_text(encoding="utf-8")
            self.assertTrue(payload.startswith("window.UNFOREST = "))
            data = json.loads(payload.removeprefix("window.UNFOREST = ").strip().removesuffix(";"))
            self.assertEqual([step["id"] for step in data["etapes"] if step["etat"] == "fait"],
                             ["E1", "E2", "E3", "E4", "E5"])
            self.assertTrue(all(not step["controles"] for step in data["etapes"]))
        with redirect_stderr(StringIO()):
            for args in (["--fait", "E1"], ["--demo", "--fait", "E99"]):
                with self.assertRaises(SystemExit) as error:
                    exporter.main(args)
                self.assertEqual(error.exception.code, 2)

    def test_real_snapshot_and_events_exclude_private_data(self):
        def write(path, data):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(data), encoding="utf-8")

        with TemporaryDirectory() as work:
            agents = Path(work)
            plan = Path("architecte/out/plan-cible.json")
            (agents / plan.parent).mkdir(parents=True)
            shutil.copyfile(exporter.AGENTS / plan, agents / plan)
            write(agents / "inventaire/out/inventaire.json", self.inventory)
            out = agents / "executeur/out"
            write(out / "etat.json", {"E1": "fait", "E2": "echec", "E3": "en cours", "E4": "fait", "E5": "fait"})
            for step, verdict, ok, name in (
                ("E1", "fait", True, "DNS pme.lan"), ("E2", "echec", False, "Espace libre sur /srv/labo"),
                ("E3", "fait", True, "Ancien contrôle"), ("E5", "fait", False, "Contrôle incohérent"),
            ):
                write(out / step / "resultat.json", {"verdict": verdict, "checks": [
                    {"nom": name, "ok": ok, "detail": "sensitive check output"},
                ], "artefacts": [{"path": "/srv/forbidden", "sha256": "a" * 64}]})
            events = [
                {"ts": "2026-12-14T13:02:00Z", "agent": "construction", "state": "done", "message": "E1 — fait"},
                {"ts": "2026-12-14T13:01:00Z", "agent": "construction", "state": "start", "message": "E1 — état des lieux"},
                {"ts": "2026-12-14T13:01:01Z", "agent": "construction", "state": "check", "message": "/srv/forbidden"},
                {"ts": "2026-12-14T13:03:00Z", "agent": "retour-arriere", "state": "error", "message": "E2 — /srv/forbidden"},
            ]
            (out / "events.jsonl").write_text("\n".join(map(json.dumps, events)) + "\n{", encoding="utf-8")
            data = exporter.build(agents=agents)
        self.assertIs(data["demo"], False)
        e1, e2, e3, e4, e5, *_ = data["etapes"]
        self.assertEqual(e1["controles"], [{"nom": "DNS pme.lan", "ok": True}])
        self.assertEqual(e2["controles"], [{"nom": "Espace libre sur le volume du labo", "ok": False}])
        self.assertEqual(e3["controles"], [])
        self.assertEqual((e4["etat"], e5["etat"]), ("non confirme", "non confirme"))
        self.assertEqual([(event["etape"], event["state"]) for event in data["evenements"]],
                         [("E1", "start"), ("E1", "done"), ("E2", "error")])
        raw = json.dumps(data)
        for private in ("detail", "/srv/", "sensitive check output", "Ancien contr", "sha256", "S-1-"):
            self.assertNotIn(private, raw)

    def test_audit_keeps_only_control_ids_severities_and_counts(self):
        with TemporaryDirectory() as work:
            agents = Path(work) / "agents"
            (agents / "auditeur/out").mkdir(parents=True)
            (agents / "auditeur/out/constats.json").write_text(json.dumps({
                "verdict": "complet", "genere_le": "2026-12-16T12:19:16+00:00", "controles": [{}] * 6,
                "constats": [{"id": "smb_conf_dc02", "gravite": "haute", "objet": "ntlm auth",
                              "constat": "x", "correctif": "/etc/samba/smb.conf"},
                             {"id": "Bad Id", "gravite": "haute", "objet": "S-1-5-21-1-2-3-4"}]}), encoding="utf-8")
            score = Path(work) / "target/failles/out/score.json"
            score.parent.mkdir(parents=True)
            score.write_text(json.dumps({"detail": [
                {"faille": "F7", "controle": "gpp_cpassword", "objet": "pme.lan/Policies/x", "trouvee": True},
                {"faille": "F8", "controle": "acl_groupe_privilegie", "objet": "c.lambert", "trouvee": False}],
                "en_trop": ["spn · old"]}), encoding="utf-8")
            audit = exporter.audit(agents)
        self.assertEqual(audit["constats"], [{"controle": "smb_conf_dc02", "gravite": "haute"}])
        self.assertEqual((audit["exercice"]["trouvees"], audit["exercice"]["cachees"], audit["exercice"]["en_trop"]),
                         (1, 2, 1))
        raw = json.dumps(audit)
        for private in ("ntlm auth", "/etc/", "S-1-", "Policies", "c.lambert", "objet"):
            self.assertNotIn(private, raw)

    def test_no_audit_without_output(self):
        with TemporaryDirectory() as work:
            self.assertIsNone(exporter.audit(Path(work) / "agents"))


if __name__ == "__main__":
    unittest.main()
