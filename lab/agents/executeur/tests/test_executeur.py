import io
import json
import os
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import executer
import construction
import retour_arriere
from runner import Runner
from samba import CONTEXTS, compare_dns, dns_zone_records, inbound_dc02, parse_dns, parse_drs_text, replication_status
from common import noms


SECRET = "test-password-'$\"-only"
REPL_TEXT = (
    "Default-First-Site-Name\\DC02\n==== INBOUND NEIGHBORS ====\n\n"
    + "\n".join(f"{nc}\n    Default-First-Site-Name\\DC01 via RPC\n"
                "        Last attempt @ Mon Dec 14 12:00:00 2026 UTC was successful\n"
                "        0 consecutive failure(s).\n"
                "        Last success @ Mon Dec 14 12:00:00 2026 UTC\n" for nc in sorted(CONTEXTS))
    + "\n==== OUTBOUND NEIGHBORS ====\n"
)
REPL_JSON = {
    "dsa": {"DSA": r"Default-First-Site-Name\DC02"},
    "repsFrom": [
        {
            "NC dn": nc,
            "DSA objectGUID": "10000000-0000-0000-0000-000000000001",
            "last attempt time": "Mon Dec 14 12:00:00 2026 UTC",
            "last attempt message": "was successful",
            "consecutive failures": 0,
            "last success": "Mon Dec 14 12:00:00 2026 UTC",
            "NTDS DN": "CN=NTDS Settings,CN=DC01,CN=Servers,CN=Default-First-Site-Name,CN=Sites,CN=Configuration,DC=pme,DC=lan",
            "is deleted": False,
            "DSA": r"Default-First-Site-Name\DC01",
        }
        for nc in sorted(CONTEXTS)
    ],
    "repsTo": [],
    "NTDSConnections": [],
}
DBCHECK_ERRORS = [
    f"ERROR: description not present on Deleted Objects container CN=Deleted Objects,DC={partition},DC=pme,DC=lan"
    for partition in ("DomainDnsZones", "ForestDnsZones")
]
DBCHECK_SUMMARY = "Checked 3761 objects (2 errors)\n"
LEVELS = """Forest function level: (Windows) 2012 R2
Domain function level: (Windows) 2012 R2
Lowest function level of a DC: (Windows) 2016
"""
DNS_DC01 = """
  Name=, Records=4, Children=0
    A: 10.50.0.10 (flags=600000f0, serial=22, ttl=600)
    NS: dc01.pme.lan. (flags=600000f0, serial=22, ttl=3600)
    NS: dc02.pme.lan. (flags=600000f0, serial=22, ttl=3600)
    SOA: serial=21, refresh=900, retry=600, expire=86400, minttl=3600, ns=dc01.pme.lan., email=hostmaster.pme.lan. (flags=600000f0, serial=22, ttl=3600)
  Name=_msdcs, Records=0, Children=0
  Name=_tcp, Records=0, Children=4
"""
DNS_DC02 = (DNS_DC01.replace("serial=21", "serial=31").replace("serial=22", "serial=32")
            .replace(" ttl=3600)", " ttl=1200)").replace("flags=600000f0", "flags=f0"))
DNS_TCP = """
  Name=, Records=0, Children=4
  Name=_gc, Records=1, Children=0
    SRV: dc01.pme.lan. (3268, 0, 100) (flags=f0, serial=22, ttl=600)
  Name=_kerberos, Records=1, Children=0
    SRV: dc01.pme.lan. (88, 0, 100) (flags=f0, serial=22, ttl=600)
  Name=_kpasswd, Records=1, Children=0
    SRV: dc01.pme.lan. (464, 0, 100) (flags=f0, serial=22, ttl=600)
  Name=_ldap, Records=1, Children=0
    SRV: dc02.pme.lan. (389, 0, 100) (flags=f0, serial=22, ttl=600)
"""


