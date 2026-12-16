from contextlib import nullcontext, redirect_stdout
import io
import json
import re
import signal
import subprocess
from unittest.mock import patch

import executer
import arret
from construction import FSMO_ROLES
from test_executeur import OfflineTest, REPL_JSON, REPL_TEXT
from common import noms


NAMING_CONTEXTS = (
    "DC=pme,DC=lan", "CN=Configuration,DC=pme,DC=lan", "CN=Schema,CN=Configuration,DC=pme,DC=lan",
    "DC=DomainDnsZones,DC=pme,DC=lan", "DC=ForestDnsZones,DC=pme,DC=lan",
)
SHOWREPL_ERROR = "ERROR(<class 'samba.drs_utils.drsException'>): DRS connection to dc02.pme.lan failed"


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
        self.repadmin = self.enterContext(patch("arret.run_ps_in_memory", side_effect=self.replicate_windows))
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
        self.resolv_conf = "# nameserver 10.50.0.10\nnameserver 10.50.0.20\n"
        self.dns_forwarder = "10.50.0.100\n"
        self.round_showrepl = "json"
        self.winrm_failures = 0
        self.recovery_failures = 0
        self.recovery_requires_forcing = False
        self.samba_replicated = []
        self.windows_replicated = set()
        self.windows_replication_codes = {}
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

    def replicate_windows(self, script):
        self.assertIsNotNone(self.started_at)
        self.assertFalse(self.offline)
        contexts = re.findall(r"(?m)^repadmin /replicate dc01 dc02 '([^']+)' /force$", script)
        self.assertTrue(contexts)
        self.assertLessEqual(set(contexts), set(NAMING_CONTEXTS))
        self.assertLessEqual(set(contexts), set(self.samba_replicated))
        self.operations.append(("repadmin", self.clock))
        output = []
        for nc in contexts:
            code = self.windows_replication_codes.pop(nc, 0)
            if code == 0:
                self.windows_replicated.add(nc)
            output.append(f"E13|{nc}|{code}")
        return "\n".join(output).encode("utf-8"), b"", int(any(not row.endswith("|0") for row in output))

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
            elif action == "drs showrepl" and self.offline:
                if self.round_showrepl == "failure" or (self.round_showrepl == "text" and "--json" in args):
                    returncode, error = 255, SHOWREPL_ERROR + "\nAdditional diagnostics"
                elif self.round_showrepl == "malformed":
                    output = "unparseable"
                elif "--json" in args:
                    rows = [{**row, "consecutive failures": 1} if index < 2 else row
                            for index, row in enumerate(REPL_JSON["repsFrom"])]
                    output = json.dumps({**REPL_JSON, "repsFrom": rows})
                else:
                    output = REPL_TEXT.replace("was successful", "failed", 2).replace("0 consecutive", "1 consecutive", 2)
            elif action == "drs showrepl" and "--json" in args:
                recovered = self.started_at is None or (
                    not self.recovery_failures and (
                        not self.recovery_requires_forcing or self.windows_replicated == set(NAMING_CONTEXTS)
                    )
                )
                if self.replication_healthy and recovered:
                    output = json.dumps(REPL_JSON)
                else:
                    output = json.dumps({**REPL_JSON, "repsFrom": []})
                    self.recovery_failures = max(0, self.recovery_failures - 1)
            elif action == "drs replicate":
                self.assertIsNotNone(self.started_at)
                self.assertFalse(self.offline)
                self.assertEqual(args[2:4], ["dc02", "dc01.pme.lan"])
                self.assertEqual(args[5:], ["-U", r"PME\administrator"])
                self.assertIn("--preserve-env=PASSWD", cmd)
                self.assertIn("PASSWD", cmd)
                self.assertEqual(kwargs["env"]["PASSWD"], self.runner.password)
                self.assertNotIn(self.runner.password, " ".join(cmd))
                self.assertIn(args[4], NAMING_CONTEXTS)
                self.samba_replicated.append(args[4])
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
        elif tool in {"cat", "testparm"}:
            self.assertEqual(container, "dc02")
            self.assertFalse(self.offline)
            self.operations.append((tool, self.clock))
            if tool == "cat":
                self.assertEqual(args, ["/etc/resolv.conf"])
                output = self.resolv_conf
            else:
                self.assertEqual(args, ["-s", "--parameter-name=dns forwarder"])
                output = self.dns_forwarder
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

    def test_dns_dependency_stops_before_shutdown_and_account_creation(self):
        self.sign_off()
        for resolver, forwarder in ((True, False), (False, True), (True, True)):
            with self.subTest(resolver=resolver, forwarder=forwarder):
                self.resolv_conf = "  nameserver\t10.50.0.10 # DC01\n" if resolver else "nameserver 10.50.0.20\n"
                self.dns_forwarder = "10.50.0.1 10.50.0.10:53\n" if forwarder else "10.50.0.100\n"
                self.runner.checks.clear()
                self.assertFalse(self.runbook())
                check = self.runner.checks[-1]
                self.assertEqual(check["nom"], arret.DNS_INDEPENDENCE)
                self.assertFalse(check["ok"])
                self.assertEqual("/etc/resolv.conf (nameserver 10.50.0.10)" in check["detail"], resolver)
                self.assertEqual("smb.conf (dns forwarder = 10.50.0.10)" in check["detail"], forwarder)
                self.windows.assert_not_called()
                self.assertFalse(self.times("shutdown"))
                self.assertFalse(self.times("user create"))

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
        self.assertEqual([action for action, _ in self.operations[:14]], [
            "snapshot-list", "domstate", "exists dc02", "inspect dc02", "exists fichiers", "inspect fichiers",
            "exists poste-test", "inspect poste-test", "fsmo show", "drs showrepl", "cat", "testparm", "user list",
            "shutdown",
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
        self.assertIn(f"virsh start {noms.VM}", report)
        self.assertEqual([item["chemin"].split("/")[-1] for item in self.runner.artefacts],
                         ["observation.json", "observation.md", "compte-rendu-arret.md"])

    def test_showrepl_failure_during_round_is_an_observation(self):
        self.sign_off(periode_observation_minutes=1)
        self.round_showrepl = "failure"
        code, result = self.execute({})
        self.assertEqual(code, 0)
        self.assertEqual(result["verdict"], "fait")
        self.assertEqual(self.times("drs showrepl"), [0, 10, 10, 70, 70])
        for row in self.rounds():
            self.assertEqual(row["observations"], [f"Réplication : lecture impossible (code 255 : {SHOWREPL_ERROR})"])
            self.assertFalse(row["echecs"])
        self.assertFalse(self.times("start"))

    def test_malformed_showrepl_during_round_is_an_observation(self):
        self.sign_off(periode_observation_minutes=1)
        self.round_showrepl = "malformed"
        self.runbook()
        self.assertTrue(all(check["ok"] for check in self.runner.checks))
        for row in self.rounds():
            self.assertEqual(row["observations"], [
                "Réplication : lecture impossible (code 0 : Section INBOUND NEIGHBORS introuvable.)"
            ])

    def test_showrepl_falls_back_to_text_during_round(self):
        self.sign_off(periode_observation_minutes=1)
        self.round_showrepl = "text"
        self.runbook()
        self.assertTrue(all(check["ok"] for check in self.runner.checks))
        self.assertEqual(self.times("drs showrepl"), [0, 10, 10, 70, 70])
        for row in self.rounds():
            self.assertIn("2 partition(s) en échec", row["observations"][0])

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

    def test_rollback_forces_all_partitions_in_both_directions(self):
        self.sign_off()
        self.smb_failure = True
        self.recovery_requires_forcing = True
        self.runbook()
        self.assertEqual(self.samba_replicated, list(NAMING_CONTEXTS))
        self.repadmin.assert_called_once()
        self.assertEqual(self.windows_replicated, set(NAMING_CONTEXTS))
        self.assertIn("$ WinRM DC01 (PowerShell en mémoire)", self.journal.getvalue())
        self.assertIn("Exit: 0\nstdout:\nE13|DC=pme,DC=lan|0", self.journal.getvalue())
        rollback = next(check for check in self.runner.checks if check["nom"] == arret.ROLLBACK)
        self.assertTrue(rollback["ok"])
        outcomes = " / ".join(f"{nc} (code 0)" for nc in NAMING_CONTEXTS)
        self.assertIn(f"DC01 → dc02 : {outcomes} | dc02 → DC01 : {outcomes}", rollback["detail"])

    def test_rollback_retries_failed_repadmin_partition(self):
        self.sign_off()
        self.smb_failure = True
        self.recovery_requires_forcing = True
        configuration = NAMING_CONTEXTS[1]
        self.windows_replication_codes[configuration] = 8524
        self.runbook()
        self.assertEqual(self.samba_replicated, list(NAMING_CONTEXTS))
        self.assertEqual(self.times("repadmin"), [10, 15])
        self.assertIn(f"E13|{configuration}|8524", self.journal.getvalue())
        self.assertEqual(self.repadmin.call_args.args[0].count("repadmin /replicate"), 1)
        self.assertIn(f"'{configuration}'", self.repadmin.call_args.args[0])
        rollback = next(check for check in self.runner.checks if check["nom"] == arret.ROLLBACK)
        self.assertTrue(rollback["ok"])

    def test_rollback_reports_winrm_failure_and_uses_inbound_replication(self):
        self.sign_off()
        self.smb_failure = True
        self.repadmin.side_effect = RuntimeError("connexion WinRM interrompue")
        self.runbook()
        self.assertEqual(self.clock, 130)
        self.assertFalse(self.accounts)
        self.assertGreater(self.repadmin.call_count, 1)
        rollback = next(check for check in self.runner.checks if check["nom"] == arret.ROLLBACK)
        self.assertTrue(rollback["ok"])
        self.assertIn("connexion WinRM interrompue", rollback["detail"])
        self.assertIn("5/5 contextes attendus", rollback["detail"])

    def test_rollback_retries_after_winrm_times_out_and_keeps_the_error(self):
        self.sign_off()
        self.smb_failure = True
        self.recovery_requires_forcing = True
        original_handler = signal.getsignal(signal.SIGALRM)

        def delayed(script):
            if self.repadmin.call_count == 1:
                self.assertGreater(signal.getitimer(signal.ITIMER_REAL)[0], 0)
                signal.raise_signal(signal.SIGALRM)
            return self.replicate_windows(script)

        self.repadmin.side_effect = delayed
        self.runbook()
        self.assertEqual(self.repadmin.call_count, 2)
        self.assertEqual(self.clock, 15)
        self.assertEqual(signal.getsignal(signal.SIGALRM), original_handler)
        self.assertEqual(signal.getitimer(signal.ITIMER_REAL), (0, 0))
        rollback = next(check for check in self.runner.checks if check["nom"] == arret.ROLLBACK)
        self.assertTrue(rollback["ok"])
        self.assertIn("délai WinRM de 30 s dépassé", rollback["detail"])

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
