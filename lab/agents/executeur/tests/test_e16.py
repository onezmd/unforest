import json
import unittest
from unittest.mock import patch

import executer
import retrait
import samba
import test_revue
import testeur
from test_testeur import result
from common import noms


class E16Test(unittest.TestCase):
    def setUp(self):
        test_revue.E14Test.setUp(self)
        self.directory = self.out / "E16"
        self.directory.mkdir()
        self.decision = self.out / retrait.DECISION.name
        self.enterContext(patch.object(retrait, "DECISION", self.decision))
        self.enterContext(patch.object(retrait, "REPLICATION_WAIT", 0))
        self.kcc = 0
        self.repl_after_kcc = None
        self.decision.write_text('{"decision":"go","approuve_par":"Responsable","date":"2026-12-15"}')
        self.e15 = self.out / "E15/resultat.json"
        self.e15.parent.mkdir()
        root = "/srv/donnees/unforest-conservation/E15-test/"
        self.files = [{"chemin": root + "dc02-online.tar.bz2", "sha256": "a" * 64},
                      {"chemin": root + f"{noms.VM}.qcow2", "octets": 11000000000}]
        self.e15.write_text(json.dumps({"verdict": "fait", "artefacts": self.files}))
        self.digest = "a" * 64
        self.size = "11000000000"
        self.snapshot = "avant-retrait"
        self.present = True
        self.keep = False
        self.deletes = []
        self.demotes = []
        self.repl = '{"repsFrom":[]}'
        for rows in self.records.values():
            rows.update({f"extra{i}": ("A", "10.50.0.100") for i in range(3)})
        self.records["pme.lan"]["_ldap._tcp"] = ("SRV", "DC01.pme.lan. (389, 0, 100)")
        self.records["_msdcs.pme.lan"]["@"] = ("NS", "dc01.pme.lan.")

    def lab(self, cmd, **kwargs):
        self.assertFalse({"snapshot-revert", "snapshot-delete", "destroy", "undefine", "start"} & set(cmd))
        self.assertNotIn(self.runner.password, " ".join(cmd))
        if "sha256sum" in cmd:
            self.assertEqual(cmd[-1], self.files[0]["chemin"])
            return result(stdout=self.digest + "  archive")
        if "stat" in cmd:
            self.assertEqual(cmd[-1], self.files[1]["chemin"])
            return result(stdout=self.size)
        if "snapshot-list" in cmd:
            return result(stdout=self.snapshot)
        if "ldbsearch" in cmd:
            base = cmd[-3]
            line = f"dn: CN=Dc01,{base}"
            if getattr(self, "fold", False):
                # LDIF folding as printed by ldbsearch: continuation lines start with one space.
                line = "\n ".join(line[i:i + 30] for i in range(0, len(line), 30))
            return result(stdout=f"# record 1\n{line}\n\n# returned 1 records\n" if self.present else "")
        if "demote" in cmd:
            text = (self.directory / "retour-arriere.md").read_text(encoding="utf-8")
            for item in self.files:
                self.assertIn(item["chemin"], text)
            self.assertEqual(kwargs["timeout"], 900)
            self.assertEqual(kwargs["env"]["PASSWD"], self.runner.password)
            self.demotes.append(cmd)
            self.present = False
            return result()
        if "dns" in cmd and "query" not in cmd:
            action, server, zone, name, kind, value = cmd[-8:-2]
            self.assertEqual(server, samba.DC02)
            self.assertEqual(kwargs["env"]["PASSWD"], self.runner.password)
            self.deletes.append((action, zone, name, kind, value))
            if action == "add":
                self.records[zone][name] = (kind, value)
            elif not (self.keep and name == "alias") and self.records[zone][name][1] != "dc02.pme.lan":
                del self.records[zone][name]
            return result()
        if cmd[-2:] == ["drs", "kcc"]:
            self.kcc += 1
            if self.repl_after_kcc is not None:
                self.repl = self.repl_after_kcc
            return result()
        if "showrepl" in cmd:
            return result(stdout=self.repl)
        if "dig" in cmd and cmd[cmd.index("-q") + 1] == "_msdcs.pme.lan.":
            return result(stdout="_msdcs.pme.lan. 600 IN NS dc02.pme.lan.")
        return test_revue.E14Test.lab(self, cmd, **kwargs)

    def runbook(self):
        executer.RUNBOOKS["E16"](self.runner, refaire=False)
        return [c for c in self.runner.checks if not c["ok"]]

    def stopped(self):
        self.assertTrue(self.runbook())
        self.assertFalse(self.demotes or self.deletes)

    def test_missing_approval(self):
        self.decision.unlink()
        self.stopped()
        self.command.assert_not_called()

    def test_refused(self):
        self.decision.write_text('{"decision":"no-go"}')
        self.stopped()
        self.command.assert_not_called()

    def test_incomplete(self):
        self.e15.write_text('{"verdict":"echec"}')
        self.stopped()
        self.command.assert_not_called()

    def test_hash(self):
        self.digest = "b" * 64
        self.stopped()

    def test_size(self):
        self.size = "1"
        self.stopped()

    def test_snapshot(self):
        self.snapshot = "avant-arret"
        self.stopped()

    def test_running(self):
        self.state = "running"
        self.stopped()

    def test_success(self):
        with patch.object(testeur, "run_acceptance", wraps=testeur.run_acceptance) as acceptance:
            self.assertEqual(self.runbook(), [])
            acceptance.assert_called_once_with(self.runner, refaire=False, step="E16", dc01_online=False,
                                               dc01_removed=True)
        self.assertEqual(self.demotes, [["sudo", "-n", "--preserve-env=PASSWD", "podman", "exec",
                                         "-e", "LC_ALL=C", "-e", "PASSWD", "dc02", "samba-tool", "domain",
                                         "demote", "--remove-other-dead-server=DC01", "-U", samba.ADMIN]])
        self.assertIn(("delete", "pme.lan", "_ldap._tcp", "SRV", "dc01.pme.lan 389 0 100"), self.deletes)
        self.assertIn(("delete", "pme.lan", "alias", "A", samba.DC01), self.deletes)
        self.assertIn(("delete", "_msdcs.pme.lan", "guid", "CNAME", "dc01.pme.lan"), self.deletes)
        self.assertEqual([row for row in self.deletes if row[2] == "@"], [
            ("add", "_msdcs.pme.lan", "@", "NS", "dc02.pme.lan"),
            ("delete", "_msdcs.pme.lan", "@", "NS", "dc01.pme.lan")])
        for name in ("revue-securite.md", "matrice-acces.json", "compte-rendu.md"):
            self.assertTrue((self.directory / name).is_file())
        self.assertFalse(list((self.out / "E14").iterdir()))

    def test_folded_dn(self):
        self.fold = True
        self.assertEqual(self.runbook(), [])
        self.assertEqual(len(self.demotes), 1)

    def test_absent(self):
        self.present = False
        self.assertEqual(self.runbook(), [])
        self.assertFalse(self.demotes)
        self.assertTrue(self.deletes)

    def test_soa(self):
        self.records["pme.lan"]["soa"] = ("SOA", "serial=1, refresh=2, retry=3, expire=4, minttl=5, "
                                                "ns=dc01.pme.lan., email=admin.pme.lan.")
        self.assertTrue(any("SOA" in c["nom"] for c in self.runbook()))
        self.assertFalse(any(row[3] == "SOA" for row in self.deletes))

    def test_remaining(self):
        self.keep = True
        self.assertTrue(any("Aucun enregistrement" in c["nom"] for c in self.runbook()))
        report = (self.directory / "compte-rendu.md").read_text(encoding="utf-8")
        for token in ("ÉCHEC", "retour-arriere.md", "Rétrogradation effectuée"):
            self.assertIn(token, report)

    def test_partner_failure(self):
        self.repl = '{"repsFrom":[{"NC dn":"DC=pme,DC=lan","consecutive failures":1}]}'
        self.assertTrue(any("Réplication entrante" in c["nom"] for c in self.runbook()))

    def test_links_to_dc01_cleared_by_kcc(self):
        # Lab, 16/12: right after the demotion the five inbound links from DC01 still fail until the KCC runs.
        self.repl = '{"repsFrom":[{"NC dn":"DC=pme,DC=lan","consecutive failures":3}]}'
        self.repl_after_kcc = '{"repsFrom":[]}'
        self.assertEqual(self.runbook(), [])
        self.assertEqual(self.kcc, 1)

    def test_text_partner_failure(self):
        self.repl = r"""==== INBOUND NEIGHBORS ====
DC=pme,DC=lan
    Site\DC03 via RPC
    Last attempt @ 12:00 failed
    2 consecutive failure(s).
==== OUTBOUND NEIGHBORS ====
"""
        self.assertTrue(any("Réplication entrante" in c["nom"] for c in self.runbook()))

    def test_dns_error_after_demote(self):
        with patch.object(samba, "dns_zone_records", side_effect=RuntimeError("Zone inaccessible")):
            self.assertTrue(self.runbook())
        report = (self.directory / "compte-rendu.md").read_text(encoding="utf-8")
        self.assertIn("Zone inaccessible", report)
        self.assertIn("retour-arriere.md", report)
        self.assertEqual(len(self.demotes), 1)