class OfflineTest(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(temp)
        self.enterContext(patch.dict(os.environ, {"LAB_ADMIN_PASSWORD": SECRET}))
        self.enterContext(patch("runner.subprocess.run", side_effect=AssertionError("Unexpected subprocess call")))
        self.journal = io.StringIO()
        self.runner = Runner(self.journal, self.root, "construction")


class ExecutorTest(OfflineTest):
    def setUp(self):
        super().setUp()
        self.plan_out = self.root / "architecte"
        self.out = self.root / "executeur"
        self.plan_out.mkdir()
        self.steps = [
            {"id": "E1", "agent": "construction", "titre": "Contrôles", "depend_de": [], "verification": "Deux DC"},
            {"id": "E2", "agent": "retour-arriere", "titre": "Sauvegarde", "depend_de": ["E1"], "verification": "Archives"},
            {"id": "E3", "agent": "migrateur", "titre": "FSMO", "depend_de": ["E2"], "verification": "Rôles"},
        ]
        (self.plan_out / "plan-cible.json").write_text(json.dumps({"etapes": self.steps}))
        self.e1, self.e2 = Mock(), Mock()
        self.enterContext(patch.multiple(executer, PLAN_OUT=self.plan_out, OUT=self.out,
                                         RUNBOOKS={"E1": self.e1, "E2": self.e2}))
        self.stdout = self.enterContext(redirect_stdout(io.StringIO()))
        self.stderr = self.enterContext(redirect_stderr(io.StringIO()))

    def approve(self):
        executer.architecte.approve(self.plan_out, "test")

    def state(self, **steps):
        self.out.mkdir(exist_ok=True)
        executer.write_json_atomic(self.out / "etat.json", steps)

    def test_refuses_missing_or_stale_approval(self):
        self.assertEqual(executer.main(["--etape", "E1"]), 1)
        self.approve()
        with (self.plan_out / "plan-cible.json").open("a") as plan:
            plan.write("\n")
        self.assertEqual(executer.main(["--etape", "E1"]), 1)
        self.e1.assert_not_called()
        self.assertFalse(self.out.exists())

    def test_refuses_unmet_dependency(self):
        self.approve()
        self.state(E1="echec")
        self.assertEqual(executer.main(["--etape", "E2"]), 1)
        self.assertIn("Dépendances à terminer : E1", self.stderr.getvalue())
        self.e2.assert_not_called()

    def test_refuses_completed_step_until_refaire(self):
        self.approve()
        self.state(E1="fait")
        self.assertEqual(executer.main(["--etape", "E1"]), 1)
        self.e1.assert_not_called()
        self.e1.side_effect = lambda runner, **_: runner.record("Probe", True, "OK")
        self.assertEqual(executer.main(["--etape", "E1", "--refaire"]), 0)
        self.assertTrue(self.e1.call_args.kwargs["refaire"])

    def test_unimplemented_step_and_status_table(self):
        self.approve()
        self.state(E1="fait", E2="echec")
        self.assertEqual(executer.main(["--etape", "E3"]), 1)
        self.assertIn("pas encore de runbook", self.stderr.getvalue())
        self.assertEqual(executer.main(["--etat"]), 0)
        self.assertIn("E1\tfait\nE2\techec\nE3\tà faire", self.stdout.getvalue())

    def test_failed_check_controls_verdict_even_if_report_succeeds(self):
        self.approve()

        def verify(runner, **_):
            runner.record("Contrôle 1", True, "OK")
            runner.record("Contrôle 2", False, "Erreur avec " + SECRET)

        self.e1.side_effect = verify
        with patch.object(executer.llm, "ask_claude", return_value=("A\nB\nC\nD\nE", {})) as claude:
            self.assertEqual(executer.main(["--etape", "E1", "--rapport"]), 1)
        result = json.loads((self.out / "E1" / "resultat.json").read_text())
        self.assertEqual(result["verdict"], "echec")
        self.assertEqual([item["ok"] for item in result["checks"]], [True, False])
        self.assertEqual(executer.read_state(self.out), {"E1": "echec"})
        self.assertIn("Deux DC", claude.call_args.args[1])
        self.assertNotIn(SECRET, claude.call_args.args[1])
        self.assertEqual((self.out / "E1" / "compte-rendu.md").read_text(), "A\nB\nC\nD\nE\n")
        events = [json.loads(line) for line in (self.out / "events.jsonl").read_text().splitlines()]
        self.assertEqual([event["state"] for event in events], ["start", "check", "check", "error"])
        self.assertEqual({event["agent"] for event in events}, {"construction"})

    def test_report_failure_does_not_change_success(self):
        self.approve()
        self.e1.side_effect = lambda runner, **_: runner.record("Probe", True, "OK")
        with patch.object(executer.llm, "ask_claude", side_effect=RuntimeError(SECRET)):
            self.assertEqual(executer.main(["--etape", "E1", "--rapport"]), 0)
        self.assertEqual(executer.read_state(self.out), {"E1": "fait"})
        self.assertFalse((self.out / "E1" / "compte-rendu.md").exists())
        self.assertNotIn(SECRET, (self.out / "E1" / "journal.txt").read_text())

    def test_state_write_atomically_replaces_existing_file(self):
        self.state(E1="echec")
        path = self.out / "etat.json"
        replace = Path.replace

        def publish(source, target):
            self.assertNotEqual(source, target)
            self.assertEqual(source.parent, target.parent)
            self.assertEqual(json.loads(target.read_text()), {"E1": "echec"})
            self.assertEqual(json.loads(source.read_text()), {"E1": "fait"})
            return replace(source, target)

        with patch.object(Path, "replace", autospec=True, side_effect=publish) as swap:
            self.state(E1="fait")
        swap.assert_called_once()
        self.assertEqual(executer.read_state(self.out), {"E1": "fait"})
        self.assertEqual(list(self.out.iterdir()), [path])


class ChecksTest(OfflineTest):
    def test_command_environment_and_password_redaction(self):
        output = subprocess.CompletedProcess([], 0, "x" * 2000 + SECRET + "y" * 3000, SECRET)
        with patch("runner.subprocess.run", return_value=output) as command:
            self.runner.run(["sudo", "-n", "--preserve-env=PASSWD", "podman", "exec", "-e", "PASSWD"],
                            env_secret=True, timeout=1)
        cmd = command.call_args.args[0]
        env = command.call_args.kwargs["env"]
        self.assertNotIn(SECRET, " ".join(cmd))
        self.assertEqual(env["PASSWD"], SECRET)
        self.assertNotIn("LAB_ADMIN_PASSWORD", env)
        journal = self.journal.getvalue()
        self.assertNotIn(SECRET, journal)
        self.assertIn("[MASQUÉ]", journal)
        self.assertIn("Exit: 0", journal)
        self.assertIn("sortie tronquée", journal)

    def test_dns_ignores_metadata_and_soa_serial_and_reports_a_real_diff(self):
        left, left_branches = parse_dns(DNS_DC01)
        right, right_branches = parse_dns(DNS_DC02)
        self.assertEqual(left, right)
        self.assertEqual(left_branches, {"_tcp"})
        self.assertEqual(left_branches, right_branches)
        changed_soa, _ = parse_dns(DNS_DC02.replace("minttl=3600", "minttl=1200"))
        self.assertFalse(compare_dns(left, changed_soa)[0])
        tcp, _ = parse_dns(DNS_TCP, "_tcp")
        changed, _ = parse_dns(DNS_TCP.replace("dc02.pme.lan", "other.pme.lan"), "_tcp")
        left.update(tcp)
        changed.update(right)
        ok, detail = compare_dns(left, changed)
        self.assertFalse(ok)
        self.assertIn("DC01 seulement : _ldap._tcp SRV dc02.pme.lan", detail)
        self.assertIn("DC02 seulement : _ldap._tcp SRV other.pme.lan", detail)
        with self.assertRaises(ValueError):
            parse_dns(DNS_DC01.replace("Records=4", "Records=5"))

    def test_dns_queries_to_depth_four_and_reports_an_unexpanded_deeper_branch(self):
        names = ["@", "a", "b.a", "c.b.a", "d.c.b.a"]
        levels = ["Name=, Records=0, Children=1\n" + f"Name={label}, Records=0, Children=1\n"
                  for label in "abcd"]
        leaf = "Name=, Records=1, Children=0\nA: 10.50.0.10 (flags=f0, serial=22, ttl=600)\n"
        for depth_exceeded in (False, True):
            with self.subTest(depth_exceeded=depth_exceeded):
                last = "Name=e, Records=0, Children=1\n" if depth_exceeded else leaf
                replies = [subprocess.CompletedProcess([], 0, reply, "") for reply in [*levels, last]]
                with patch("runner.subprocess.run", side_effect=replies) as command:
                    if depth_exceeded:
                        with self.assertRaisesRegex(ValueError, r"e\.d\.c\.b\.a"):
                            dns_zone_records(self.runner, "10.50.0.10", "pme.lan")
                    else:
                        self.assertEqual(dns_zone_records(self.runner, "10.50.0.10", "pme.lan"),
                                         {("d.c.b.a", "A", "10.50.0.10")})
                self.assertEqual([call.args[0][-4] for call in command.call_args_list], names)

    def test_drs_text_requires_all_contexts_and_checks_health(self):
        self.assertTrue(replication_status(parse_drs_text(REPL_TEXT))[0])
        self.assertFalse(replication_status(parse_drs_text(REPL_TEXT.replace("0 consecutive", "1 consecutive", 1)))[0])
        self.assertFalse(replication_status(parse_drs_text(REPL_TEXT.replace("was successful", "failed", 1)))[0])
        self.assertFalse(replication_status(parse_drs_text(REPL_TEXT.replace("\\DC01 via", "\\DC02 via", 1)))[0])

    def test_drs_json_and_text_fallback(self):
        rows = REPL_JSON["repsFrom"]
        cases = (
            ("healthy", rows, True), ("missing", rows[1:], False), ("extra", [*rows, rows[0]], False),
            ("failure", [{**rows[0], "consecutive failures": 1}, *rows[1:]], False),
        )
        for label, reps_from, expected in cases:
            with self.subTest(label=label):
                reply = subprocess.CompletedProcess([], 0, json.dumps({**REPL_JSON, "repsFrom": reps_from}), "")
                with patch("runner.subprocess.run", return_value=reply) as command:
                    self.assertEqual(inbound_dc02(self.runner)[0], expected)
                    command.assert_called_once()
        unsupported = subprocess.CompletedProcess([], 2, "", "Unknown option --json")
        text = subprocess.CompletedProcess([], 0, REPL_TEXT, "")
        with patch("runner.subprocess.run", side_effect=[unsupported, text]):
            self.assertTrue(inbound_dc02(self.runner)[0])

    def test_repadmin_checks_only_dc02_and_requires_all_contexts(self):
        rows = [{"Source DSA": "DC02", "Naming Context": nc, "Number of Failures": "0"} for nc in sorted(CONTEXTS)]
        rows.append({**rows[0], "Source DSA": "DC01", "Number of Failures": "5"})
        with patch.object(construction, "run_ps_in_memory", return_value=(json.dumps(rows).encode(), b"", 0)) as winrm:
            self.assertTrue(construction.inbound_dc01(self.runner)[0])
        self.assertIn("@(repadmin /showrepl dc01 /csv | ConvertFrom-Csv", winrm.call_args.args[0])
        with patch.object(construction, "run_ps_in_memory", return_value=(json.dumps(rows[1:]).encode(), b"", 0)):
            self.assertFalse(construction.inbound_dc01(self.runner)[0])

    def test_e1_runs_dbcheck_without_fix(self):
        with patch("runner.subprocess.run", return_value=subprocess.CompletedProcess([], 0, "Checked 42 objects (0 errors)\n", "")) as command:
            self.assertTrue(construction.dbcheck(self.runner)[0])
        self.assertEqual(command.call_args.args[0][-2:], ["dbcheck", "--cross-ncs"])
        self.assertNotIn("--fix", command.call_args.args[0])

    def test_dbcheck_allows_only_the_two_known_deleted_objects_errors(self):
        good = subprocess.CompletedProcess([], 2, f"{DBCHECK_ERRORS[0]}\n{DBCHECK_SUMMARY}", DBCHECK_ERRORS[1])
        with patch("runner.subprocess.run", return_value=good):
            ok, detail = construction.dbcheck(self.runner)
        self.assertTrue(ok, detail)
        self.assertEqual(detail.count("benign (Windows-created container, fix needs a human decision)"), 2)

        cases = (
            ("unexpected", "ERROR: corrupt object"),
            ("wrong partition", DBCHECK_ERRORS[1].replace("ForestDnsZones", "OtherDnsZones")),
            ("extra text", DBCHECK_ERRORS[1] + " and corrupt object"),
            ("missing error", ""),
        )
        for label, error in cases:
            with self.subTest(label=label):
                bad = subprocess.CompletedProcess([], 1, f"{DBCHECK_ERRORS[0]}\n{DBCHECK_SUMMARY}", error)
                with patch("runner.subprocess.run", return_value=bad):
                    ok, detail = construction.dbcheck(self.runner)
                self.assertFalse(ok, detail)
                if error:
                    self.assertIn(error, detail)

    def test_e1_runs_all_read_only_probes(self):
        owners = "\n".join(f"{role} owner: {REPL_JSON['repsFrom'][0]['NTDS DN']}" for role in (
            "SchemaMasterRole", "InfrastructureMasterRole", "RidAllocationMasterRole", "PdcEmulationMasterRole",
            "DomainNamingMasterRole", "DomainDnsZonesMasterRole", "ForestDnsZonesMasterRole",
        ))
        replies = [
            'PRETTY_NAME="Debian GNU/Linux 13 (trixie)"\n', "Version 4.22.6\n", json.dumps(REPL_JSON),
            "\n".join(DBCHECK_ERRORS) + "\n" + DBCHECK_SUMMARY, LEVELS, owners,
            DNS_DC01, DNS_TCP, DNS_DC02, DNS_TCP, DNS_DC01, DNS_TCP, DNS_DC02, DNS_TCP,
        ]
        rows = [{"Source DSA": "DC02", "Naming Context": nc, "Number of Failures": "0"} for nc in CONTEXTS]
        with (
            patch("runner.subprocess.run", side_effect=[subprocess.CompletedProcess([], 1 if "Checked" in reply else 0,
                                                                                    reply, "")
                                                       for reply in replies]) as command,
            patch.object(construction, "run_ps_in_memory", return_value=(json.dumps(rows).encode(), b"", 0)),
        ):
            construction.run_e1(self.runner, refaire=False)
        self.assertEqual(len(self.runner.checks), 9)
        self.assertTrue(all(check["ok"] for check in self.runner.checks), self.runner.checks)
        details = {check["nom"]: check["detail"] for check in self.runner.checks}
        self.assertIn("Lowest function level of a DC : (Windows) 2016", details["Niveaux fonctionnels"])
        self.assertEqual(details["Détenteurs FSMO"].count("CN=NTDS Settings,CN=DC01"), 7)
        dns_calls = command.call_args_list[-8:]
        self.assertEqual([call.args[0][-6:-2] for call in dns_calls], [
            [server, zone, name, "ALL"] for zone in ("pme.lan", "_msdcs.pme.lan")
            for server in ("10.50.0.10", "10.50.0.20") for name in ("@", "_tcp")
        ])

    def test_e2_refuses_low_space_without_side_effects(self):
        out = subprocess.CompletedProcess([], 0, f"Avail\n{retour_arriere.MIN_FREE - 1}\n", "")
        with patch("runner.subprocess.run", return_value=out) as command:
            retour_arriere.run_e2(self.runner, refaire=False)
        command.assert_called_once()
        self.assertEqual(command.call_args.args[0][0], "df")
        self.assertFalse(self.runner.checks[0]["ok"])

    def test_e2_refuses_existing_snapshot_without_refaire(self):
        replies = [subprocess.CompletedProcess([], 0, f"Avail\n{retour_arriere.MIN_FREE}\n", ""),
                   subprocess.CompletedProcess([], 0, "source-propre\navant-fsmo\n", "")]
        with patch("runner.subprocess.run", side_effect=replies) as command:
            retour_arriere.run_e2(self.runner, refaire=False)
        self.assertEqual(command.call_count, 2)
        self.assertFalse(self.runner.checks[-1]["ok"])

    def test_e2_restarts_and_checks_dc02_even_if_tar_fails(self):
        commands = []

        def command(args, **kwargs):
            commands.append(args)
            if args[:3] == ["sudo", "-n", "tar"]:
                return subprocess.CompletedProcess(args, 2, "", "simulated tar failure")
            return subprocess.CompletedProcess(args, 0, REPL_TEXT, "")

        with patch("runner.subprocess.run", side_effect=command):
            with self.assertRaisesRegex(RuntimeError, "Code 2"):
                retour_arriere.exact_backup(self.runner, self.root / "dc02-data.tar")
        self.assertEqual([args[3] for args in commands], ["stop", "--xattrs", "start", "exec"])
        self.assertTrue(self.runner.checks[-1]["ok"])

    def test_e2_refaire_builds_and_checks_all_artifacts(self):
        commands, installed = [], {}

        def command(args, **kwargs):
            commands.append(args)
            output = ""
            if args[0] == "df":
                output = f"Avail\n{retour_arriere.MIN_FREE}\n"
            elif args[:3] == retour_arriere.VIRSH:
                output = {"domstate": "running\n", "snapshot-list": "source-propre\navant-fsmo\n"}.get(args[3], "")
            elif "backup" in args:
                self.assertEqual(kwargs["env"]["PASSWD"], SECRET)
                self.assertNotIn(SECRET, " ".join(args))
            elif "find" in args:
                output = "samba-backup-2026.tar.bz2\n"
            elif "showrepl" in args:
                output = REPL_TEXT
            elif args[2] == "sha256sum":
                output = "a" * 64 + "  " + args[-1] + "\n"
            elif args[2] == "stat":
                output = "42\n"
            elif args[2:4] in (["tar", "-tf"], ["tar", "-tjf"]):
                output = "sample-file\n"
            elif args[2] == "nft":
                output = "table inet filter {}\n"
            elif args[2] == "install":
                installed[Path(args[-1]).name] = (args[4], Path(args[-2]).read_text())
            return subprocess.CompletedProcess(args, 0, output, "")

        with patch("runner.subprocess.run", side_effect=command):
            retour_arriere.run_e2(self.runner, refaire=True)
        self.assertTrue(all(check["ok"] for check in self.runner.checks), self.runner.checks)
        self.assertEqual([Path(item["chemin"]).name for item in self.runner.artefacts],
                         ["dc02-online.tar.bz2", "dc02-data.tar", "nft-ruleset.txt", "restaurer.sh"])
        actions = [args[3] for args in commands if args[:3] == retour_arriere.VIRSH]
        self.assertLess(actions.index("snapshot-delete"), actions.index("snapshot-create-as"))
        self.assertEqual(installed["nft-ruleset.txt"], ("600", "table inet filter {}\n"))
        mode, script = installed["restaurer.sh"]
        self.assertEqual(mode, "700")
        self.assertIn(f"snapshot-revert {noms.VM} avant-fsmo --running", script)
        self.assertIn("a" * 64 + "  dc02-data.tar", script)
        self.assertTrue(any(args[2:4] == ["bash", "-n"] for args in commands))


if __name__ == "__main__":
    unittest.main()
