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
import fichiers  # noqa: E402
from runner import Runner  # noqa: E402

ADMIN_SECRET = 'admin-test-$"secret'
USER_SECRET = 'user-test-$"secret'
SECRETS = {"LAB_ADMIN_PASSWORD": ADMIN_SECRET, "LAB_USER_PASSWORD": USER_SECRET}
MAC = "12:34:56:78:9a:bc"
ARP = f"Unicast reply from {fichiers.IP} [{MAC.upper()}] 0.123ms\n"
ACL = "D:P(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)(A;OICI;0x1301bf;;;S-1-5-21-1-2-3-1101)"


def container(running=True):
    return [{
        "State": {"Running": running},
        "ImageName": f"localhost/{fichiers.IMAGE}:latest",
        "Config": {"Hostname": fichiers.NAME},
        "Mounts": [{"Source": f"{fichiers.DATA}/{name}", "Destination": target}
                   for name, target in fichiers.MOUNTS.items()],
        "NetworkSettings": {"Networks": {fichiers.NETWORK: {"IPAddress": fichiers.IP, "MacAddress": MAC}}},
    }]


class FakeRunner:
    def __init__(self):
        self.checks = []
        self.run = mock.Mock(side_effect=AssertionError("Commande inattendue"))

    def record(self, name, ok, detail):
        self.checks.append((name, bool(ok), detail))

    def inspect(self, name, probe):
        try:
            ok, detail = probe()
        except (OSError, ValueError, RuntimeError) as error:
            ok, detail = False, str(error)
        self.record(name, ok, detail)
        return ok

    def log(self, text):
        pass

    def output(self, *args):
        pass


def result(args=(), status=0, stdout="", stderr=""):
    return subprocess.CompletedProcess(args, status, stdout, stderr)


