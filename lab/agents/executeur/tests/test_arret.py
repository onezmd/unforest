from contextlib import nullcontext, redirect_stdout
import io
import json
import subprocess
from unittest.mock import patch

import executer
import arret
from construction import FSMO_ROLES
from test_executeur import OfflineTest, REPL_JSON, REPL_TEXT


class E13Test(OfflineTest):
    def setUp(self):
        super().setUp()
        self.out = self.root / "E13"
        self.out.mkdir()
        self.decision = self.root / "go-E13.json"
        self.enterContext(patch.object(arret, "DECISION", self.decision))
        self.command = self.enterContext(patch("runner.subprocess.run", side_effect=self.lab_command))
        self.socket = self.enterContext(patch("arret.socket.create_connection", side_effect=self.connect_winrm))
        # By default WinRM is unavailable, so E13 falls back to the ACPI request handled by the fake virsh.
        self.windows = self.enterContext(patch("arret.windows_shutdown", return_value=False))
        self.enterContext(patch("testeur.check_clocks", side_effect=AssertionError("DC01 clock probe")))
        self.clock = 0
        self.shutdown_at = None
        self.shutdown_delay = 10
        self.offline = False
        self.timed_out = False
        self.snapshot = True
        self.container_stopped = None
        self.fsmo_owner = "dc02"
        self.replication_healthy = True
        self.winrm_failures = 0
        self.recovery_failures = 0
        self.started_at = None
        self.dns_failure_at = None
        self.smb_failure = False
        self.group_failure = False
        self.undeletable = None
        self.stale_srv = False
        self.accounts = set()
        self.operations = []

    def sleep(self, seconds):
        self.clock += seconds

    def runbook(self, runner=None, *, refaire=False):
        return arret.run_e13(runner or self.runner, refaire=refaire, monotonic=lambda: self.clock, sleep=self.sleep)

    def execute(self, state, *, refaire=False):
        step = {"id": "E13", "titre": "Arrêt d’essai de DC01", "agent": "migrateur"}

        def replay(runner, *, refaire):
            self.runner = runner
            return self.runbook(runner, refaire=refaire)

        with patch.object(executer, "OUT", self.root), patch.dict(executer.RUNBOOKS, E13=replay), \
                redirect_stdout(io.StringIO()):
            code = executer.execute(step, state, refaire=refaire, rapport=False)
        return code, json.loads((self.out / "resultat.json").read_text(encoding="utf-8"))

    def sign_off(self, **overrides):
        data = {"decision": "go", "approuve_par": "Élodie Martin", "date": "2026-12-14",
                "periode_observation_minutes": 10}
        self.decision.write_text(json.dumps({**data, **overrides}), encoding="utf-8")

    def connect_winrm(self, address, *, timeout):
        self.assertEqual(address, ("10.50.0.10", 5985))
        self.assertLessEqual(timeout, 3)
        self.assertIsNotNone(self.started_at)
        self.operations.append(("WinRM", self.clock))
        if self.winrm_failures:
            self.winrm_failures -= 1
            raise ConnectionRefusedError
        return nullcontext()

    def lab_command(self, cmd, **kwargs):
        self.assertEqual(kwargs["env"]["LC_ALL"], "C")
        self.assertEqual(self.runner.checks[0]["nom"], arret.SIGN_OFF)
        self.assertTrue(self.runner.checks[0]["ok"])
        returncode, output, error = 0, "", ""
        if "virsh" == cmd[0]:
            self.assertEqual(cmd[:3], arret.VIRSH)
            action, vm, *options = cmd[3:]
            self.assertEqual(vm, arret.VM)
            self.operations.append((action, self.clock))
            if action == "snapshot-list":
                self.assertEqual(options, ["--name"])
                output = "avant-fsmo\n" + ("avant-arret\n" if self.snapshot else "")
            elif action == "domstate":
                if (self.shutdown_at is not None and not self.timed_out
                        and self.clock >= self.shutdown_at + self.shutdown_delay):
                    self.offline = True
                output = "shut off\n" if self.offline else "running\n"
            elif action == "shutdown":
                self.assertEqual(options, ["--mode", "acpi"])
                self.shutdown_at = self.clock
            elif action == "start":
                self.assertNotIn("snapshot-revert", cmd)
                self.started_at = self.clock
                returncode = 0 if self.offline else 1
                self.offline = False
                self.shutdown_at = None
            else:
                self.fail(f"Commande virsh inattendue {cmd}")
        elif cmd[:4] == [*arret.PODMAN, "container"]:
            action, container = cmd[4:]
            if action == "inspect":
                output = json.dumps([{"State": {"Running": container != self.container_stopped}}])
            else:
                self.assertEqual(action, "exists")
            self.operations.append((f"{action} {container}", self.clock))
        else:
            return self.container_command(cmd, **kwargs)
        return subprocess.CompletedProcess(cmd, returncode, output, error)

    def container_command(self, cmd, **kwargs):
        index = cmd.index("exec") + 1
        self.assertEqual(cmd[index:index + 2], ["-e", "LC_ALL=C"])
        index += 2
        cache = None
        while cmd[index] == "-e":
            variable = cmd[index + 1]
            if variable.startswith("KRB5CCNAME="):
                cache = variable.split("=", 1)[1]
            index += 2
        container, tool, *args = cmd[index:]
        returncode, output, error = 0, "", ""
        if tool == "samba-tool":
            self.assertEqual(container, "dc02")
            action = " ".join(args[:2])
            self.operations.append((action, self.clock))
            if action == "fsmo show":
                output = "\n".join(f"{role} owner: CN=NTDS Settings,CN={self.fsmo_owner},DC=pme,DC=lan"
                                   for role in sorted(FSMO_ROLES))
            elif action == "drs showrepl" and "--json" in args:
                self.assertFalse(self.offline)
                if self.replication_healthy and not (self.started_at is not None and self.recovery_failures):
                    output = json.dumps(REPL_JSON)
                else:
                    output = json.dumps({**REPL_JSON, "repsFrom": []})
                    self.recovery_failures = max(0, self.recovery_failures - 1)
            elif action == "drs showrepl":
                self.assertTrue(self.offline)
                output = REPL_TEXT.replace("was successful", "failed", 2).replace("0 consecutive", "1 consecutive", 2)
            elif action == "user list":
                output = "\n".join(sorted(self.accounts | {"Administrator"}))
            elif action == "user delete":
                login = args[-1]
                if login == self.undeletable:
                    returncode = 1
                else:
                    self.accounts.remove(login)
            elif action == "group addmembers":
                self.assertIn(args[-1], self.accounts)
                self.assertIn(args[-2], arret.fichiers.GROUPS.values())
                returncode = int(self.group_failure)
            elif action == "user show":
                self.assertTrue(self.offline)
                self.assertEqual(args[-1], "julien.morel")
            else:
                self.fail(f"Commande Samba inattendue {cmd}")
        elif tool == "sh" and "samba-tool user create" in args[1]:
            self.assertTrue(self.offline)
            self.assertEqual(container, "dc02")
            login = args[-2]
            self.assertNotIn(login, self.accounts)
            self.assertNotIn(kwargs["env"]["PASSWD"], " ".join(cmd))
            self.accounts.add(login)
            self.operations.append(("user create", self.clock))
        elif tool == "dig":
            self.assertTrue(self.offline)
            self.assertEqual(container, "poste-test")
            self.assertEqual(args[0], "@10.50.0.20")
            owner, kind = args[2], args[4]
            self.operations.append((owner, self.clock))
            if kind == "A" and (self.dns_failure_at is None or self.clock < self.dns_failure_at):
                ip = "10.50.0.20" if owner == "dc02.pme.lan." else "10.50.0.30"
                output = f"{owner} 3600 IN A {ip}\n"
            elif kind == "SRV":
                port = 389 if owner.startswith("_ldap") else 88
                output = f"{owner} 3600 IN SRV 0 100 {port} DC02.PME.LAN.\n"
                if self.stale_srv:
                    output += f"{owner} 3600 IN SRV 0 100 {port} DC01.PME.LAN.\n"
        elif tool == "wbinfo":
            self.assertTrue(self.offline)
            self.assertEqual((container, args), ("fichiers", ["-t"]))
            self.operations.append(("wbinfo -t", self.clock))
        elif tool == "sh" and "kinit" in args[1]:
            self.assertTrue(self.offline)
            self.assertEqual(container, "poste-test")
            self.assertIn(args[-1].split("@")[0], self.accounts)
            self.assertTrue(kwargs["env"]["PASSWD"])
            self.operations.append(("kinit", self.clock))
        elif tool == "sh" and "kdestroy" in args[1]:
            self.assertEqual(container, "poste-test")
            self.assertEqual(cache, "FILE:" + args[-1])
            self.operations.append(("kdestroy", self.clock))
        elif tool == "smbclient":
            self.assertTrue(self.offline)
            self.assertEqual(container, "poste-test")
            self.assertIn("--use-kerberos=required", args)
            self.assertIn(f"--use-krb5-ccache={cache}", args)
            login = cache.split("krb5cc_")[1].rsplit("_", 1)[0]
            self.assertIn(login, self.accounts)
            own = next(share for share in arret.fichiers.GROUPS if arret.account_name(share) == login)
            if "-L" in args:
                self.operations.append(("smbclient -L", self.clock))
                output = f"Disk|{own}|\nDisk|Commun|\n"
            else:
                share = args[-3].rsplit("/", 1)[-1]
                self.operations.append((f"smbclient {login} {share}", self.clock))
                if share not in {own, "Commun"} or self.smb_failure:
                    returncode, error = 1, "tree connect failed: NT_STATUS_ACCESS_DENIED"
        else:
            self.fail(f"Commande de conteneur inattendue {cmd}")
        return subprocess.CompletedProcess(cmd, returncode, output, error)

    def rounds(self):
        return json.loads((self.out / "observation.json").read_text(encoding="utf-8"))

    def times(self, action):
        return [when for operation, when in self.operations if operation == action]

    def assert_rejected(self, reason):
        self.command.assert_not_called()
        self.socket.assert_not_called()
        check, = self.runner.checks
        self.assertEqual(check["nom"], arret.SIGN_OFF)
        self.assertFalse(check["ok"])
        self.assertIn(reason, check["detail"])
        self.assertFalse(list(self.out.iterdir()))

    def test_missing_sign_off_runs_no_command(self):
        self.runbook()
        self.assert_rejected("absent")

    def test_no_go_runs_no_command(self):
        self.sign_off(decision="no-go")
        self.runbook()
        self.assert_rejected("refusé")

    def test_invalid_sign_off_runs_no_command(self):
        for field, value in (("decision", "GO"), ("approuve_par", "  "), ("date", "2026-02-29"),
                             ("date", "20261214"), ("periode_observation_minutes", True),
                             ("periode_observation_minutes", 0), ("periode_observation_minutes", 1441),
                             ("periode_observation_minutes", 10.0)):
            with self.subTest(field=field, value=value):
                self.runner.checks.clear()
                self.sign_off(**{field: value})
                self.runbook()
                self.assert_rejected(field)

    def test_malformed_sign_off_runs_no_command(self):
        self.decision.write_text("{", encoding="utf-8")
        self.runbook()
        self.assert_rejected("illisible")

    def test_preconditions_stop_before_shutdown(self):
        self.sign_off()
        for flag, value, check in (("snapshot", False, "Instantané avant-arret"),
                                   ("container_stopped", "fichiers", "Conteneur fichiers en service"),
                                   ("fsmo_owner", "dc01", "Rôles FSMO sur dc02"),
                                   ("replication_healthy", False, "Réplication entrante sur dc02"),
                                   ("accounts", {"test-e11-compta"}, "Comptes temporaires disponibles")):
            with self.subTest(check=check), patch.object(self, flag, value):
                self.runner.checks.clear()
                result = self.runbook()
                self.assertIs(result, False)
                self.assertEqual(self.runner.checks[-1]["nom"], check)
                self.assertFalse(self.runner.checks[-1]["ok"])
                self.assertFalse(self.times("shutdown"))
                self.assertFalse(self.times("user delete"))

    def test_windows_shutdown_over_winrm_needs_no_acpi(self):
        def accept(runner):
            self.operations.append(("winrm shutdown", self.clock))
            self.shutdown_at = self.clock
            return True

        self.windows.side_effect = accept
        self.sign_off()
        self.runbook(refaire=True)
        self.assertTrue(all(check["ok"] for check in self.runner.checks))
        self.assertEqual(self.times("winrm shutdown"), [0])
        self.assertFalse(self.times("shutdown"))
        self.assertTrue(self.offline)

    def test_happy_path_with_three_rounds_and_one_set_of_accounts(self):
        self.assertIs(executer.RUNBOOKS["E13"], arret.run_e13)
        self.sign_off()
        self.runbook(refaire=True)
        self.assertTrue(all(check["ok"] for check in self.runner.checks))
        self.assertIn("Élodie Martin le 2026-12-14", self.runner.checks[0]["detail"])
        self.assertIn(("shutdown", 0), self.operations)
        self.assertEqual([action for action, _ in self.operations[:12]], [
            "snapshot-list", "domstate", "exists dc02", "inspect dc02", "exists fichiers", "inspect fichiers",
            "exists poste-test", "inspect poste-test", "fsmo show", "drs showrepl", "user list", "shutdown",
        ])
        self.assertEqual(self.times("dc02.pme.lan."), [10, 310, 610])
        self.assertEqual(self.times("user create"), [10] * 4)
        self.assertEqual(self.times("kinit"), [10] * 4 + [310] * 4 + [610] * 4)
        self.assertEqual(self.times("kdestroy"), self.times("kinit"))
        self.assertEqual(self.times("smbclient -L"), self.times("kinit"))
        self.assertEqual(self.times("user delete"), [610] * 4)
        self.assertEqual([action for action, _ in self.operations[-6:]], ["user delete"] * 4 + ["user list", "domstate"])
        self.assertFalse(self.accounts)
        self.assertTrue(self.offline)
        self.assertFalse(self.times("start"))
        self.socket.assert_not_called()
        rounds = self.rounds()
        self.assertEqual([row["tour"] for row in rounds], [1, 2, 3])
        for number, row in enumerate(rounds, 1):
            self.assertTrue(row["horodatage"])
            self.assertFalse(row["echecs"])
            self.assertEqual(len(row["ok"]), 32)
            self.assertTrue(all(name.startswith(f"Tour {number} ") for name in row["ok"]))
            self.assertIn("2 partition(s) en échec", row["observations"][0])
        report = (self.out / "compte-rendu-arret.md").read_text(encoding="utf-8")
        self.assertLessEqual(len(report.splitlines()), 10)
        self.assertIn("virsh start n9la-dc01", report)
        self.assertEqual([item["chemin"].split("/")[-1] for item in self.runner.artefacts],
                         ["observation.json", "observation.md", "compte-rendu-arret.md"])

    def test_shutdown_timeout_rolls_back_even_when_start_reports_already_running(self):
        self.sign_off()
        self.timed_out = True
        self.winrm_failures = 1
        self.recovery_failures = 2
        state = {}
        code, result = self.execute(state)
        self.assertEqual(code, 1)
        self.assertEqual(result["verdict"], "echec")
        self.assertEqual(state["E13"], "echec")
        self.assertEqual(self.times("start"), [300])
        self.assertEqual(self.times("WinRM"), [300, 305])
        self.assertEqual(self.times("drs showrepl"), [0, 305, 310, 315])
        self.assertFalse(self.times("user create"))
        self.assertEqual(self.rounds(), [])
        failed, = [check for check in self.runner.checks if not check["ok"]]
        self.assertEqual(failed["nom"], "Arrêt progressif de DC01")
        self.assertIn("300 s", failed["detail"])
        self.assertEqual(self.runner.checks[-1]["nom"], arret.ROLLBACK)
        self.assertTrue(self.runner.checks[-1]["ok"])

    def test_shutdown_seen_on_the_deadline_proceeds_without_rollback(self):
        self.sign_off(periode_observation_minutes=1)
        self.shutdown_delay = 300
        self.runbook()
        self.assertEqual(self.times("dc02.pme.lan."), [300, 360])
        self.assertFalse(self.times("start"))
        self.assertTrue(all(check["ok"] for check in self.runner.checks))

    def test_failed_round_starts_rollback_and_still_deletes_accounts(self):
        self.sign_off()
        self.dns_failure_at = 310
        self.runbook()
        self.assertEqual(self.times("start"), [310])
        self.assertEqual(self.times("user delete"), [310] * 4)
        self.assertLess(self.operations.index(("start", 310)), self.operations.index(("user delete", 310)))
        self.assertFalse(self.accounts)
        self.assertFalse((self.out / "compte-rendu-arret.md").exists())
        first, second = self.rounds()
        self.assertFalse(first["echecs"])
        self.assertEqual(second["echecs"], ["Tour 2 DNS dc02.pme.lan A"])
        self.assertEqual([check["nom"] for check in self.runner.checks if not check["ok"]], second["echecs"])

    def test_smb_failure_destroys_ticket_on_the_way_to_rollback(self):
        self.sign_off()
        self.smb_failure = True
        self.runbook()
        self.assertEqual(self.times("kdestroy"), [10])
        self.assertEqual(self.times("start"), [10])
        self.assertEqual(self.rounds()[0]["echecs"], ["Tour 1 test-e11-commercial → Commercial"])
        self.assertFalse(self.accounts)

    def test_stale_srv_answers_are_observations_and_last_round_runs_at_deadline(self):
        self.sign_off(periode_observation_minutes=6)
        self.stale_srv = True
        self.runbook()
        self.assertEqual(self.times("dc02.pme.lan."), [10, 310, 370])
        self.assertTrue(all(check["ok"] for check in self.runner.checks))
        for row in self.rounds():
            self.assertEqual(sum("annonce toujours dc01" in detail for detail in row["observations"]), 2)
        self.assertIn("annonce toujours dc01", (self.out / "observation.md").read_text(encoding="utf-8"))
        self.assertTrue(any("Observation" in check["detail"] and "dc01" in check["detail"]
                            for check in self.runner.checks if "SRV" in check["nom"]))

    def test_winrm_deadline_bounds_failed_rollback_and_accounts_are_cleaned(self):
        self.sign_off()
        self.smb_failure = True
        self.winrm_failures = 1000
        self.runbook()
        self.assertEqual(self.clock, 610)
        self.assertEqual(self.times("drs showrepl"), [0, 10])
        self.assertFalse(self.accounts)
        rollback = next(check for check in self.runner.checks if check["nom"] == arret.ROLLBACK)
        self.assertFalse(rollback["ok"])
        self.assertIn("600 s", rollback["detail"])

    def test_replication_deadline_bounds_failed_rollback_and_accounts_are_cleaned(self):
        self.sign_off()
        self.smb_failure = True
        self.recovery_failures = 1000
        self.runbook()
        self.assertEqual(self.clock, 130)
        self.assertFalse(self.accounts)
        rollback = next(check for check in self.runner.checks if check["nom"] == arret.ROLLBACK)
        self.assertFalse(rollback["ok"])
        self.assertIn("120 s", rollback["detail"])

    def test_partial_provisioning_is_cleaned(self):
        self.sign_off()
        self.group_failure = True
        self.runbook()
        self.assertEqual(self.times("start"), [10])
        self.assertEqual(self.times("user delete"), [10])
        self.assertFalse(self.accounts)
        self.assertEqual(self.rounds(), [])

    def test_failed_cleanup_triggers_rollback(self):
        self.sign_off(periode_observation_minutes=1)
        self.undeletable = "test-e11-commercial"
        self.runbook()
        self.assertEqual(self.times("start"), [70])
        self.assertEqual(self.accounts, {self.undeletable})
        self.assertFalse((self.out / "compte-rendu-arret.md").exists())

    def test_refaire_when_already_off_reports_failure_and_preserves_completed_state(self):
        self.sign_off()
        self.offline = True
        state = {"E13": "fait"}
        code, result = self.execute(state, refaire=True)
        self.assertEqual(code, 1)
        self.assertEqual(result["verdict"], "echec")
        self.assertEqual(state["E13"], "fait")
        self.assertIn("déjà éteint", result["checks"][-1]["detail"])
        self.assertEqual([action for action, _ in self.operations], ["snapshot-list", "domstate"])
