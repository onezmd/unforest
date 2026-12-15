import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(HERE), str(HERE.parent)]
import executer  # noqa: E402
from inventaire import extract_inventory  # noqa: E402
from runner import Runner  # noqa: E402
import testeur  # noqa: E402

FIXTURE = HERE.parent / "inventaire" / "tests" / "fixtures" / "pme-dupont.txt"
MAPPINGS = [{"partage": share, "groupe": group, "lettre": "P"} for share, group in
            testeur.GROUPS.items() if share != "Commun"]


def result(code=0, stdout="", stderr=""):
    return subprocess.CompletedProcess([], code, stdout, stderr)


class TestE11(unittest.TestCase):
    def setUp(self):
        self.out = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (self.out / "E11").mkdir()
        self.journal = io.StringIO()
        with mock.patch.dict(os.environ, {"LAB_ADMIN_PASSWORD": "fake-admin-secret",
                                          "LAB_USER_PASSWORD": "fake-user-secret"}):
            self.runner = Runner(self.journal, self.out, "testeur")
        self.command = self.enterContext(mock.patch("runner.subprocess.run",
                                                    side_effect=AssertionError("Commande inattendue")))
        self.inventory = extract_inventory(FIXTURE.read_bytes())

    def test_password_classes_and_length(self):
        with mock.patch.object(testeur.secrets, "token_urlsafe", return_value="x" * 24):
            password = testeur.generate_password()
        self.assertGreaterEqual(len(password), 12)
        for pattern in (r"[a-z]", r"[A-Z]", r"[0-9]", r"[^a-zA-Z0-9]"):
            self.assertRegex(password, pattern)
        self.assertNotEqual(testeur.generate_password(), testeur.generate_password())

    def test_password_only_in_environment_and_masked_in_journal(self):
        password = testeur.generate_password()
        self.runner.add_secret(password)
        with self.assertRaisesRegex(ValueError, "environnement"):
            self.runner.run(["cmd", f"--password={password}"], timeout=10)
        self.command.assert_not_called()
        self.command.side_effect = [
            result(stdout=password, stderr=password), result(), result(),
            result(stdout=password, stderr=password),
        ]
        service = testeur.access_matrix(MAPPINGS)["services"][0]
        self.runner.log(password)
        testeur.provision(self.runner, service, password)
        testeur.kinit(self.runner, service["compte"], "FILE:/tmp/cc", password=password)
        create, group, common, kinit = self.command.call_args_list
        self.assertIn("user create", " ".join(create.args[0]))
        self.assertEqual(group.args[0][-2:], [service["groupe"], service["compte"]])
        self.assertEqual(common.args[0][-2:], ["Tous", service["compte"]])
        for call, expected in ((create, password), (group, None), (common, None), (kinit, password)):
            self.assertNotIn(password, " ".join(call.args[0]))
            self.assertEqual(call.kwargs["env"].get("PASSWD"), expected)
        self.assertNotIn(password, self.journal.getvalue())
        self.assertEqual(self.journal.getvalue().count("[MASQUÉ]"), 5)

    def test_account_names(self):
        self.assertEqual(testeur.account_name("Commercial"), "test-e11-commercial")
        self.assertEqual(testeur.account_name("Compta"), "test-e11-compta")
        self.assertEqual(len(testeur.account_name("A" * 11)), 20)
        for name in ("", "A" * 12, "1Compta", "A b", "a/b", "a\n", "Comptabilité", "--Admin", "K"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                testeur.account_name(name)

    def test_matrix_has_every_service_share_pair(self):
        matrix = testeur.access_matrix(MAPPINGS)
        self.assertEqual(matrix["version"], 1)
        self.assertEqual(set(matrix["partages"]), testeur.GROUPS.keys())
        self.assertEqual(len(matrix["services"]), 4)
        for service in matrix["services"]:
            self.assertEqual(service["acces"].keys(), testeur.GROUPS.keys())
            for share, check in service["acces"].items():
                self.assertEqual(check, {"attendu": ("réussite" if share in {service["partage"], "Commun"}
                                                     else "refus NT_STATUS_ACCESS_DENIED"), "obtenu": None})

    def test_dates_and_maximum_skew(self):
        self.assertEqual(testeur.parse_date(b"\xef\xbb\xbf1797242100\r\n"), 1797242100)
        self.assertEqual(testeur.parse_date("1797242100\n"), 1797242100)
        self.assertEqual(testeur.clock_skew(1200, 1499, 1300), 299)
        self.assertEqual(testeur.clock_skew(1490, 1190, 1200), 300)
        for output in ("", "Monday", "1.5", "date 42", "10\n20", b"\xff"):
            with self.subTest(output=output), self.assertRaises(ValueError):
                testeur.parse_date(output)

    def test_clock_check_uses_all_three_hosts_and_a_strict_limit(self):
        with mock.patch.object(testeur, "run_ps_in_memory", return_value=(b"1200\r\n", b"", 0)) as winrm:
            for epoch, expected in ((1499, True), (1500, False)):
                self.command.side_effect = [result(stdout="1300\n"), result(stdout=f"{epoch}\n")]
                self.assertEqual(testeur.check_clocks(self.runner)[0], expected)
        winrm.assert_called_with(testeur.DC01_DATE)
        self.assertEqual([call.args[0][-3:] for call in self.command.call_args_list[-2:]],
                         [["dc02", "date", "+%s"], ["poste-test", "date", "+%s"]])

    def test_dns_answer_normalization(self):
        answers = ("_ldap._tcp.pme.lan. 300 IN SRV 0 100 389 DC02.PME.LAN.\n"
                   "_ldap._tcp.pme.lan. 300 IN SRV 0 100 389 DC01.PME.LAN.\n"
                   "_ldap._tcp.site.pme.lan. 300 IN SRV 0 100 389 unrelated.pme.lan.\n")
        self.assertEqual(testeur.parse_dig_answers(answers, "_ldap._tcp.pme.lan.", "SRV"),
                         {"dc02.pme.lan (389, 0, 100)", "dc01.pme.lan (389, 0, 100)"})
        self.assertEqual(testeur.dig_data("CNAME", "DC02.PME.LAN."), "dc02.pme.lan")
        self.assertEqual(testeur.dig_data("NS", "DC02.PME.LAN."), "dc02.pme.lan")
        self.assertEqual(testeur.dig_data("AAAA", "fd00:0:0::1"), "fd00::1")
        self.assertEqual(testeur.dig_data("SOA", "DC02.PME.LAN. hostmaster.pme.lan. 990 900 600 86400 3600"),
                         "email=hostmaster.pme.lan, expire=86400, minttl=3600, ns=dc02.pme.lan, refresh=900, retry=600")

    def test_dns_comparison_ignores_only_the_soa_primary(self):
        soa = "email=hostmaster.pme.lan, expire=86400, minttl=3600, ns={}, refresh=900, retry=600"
        dc01 = {("@", "SOA", soa.format("dc01.pme.lan")), ("@", "NS", "dc01.pme.lan")}
        dc02 = {("@", "SOA", soa.format("dc02.pme.lan")), ("@", "NS", "dc01.pme.lan")}
        self.assertTrue(testeur.compare_dns(dc01, dc02)[0])
        changed = {("@", "SOA", soa.format("dc02.pme.lan").replace("86400", "1")), ("@", "NS", "dc01.pme.lan")}
        self.assertFalse(testeur.compare_dns(dc01, changed)[0])

    def test_soa_expects_the_queried_controller_as_primary(self):
        zone = "pme.lan"
        stored = "email=hostmaster.pme.lan, expire=86400, minttl=3600, ns=dc01.pme.lan, refresh=900, retry=600"
        with mock.patch.object(testeur, "DNS_MINIMUM", {zone: 1}):
            self.command.side_effect = [
                result(stdout="pme.lan. 3600 IN SOA dc02.pme.lan. hostmaster.pme.lan. 22 900 600 86400 3600\n")]
            self.assertTrue(testeur.resolve_dns(self.runner, zone, {("@", "SOA", stored)})[0])
            self.command.side_effect = [
                result(stdout="pme.lan. 3600 IN SOA dc02.pme.lan. hostmaster.pme.lan. 22 900 600 1 3600\n")]
            self.assertFalse(testeur.resolve_dns(self.runner, zone, {("@", "SOA", stored)})[0])

    def test_dns_floor_without_dc01_after_e16(self):
        # Lab, 16/12: after E16 the domain zone holds 20 records (37 - 18 citing DC01 + NS dc02).
        self.assertEqual(testeur.DNS_MINIMUM_SANS_DC01, {"pme.lan": 19, "_msdcs.pme.lan": 11})
        zone = "pme.lan"
        records = {(f"h{i}", "A", f"10.50.0.{i}") for i in range(20)}
        self.command.side_effect = lambda cmd, **_: result(
            stdout=f"{cmd[cmd.index('-q') + 1]} 900 IN A 10.50.0.{cmd[cmd.index('-q') + 1][1:].split('.')[0]}\n")
        self.assertFalse(testeur.resolve_dns(self.runner, zone, records)[0])
        ok, detail = testeur.resolve_dns(self.runner, zone, records, minimum=testeur.DNS_MINIMUM_SANS_DC01[zone])
        self.assertTrue(ok, detail)
        self.assertIn("minimum du plan : 19", detail)

    def test_dns_verifies_each_rdata_and_uses_absolute_owner(self):
        zone = "_msdcs.pme.lan"
        records = {("@", "NS", "dc01.pme.lan"), ("@", "NS", "dc02.pme.lan")}
        with mock.patch.object(testeur, "DNS_MINIMUM", {zone: 2}):
            correct = f"{zone}. 3600 IN NS dc01.pme.lan.\n"
            self.command.side_effect = [result(stdout=correct + f"{zone}. 3600 IN NS dc02.pme.lan.\n"),
                                        result(stdout=correct + "pme.lan. 3600 IN NS dc02.pme.lan.\n")]
            self.assertEqual(testeur.resolve_dns(self.runner, zone, records)[0], True)
            ok, detail = testeur.resolve_dns(self.runner, zone, records)
            self.assertFalse(ok)
            self.assertIn("1/2", detail)
            self.assertIn("dc02.pme.lan", detail)
        for call in self.command.call_args_list:
            self.assertEqual(call.args[0][4:11], ["poste-test", "dig", "@10.50.0.20", "-q", f"{zone}.", "-t", "NS"])

    def test_gpo_checks_inventory_ids_and_sysvol_directories(self):
        guids = ["{" + gpo["id"].upper() + "}" for gpo in self.inventory["gpos"]]
        listing = "\n".join(f"GPO          : {guid}" for guid in guids)
        directories = "\n".join(guids).lower()
        self.command.side_effect = [result(stdout=listing), result(stdout=directories),
                                    result(stdout=listing), result(stdout=directories.removesuffix(guids[-1].lower())),
                                    result(stdout=listing.replace(guids[0], "{00000000-0000-0000-0000-000000000000}")),
                                    result(stdout=directories)]
        self.assertEqual(testeur.check_gpos(self.runner, self.inventory)[0], True)
        self.assertEqual(testeur.check_gpos(self.runner, self.inventory)[0], False)
        self.assertEqual(testeur.check_gpos(self.runner, self.inventory)[0], False)

    def test_kinit_retry_stops_on_success_and_is_bounded(self):
        with mock.patch.object(testeur.time, "sleep") as sleep, mock.patch.object(testeur, "kinit") as kinit:
            kinit.side_effect = [(False, "absent"), (True, "ok")]
            self.assertEqual(testeur.wait_for_ticket(self.runner, "test-e11-compta", "FILE:/tmp/cc", "unused"),
                             (True, "ok"))
            self.assertEqual(kinit.call_count, 2)
            sleep.assert_called_once_with(2)
            sleep.reset_mock()
            kinit.reset_mock()
            kinit.side_effect = [(False, "absent")] * 4
            self.assertFalse(testeur.wait_for_ticket(self.runner, "test-e11-compta", "FILE:/tmp/cc", "unused")[0])
            self.assertEqual(kinit.call_count, 4)
            self.assertEqual(sleep.call_args_list, [mock.call(2), mock.call(4), mock.call(6)])

    def fake_lab(self, *, leftovers=(), undeletable=()):
        accounts = set(leftovers)
        operations = []

        def fake_command(argv, **kwargs):
            if argv[4:8] == ["dc02", "samba-tool", "user", "list"]:
                return result(stdout="\n".join(sorted(accounts | {"Administrator"})))
            if any("samba-tool user create" in arg for arg in argv):
                login = argv[-2]
                self.assertNotIn(login, accounts)
                self.assertTrue(kwargs["env"]["PASSWD"])
                accounts.add(login)
                operations.append(("create", login))
                return result()
            if "addmembers" in argv:
                self.assertIn(argv[-1], accounts)
                operations.append(("member", argv[-1], argv[-2]))
                return result()
            if argv[4:8] == ["dc02", "samba-tool", "user", "delete"]:
                login = argv[-1]
                operations.append(("delete", login))
                if login in undeletable:
                    return result(1, stderr="delete failed")
                accounts.remove(login)
                return result()
            if any("kinit" in arg for arg in argv):
                self.assertIn(argv[-1].split("@")[0], accounts)
                return result()
            if any("kdestroy" in arg for arg in argv):
                operations.append(("kdestroy",))
                return result()
            if "smbclient" in argv:
                cache = next(arg for arg in argv if arg.startswith("KRB5CCNAME="))
                login = cache.split("krb5cc_")[1].rsplit("_", 1)[0]
                own = next(share for share in testeur.GROUPS if testeur.account_name(share) == login)
                if "-L" in argv:
                    return result(stdout=f"Disk|{own}|\nDisk|Commun|\n")
                share = argv[-3].rsplit("/", 1)[1]
                if share not in {own, "Commun"}:
                    return result(1, stderr="tree connect failed: NT_STATUS_ACCESS_DENIED")
                return result()
            raise AssertionError(argv)

        self.command.side_effect = fake_command
        inventory = self.out / "inventaire.json"
        inventory.write_text(json.dumps(self.inventory), encoding="utf-8")
        healthy = mock.Mock(return_value=(True, "OK"))
        self.enterContext(mock.patch.multiple(testeur, INVENTORY=inventory, check_fsmo=healthy,
                                              inbound_dc02=healthy, check_gpos=healthy, check_trust=healthy,
                                              client_ready=healthy, check_clocks=healthy, check_dns=mock.Mock()))
        return accounts, operations

    def test_runbook_registration_refaire_and_successful_matrix(self):
        self.assertIs(executer.RUNBOOKS["E11"], testeur.run_e11)
        accounts, operations = self.fake_lab(leftovers=("test-e11-compta", "test-other"))
        testeur.run_e11(self.runner, refaire=True)
        self.assertEqual(accounts, {"test-other"})
        self.assertEqual(operations[0], ("delete", "test-e11-compta"))
        self.assertEqual(operations.count(("kdestroy",)), 4)
        self.assertTrue(all(check["ok"] for check in self.runner.checks))
        matrix = json.loads((self.out / "E11" / "matrice-acces.json").read_text())
        for service in matrix["services"]:
            self.assertIs(service["kerberos"], True)
            self.assertIs(service["visibilite"], True)
            for check in service["acces"].values():
                self.assertEqual(check["attendu"], check["obtenu"])
            self.assertIn(("member", service["compte"], "Tous"), operations)
        self.assertIn("réussite / réussite", (self.out / "E11" / "matrice-acces.md").read_text())
        self.assertEqual(len(self.runner.artefacts), 2)

    def test_cleanup_and_partial_matrix_on_unexpected_probe_exception(self):
        accounts, operations = self.fake_lab()
        with mock.patch.object(testeur, "smb_probe", side_effect=AssertionError("probe failed")):
            with self.assertRaisesRegex(AssertionError, "probe failed"):
                testeur.run_e11(self.runner, refaire=False)
        self.assertFalse(accounts)
        self.assertEqual(operations[-2:], [("kdestroy",), ("delete", "test-e11-commercial")])
        matrix = json.loads((self.out / "E11" / "matrice-acces.json").read_text())
        self.assertIsNone(matrix["services"][0]["visibilite"])
        self.assertTrue(any("Absence des comptes" in check["nom"] and check["ok"] for check in self.runner.checks))

    def test_delete_failure_is_reported_and_other_accounts_are_cleaned(self):
        accounts, _ = self.fake_lab(undeletable=("test-e11-commercial",))
        testeur.run_e11(self.runner, refaire=False)
        self.assertEqual(accounts, {"test-e11-commercial"})
        failed = [check["nom"] for check in self.runner.checks if not check["ok"]]
        self.assertEqual(failed, ["Suppression de test-e11-commercial", "Absence des comptes de test supprimés"])


if __name__ == "__main__":
    unittest.main()