class FilesTests(unittest.TestCase):
    def setUp(self):
        self.runner = FakeRunner()
        self.enterContext(mock.patch.dict(os.environ, SECRETS))
        self.enterContext(mock.patch("runner.subprocess.run", side_effect=AssertionError("Sous-processus inattendu")))

    def test_e6_replication_gate_stops_before_changes(self):
        with mock.patch.object(fichiers, "inbound_dc02", return_value=(False, "2 échecs")):
            fichiers.run_e6(self.runner, refaire=True)
        self.runner.run.assert_not_called()
        self.assertFalse(self.runner.checks[-1][1])

    def test_e6_occupied_ip_stops_before_changes(self):
        self.runner.run.side_effect = [result(status=1), result(stdout=f"{fichiers.IP} replies")]
        with mock.patch.object(fichiers, "inbound_dc02", return_value=(True, "ok")):
            fichiers.run_e6(self.runner, refaire=False)
        self.assertEqual([call.args[0] for call in self.runner.run.call_args_list], [
            [*fichiers.PODMAN, "container", "exists", "fichiers"], ["ping", "-c1", "-W1", fichiers.IP],
        ])
        self.assertFalse(self.runner.checks[-1][1])

    def test_arp_rejects_another_mac_even_when_our_container_responds(self):
        self.runner.run.side_effect = None
        self.runner.run.return_value = result(stdout=ARP + f"Unicast reply from {fichiers.IP} [21:43:65:87:A9:CB]\n")
        self.assertFalse(fichiers.unique_ip(self.runner, container()[0])[0])

    def test_arp_waits_for_a_container_that_has_just_started(self):
        self.runner.run.side_effect = [result(status=1), result(status=1), result(stdout=ARP)]
        pause = mock.Mock()
        self.assertTrue(fichiers.unique_ip(self.runner, container()[0], pause=pause)[0])
        self.assertEqual(self.runner.run.call_count, 3)
        self.assertEqual(pause.call_count, 2)

    def test_arp_gives_up_when_nothing_ever_answers(self):
        self.runner.run.side_effect = None
        self.runner.run.return_value = result(status=1)
        pause = mock.Mock()
        self.assertFalse(fichiers.unique_ip(self.runner, container()[0], attempts=3, pause=pause)[0])
        self.assertEqual(self.runner.run.call_count, 3)

    def test_dns_waits_for_the_restarted_container_network(self):
        unreachable = result(status=9, stdout=";; communications error to 10.50.0.20#53: host unreachable\n")
        self.runner.run.side_effect = [unreachable, result(stdout=f"{fichiers.IP}\n")]
        pause = mock.Mock()
        self.assertTrue(fichiers.dns_resolves(self.runner, pause=pause)[0])
        self.assertEqual(pause.call_count, 1)

    def test_e6_refaire_leaves_a_foreign_container_alone(self):
        info = container()
        info[0]["Mounts"] = None
        self.runner.run.side_effect = [result(), result(stdout=json.dumps(info))]
        with mock.patch.object(fichiers, "inbound_dc02", return_value=(True, "ok")):
            fichiers.run_e6(self.runner, refaire=True)
        self.assertEqual(self.runner.run.call_count, 2)
        self.assertFalse(self.runner.checks[-1][1])

    def test_e6_refaire_leaves_then_removes_and_rejoins(self):
        def command(args, **kwargs):
            if args[:5] == [*fichiers.PODMAN, "container", "inspect"]:
                return result(args, stdout=f"{fichiers.MEMORY}\n" if "--format" in args else json.dumps(container()))
            if "arping" in args:
                return result(args, stdout=ARP)
            if args[-3:] == ["net", "ads", "testjoin"]:
                return result(args, status=0 if leave_test.call_count == 0 else 1)
            if "leave" in args:
                leave_test()
                self.assertTrue(kwargs["env_secret"])
            if "join" in args:
                self.assertTrue(kwargs["env_secret"])
                self.assertIn(fichiers.ADMIN, args)
                self.assertIn("--no-dns-updates", args)
            if "dns" in args:
                self.assertIn("query", args)
                return result(args, stdout=f"A: {fichiers.IP} (flags=f0, serial=9, ttl=900)\n")
            if "dig" in args:
                return result(args, stdout=f"{fichiers.IP}\n")
            if args[-2:] == ["wbinfo", "-g"]:
                return result(args, stdout="\n".join(rf"PME\{group}" for group in fichiers.GROUPS.values()))
            if "getent" in args:
                return result(args, stdout=r"PME\direction:x:11100:PME\alice" + "\n")
            return result(args)

        leave_test = mock.Mock()
        self.runner.run.side_effect = command
        with mock.patch.object(fichiers, "inbound_dc02", return_value=(True, "ok")):
            fichiers.run_e6(self.runner, refaire=True)
        calls = [call.args[0] for call in self.runner.run.call_args_list]
        lifecycle = [word for args in calls for word in ("leave", "rm", "run", "join", "restart") if word in args]
        self.assertEqual(lifecycle, ["leave", "rm", "run", "join", "restart"])
        created = next(args for args in calls if "run" in args)
        self.assertEqual(created[created.index("--memory") + 1], "512m")
        self.assertEqual(created[created.index("--dns") + 1], fichiers.DC02)
        self.assertTrue(all(ok for _, ok, _ in self.runner.checks), self.runner.checks)

    def test_e6_dns_record_exists_and_is_not_added_twice(self):
        self.runner.run.side_effect = [result(stdout=f"  Name=, Records=1, Children=0\n    A: {fichiers.IP} (flags=f0)")]
        self.assertTrue(fichiers.ensure_dns(self.runner)[0])
        self.runner.run.assert_called_once()
        self.assertIn("query", self.runner.run.call_args.args[0])

    def test_e6_dns_add_only_when_the_record_is_absent(self):
        self.runner.run.side_effect = [result(status=1, stderr="WERR_DNS_ERROR_NAME_DOES_NOT_EXIST"), result()]
        self.assertTrue(fichiers.ensure_dns(self.runner)[0])
        self.assertIn("add", self.runner.run.call_args.args[0])
        self.runner.run.reset_mock(side_effect=True)
        self.runner.run.side_effect = [result(status=1, stderr="NT_STATUS_LOGON_FAILURE")]
        self.assertFalse(fichiers.ensure_dns(self.runner)[0])
        self.runner.run.assert_called_once()

    def test_e6_memory_counts_bytes(self):
        self.assertEqual(fichiers.memory_limit("536870912\n"), 512 * 1024**2)
        self.assertEqual(fichiers.memory_limit("0\n"), 0)
        with self.assertRaises(ValueError):
            fichiers.memory_limit("512 MiB")

    def test_e7_gates_run_before_inventory_or_config(self):
        for info, checks, expected_calls in [(container(False), [], 2), (container(), [result(status=1)], 3)]:
            with self.subTest(info=info):
                self.runner.run.reset_mock()
                self.runner.run.side_effect = [result(), result(stdout=json.dumps(info)), *checks]
                with mock.patch.object(fichiers, "read_inventory") as read_inventory:
                    fichiers.run_e7(self.runner, refaire=True)
                read_inventory.assert_not_called()
                self.assertEqual(self.runner.run.call_count, expected_calls)
                self.assertFalse(self.runner.checks[-1][1])

    def test_e7_disk_visibility_ignores_ipc_and_detects_a_leak(self):
        listing = "Disk|Commercial|\nDisk|Commun|Partage commun\nIPC|IPC$|IPC Service\n"
        self.assertTrue(fichiers.visibility(listing, {"Commercial", "Commun"})[0])
        ok, detail = fichiers.visibility(listing + "Disk|Compta|\n", {"Commercial", "Commun"})
        self.assertFalse(ok)
        self.assertIn("compta", detail)

    def test_e7_sddl_ignores_owner_group_and_preserves_protection(self):
        source = f"O:BAG:DA{ACL}"
        self.assertTrue(fichiers.same_dacl(source, f"O:DAG:SY{ACL}S:(AU;FA;FR;;;WD)"))
        self.assertFalse(fichiers.same_dacl(source, ACL.replace("D:P", "D:")))
        # Seen in the lab: DC01 returns D:PAI, Samba returns D:P for the same root DACL.
        self.assertTrue(fichiers.same_dacl(ACL.replace("D:P", "D:PAI"), ACL))
        self.assertFalse(fichiers.same_dacl(ACL.replace("D:P", "D:PAI"), ACL.replace("D:P", "D:AI")))
        self.assertFalse(fichiers.same_dacl(source, ACL.replace("0x1301bf", "FA")))

    def test_e7_migrates_all_shares_and_checks_access(self):
        stage = "/tmp/unforest-shares.abcd1234"
        inventory, files, sids = [], [], {}
        for index, (name, group) in enumerate(fichiers.GROUPS.items(), 1):
            inventory.append({"name": name, "path": rf"C:\Partages\{name}", "folderEnumerationMode": "AccessBased",
                              "rootAcl": {"inheritanceProtected": True}, "explicitAces": [],
                              "shareAcl": [{"account": rf"PME\{group}", "right": "Change", "type": "Allow"}]})
            files.append({"p": f"{name}/README.txt", "h": str(index) * 64, "size": 26})
            sids[name] = f"S-1-5-21-1-2-3-{1100 + index}"
        hash_output = "".join(f"{row['h']}  ./{row['p']}\0" for row in files)
        conf = (fichiers.IMAGE_DIR / "smb.conf").read_text()

        def command(args, **kwargs):
            if "inspect" in args:
                return result(args, stdout=json.dumps(container()))
            if "arping" in args:
                return result(args, stdout=ARP)
            if "wbinfo" in args and args[-2] == "-n":
                group = args[-1].split("\\")[-1]
                sid = next(sids[name] for name, share_group in fichiers.GROUPS.items() if share_group == group)
                return result(args, stdout=f"{sid} SID_DOM_GROUP (2)\n")
            if "smbcacls" in args and not any(arg.startswith("--set=") for arg in args):
                share = args[args.index("smbcacls") + 1].rsplit("/", 1)[1]
                return result(args, stdout=f"O:BAG:BA{ACL.replace(sids['Commercial'], sids[share])}\n")
            if "mktemp" in args:
                return result(args, stdout=stage + "\n")
            if any("sha256sum" in arg for arg in args):
                return result(args, stdout=hash_output)
            if args[-2:] == ["cat", fichiers.CONF]:
                return result(args, stdout=conf)
            if "sharesec" in args and "--view" in args:
                share = args[-2]
                return result(args, stdout=f"ACL:S-1-5-18:ALLOWED/0x0/FULL\nACL:S-1-5-32-544:ALLOWED/0x0/FULL\n"
                                           f"ACL:{sids[share]}:ALLOWED/0x0/CHANGE\n")
            if "smbclient" in args:
                user = kwargs.get("user_secret", False)
                self.assertTrue(kwargs["env_secret"])
                if "-L" in args:
                    names = ("Commercial", "Commun") if user else fichiers.GROUPS
                    return result(args, stdout="".join(f"Disk|{name}|\n" for name in names))
                if user and f"//{fichiers.IP}/Compta" in args:
                    return result(args, status=1, stderr="tree connect failed: NT_STATUS_ACCESS_DENIED")
            return result(args)

        self.runner.run.side_effect = command
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "inventaire.json"
            path.write_text(json.dumps({"shares": inventory}))
            with mock.patch.object(fichiers, "INVENTORY", path), mock.patch.object(
                fichiers, "run_ps_in_memory", return_value=(json.dumps(files).encode(), b"", 0)
            ) as winrm:
                fichiers.run_e7(self.runner, refaire=False)
        self.assertIn("Get-FileHash", winrm.call_args.args[0])
        self.assertTrue(all(ok for _, ok, _ in self.runner.checks), self.runner.checks)
        commands = [call.args[0] for call in self.runner.run.call_args_list]
        get = [i for i, args in enumerate(commands) if any("mget *" in arg for arg in args)]
        put = [i for i, args in enumerate(commands) if any("mput *" in arg for arg in args)]
        save = next(i for i, args in enumerate(commands) if any(".avant-E7" in arg for arg in args))
        set_acl = [i for i, args in enumerate(commands) if any(arg.startswith("--set=D:P") for arg in args)]
        self.assertEqual((len(get), len(put), len(set_acl)), (5, 5, 10))
        # Each share: protect the root first, then propagate (smbcacls refuses to propagate from an inheriting root).
        protect, propagate = set_acl[0::2], set_acl[1::2]
        self.assertFalse(any("--propagate-inheritance" in commands[i] for i in protect))
        self.assertTrue(all("--propagate-inheritance" in commands[i] for i in propagate))
        self.assertLess(max(get), save)
        self.assertTrue(all(i < j for i, j in zip(propagate, put)))
        for i in get:
            self.assertTrue(any(arg.startswith(f"//{fichiers.DC01}/") for arg in commands[i]))
        for i in put:
            self.assertTrue(any(arg.startswith(f"//{fichiers.IP}/") for arg in commands[i]))

    def test_runner_passes_only_selected_password_and_redacts_both(self):
        with tempfile.TemporaryDirectory() as work:
            journal = io.StringIO()
            runner = Runner(journal, Path(work), "migrateur")
            command = result(stdout=USER_SECRET, stderr=ADMIN_SECRET)
            with mock.patch("runner.subprocess.run", return_value=command) as run:
                fichiers.smbclient(runner, "-g", "-L", f"//{fichiers.IP}", user=True)
                args = run.call_args.args[0]
                env = run.call_args.kwargs["env"]
                self.assertEqual(env["PASSWD"], USER_SECRET)
                self.assertNotIn("LAB_USER_PASSWORD", env)
                self.assertNotIn("LAB_ADMIN_PASSWORD", env)
                self.assertIn("-e", args)
                for secret in SECRETS.values():
                    self.assertNotIn(secret, " ".join(args))
                    with self.assertRaises(ValueError):
                        runner.run(["tool", "--password=" + secret], timeout=1)
                run.assert_called_once()
            for secret in SECRETS.values():
                self.assertNotIn(secret, journal.getvalue())
            self.assertEqual(journal.getvalue().count("[MASQUÉ]"), 2)


if __name__ == "__main__":
    unittest.main()
