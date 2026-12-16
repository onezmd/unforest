import json
import re
import unittest
from unittest.mock import patch

import executer
import revue
import securite
import testeur
import test_testeur
from test_testeur import result


class E14Test(unittest.TestCase):
    def setUp(self):
        test_testeur.TestE11.setUp(self)
        self.directory = self.out / "E14"
        self.directory.mkdir()
        check_dns = testeur.check_dns
        self.accounts, self.operations = test_testeur.TestE11.fake_lab(self)
        self.account_command = self.command.side_effect
        self.command.side_effect = self.lab
        self.enterContext(patch.object(testeur, "check_dns", check_dns))
        for name in ("common.dc01.run_ps_in_memory", "testeur.run_ps_in_memory", "arret.run_ps_in_memory",
                     "testeur.check_clocks", "testeur.inbound_dc02"):
            self.enterContext(patch(name, side_effect=AssertionError(name)))
        self.mode = self.enterContext(patch("securite.socket.create_connection"))
        answer = b"\xfeSMB" + b"\0" * 60 + b"\x41\x00\x03\x00"
        self.mode.return_value.__enter__.return_value.recv.side_effect = [len(answer).to_bytes(4, "big"), answer]
        self.state = "shut off"
        self.config = ""
        self.saved = result(stdout="# Warning: old\ncounter packets 1 bytes 2 accept\n")
        self.live = "counter packets 33 bytes 44 accept\n"
        self.records = {}
        for zone, minimum in testeur.DNS_MINIMUM.items():
            rows = {f"host{i}": ("A", "10.50.0.100") for i in range(minimum - 2)}
            if zone == "pme.lan":
                rows.update(dc01=("A", "10.50.0.10"), alias=("A", "10.50.0.10"))
            else:
                rows.update(guid=("CNAME", "DC01.pme.lan."), ns=("NS", "dc01.pme.lan."))
            self.records[zone] = rows

    def lab(self, cmd, **kwargs):
        self.assertNotIn("10.50.0.10", cmd)
        if cmd == [*revue.arret.VIRSH, "domstate", revue.arret.VM]:
            return result(stdout=self.state)
        if cmd[:4] == [*revue.PODMAN, "container"]:
            self.assertIn(cmd[4], ("exists", "inspect"))
            return result(stdout='[{"State":{"Running":true}}]')
        if cmd[:4] == ["sudo", "-n", "sh", "-c"]:
            self.assertIn("E12-", cmd[-1])
            return result(stdout="/srv/labo/sauvegardes/E12-2/\n/srv/labo/sauvegardes/E12-1/\n")
        if cmd == ["sudo", "-n", "cat", "/srv/labo/sauvegardes/E12-2/nft-ruleset.txt"]:
            return self.saved
        if cmd == ["sudo", "-n", "nft", "list", "ruleset"]:
            return result(stdout=self.live)
        if cmd[0] == "ldapsearch":
            return result(8)
        index = cmd.index("exec") + 1
        self.assertEqual(cmd[index:index+2], ["-e", "LC_ALL=C"])
        cmd = cmd[:index] + cmd[index+2:]
        if cmd[-2:] == ["cat", "/etc/resolv.conf"]:
            return result(stdout="nameserver 10.50.0.20")
        if cmd[-1] == "--parameter-name=dns forwarder":
            return result(stdout="10.50.0.100")
        if "showrepl" in cmd:
            return result(1, stderr="offline")
        if "query" in cmd:
            server, zone, owner = cmd[-6:-3]
            self.assertEqual((server, owner), ("10.50.0.20", "@"))
            return result(stdout="".join(f"Name={name}, Records=1, Children=0\n"
                                         f"  {kind}: {value} (flags=0, serial=1, ttl=600)\n"
                                         for name, (kind, value) in self.records[zone].items()))
        if "dig" in cmd:
            self.assertIn("@10.50.0.20", cmd)
            owner = cmd[cmd.index("-q") + 1]
            name, zone = owner.rstrip(".").split(".", 1)
            kind, value = self.records[zone][name]
            return result(stdout=f"{owner} 600 IN {kind} {value}")
        if "grep " in cmd[-1]:
            self.assertNotIn("SYSVOL", cmd[-1])
            self.assertEqual("/etc/auto.*" in cmd[-1], "poste-test" in cmd)
            if "fichiers" in cmd and re.search(revue.PATTERN, self.config, re.I):
                return result(stdout=f"/etc/hosts:3:{self.config}")
            return result(1)
        if cmd[-1].startswith("testparm -sv"):
            name = cmd[-1].split("'")[1]
            return result(stdout=securite.PARAMETERS[name][0])
        if cmd[-1].startswith("smbclient //"):
            return result()
        return self.account_command(cmd, **kwargs)

    def runbook(self):
        revue.run_e14(self.runner, refaire=False)
        return [c for c in self.runner.checks if not c["ok"]]

    def test_missing_password(self):
        self.runner.password = None
        self.assertIn("LAB_ADMIN_PASSWORD", self.runbook()[0]["nom"])
        self.command.assert_not_called()

    def test_running(self):
        self.state = "running"
        self.assertIn("éteint", self.runbook()[0]["nom"])
        self.assertEqual(self.command.call_count, 1)
        self.assertFalse(self.operations)

    def test_success(self):
        self.assertIs(executer.RUNBOOKS["E14"], revue.run_e14)
        self.config = "10.50.0.100"
        self.assertEqual(self.runbook(), [])
        self.assertFalse(self.accounts)
        self.assertEqual(self.operations.count(("kdestroy",)), 4)
        self.assertFalse((self.directory / "nft-differences.txt").exists())
        self.assertFalse(list((self.out / "E11").iterdir()))
        self.assertIn("réussite / réussite", (self.directory / "matrice-acces.md").read_text())
        data = json.loads((self.directory / "dependances-dc01.json").read_text())
        self.assertEqual({row["nom"] for row in data["enregistrements"]}, {"dc01", "alias", "guid", "ns"})
        self.assertIn("à nettoyer en E16", (self.directory / "dependances-dc01.md").read_text())
        report = (self.directory / "revue-securite.md").read_text()
        for value in ("Drives.xml", "identiques", "SecurityMode = 0x3", "4 enregistrement(s)"):
            self.assertIn(value, report)

    def test_replay_after_e16_uses_floor_without_dc01(self):
        # 16/12: E14 replayed after E16 for the rollback test; DC01's DNS records no longer exist.
        class Stop(Exception):
            pass

        for state, removed in (('{"E16": "fait"}', True), ('{"etapes": {"E16": {"etat": "fait"}}}', True),
                               ('{"E16": "à faire"}', False), ("pas du json", False)):
            (self.out / "etat.json").write_text(state)
            self.assertIs(revue.dc01_removed(self.runner), removed, state)
            with patch.object(revue.testeur, "run_acceptance", side_effect=Stop) as acceptance:
                with self.assertRaises(Stop):
                    revue.review_offline(self.runner, refaire=True, step="E14")
            self.assertIs(acceptance.call_args.kwargs["dc01_removed"], removed, state)

    def test_config(self):
        self.config = "DC01.pme.lan"
        failure, = self.runbook()
        self.assertIn("/etc/hosts:3", failure["detail"])

    def test_config_address_and_error(self):
        self.runner.container_locale = "C"
        self.config = "nameserver 10.50.0.10"
        self.assertFalse(revue.configuration(self.runner, "fichiers")[0])
        self.command.side_effect = [result(2, stderr="permission denied")]
        self.assertFalse(revue.configuration(self.runner, "dc02")[0])

    def test_changed_rules(self):
        self.live = "counter packets 12 bytes 80 drop\n"
        self.assertEqual(self.runbook(), [])
        path = self.directory / "nft-differences.txt"
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertIn("-counter accept\n+counter drop", path.read_text())
        self.assertNotIn("packets", path.read_text())

    def test_missing_rules(self):
        self.saved = result(1)
        failure, = self.runbook()
        self.assertIn("nft", failure["nom"])

    def test_cleanup(self):
        with patch.object(testeur, "smb_probe", side_effect=RuntimeError("SMB indisponible")):
            self.assertEqual(len(self.runbook()), 20)
        self.assertFalse(self.accounts)
        self.assertEqual(self.operations.count(("kdestroy",)), 4)
