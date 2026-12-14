import io
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, Mock, patch

HERE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(HERE), str(HERE.parent)]
import securite  # noqa: E402
from inventaire import extract_inventory  # noqa: E402
from runner import Runner  # noqa: E402


def result(code=0, stdout="", stderr=""):
    return subprocess.CompletedProcess([], code, stdout, stderr)


class SmbConfigTests(unittest.TestCase):
    def test_add_and_replace_only_in_global(self):
        conf = ("# header\r\n[ Global ]\r\n; server signing = auto\r\n"
                "  SERVER    Signing\t=   auto\r\n"
                "[netlogon]\r\n  server signing = no\r\n# share comment\r\n")
        changes = {"server signing": "mandatory", "server schannel": "yes"}
        expected = ("# header\r\n[ Global ]\r\n; server signing = auto\r\n"
                    "  server signing = mandatory\r\n\tserver schannel = yes\r\n"
                    "[netlogon]\r\n  server signing = no\r\n# share comment\r\n")
        self.assertEqual(securite.edit_smbconf(conf, changes), expected)
        self.assertEqual(securite.edit_smbconf(expected, changes), expected)

    def test_duplicate_options_removed_and_comments_kept(self):
        conf = ("[global]\n  LanMan AUTH= yes ; obsolete\n[sysvol]\n  path = /private\n"
                "[GLOBAL]\nlanman auth=no # repeated\n")
        actual = securite.edit_smbconf(conf, {"lanman auth": "no"})
        self.assertEqual(actual, "[global]\n  ; obsolete\n  lanman auth = no\n[sysvol]\n  path = /private\n"
                                 "[GLOBAL]\n# repeated\n")
        self.assertEqual(list(securite.global_options(actual)), ["lanman auth"])

    def test_missing_global_and_implicit_global_options(self):
        share = "[netlogon]\n\tpath = /shares"
        self.assertEqual(securite.edit_smbconf(share, {"lanman auth": "no"}),
                         "[global]\n\tlanman auth = no\n" + share)
        self.assertEqual(securite.edit_smbconf("lanman auth=yes\n" + share, {"lanman auth": "no"}),
                         "[global]\nlanman auth = no\n" + share)

    def test_continuation_does_not_create_a_spurious_section(self):
        conf = "[global]\n comment = hello \\\n [fake]\n ntlm auth = \\\n disabled\n[sysvol]\n path = /tmp\n"
        self.assertEqual(securite.edit_smbconf(conf, {"ntlm auth": "ntlmv2-only"}),
                         "[global]\n comment = hello \\\n [fake]\n ntlm auth = ntlmv2-only\n[sysvol]\n path = /tmp\n")

    def test_ntlm_preserves_stronger_and_explicit_values(self):
        current = {name: target for name, (target, _) in securite.PARAMETERS.items()}
        current["ntlm auth"] = "disabled"
        self.assertEqual(securite.config_changes("[global]\n", current), {})
        current["ntlm auth"] = "ntlmv1-permitted"
        self.assertEqual(securite.config_changes("[global]\n NTLM  Auth= yes", current), {})
        self.assertEqual(securite.config_changes("[global]\n include = defaults.conf", current), {})
        self.assertEqual(securite.config_changes("[global]\n", current), {"ntlm auth": "ntlmv2-only"})

    def test_failed_live_validation_restores_exact_original_and_reloads(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            conf = path / "smb.conf"
            original = b"[global]\r\n# original\r\n"
            conf.write_bytes(original)
            testparm = path / "testparm"
            testparm.write_text('#!/bin/sh\n[ "$2" != "$CONF" ]\n')
            smbcontrol = path / "smbcontrol"
            smbcontrol.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> "$TRACE"\n')
            for command in (testparm, smbcontrol):
                command.chmod(0o700)
            trace = path / "reload"
            env = dict(os.environ, PATH=f"{path}:{os.environ['PATH']}", CONF=str(conf), TRACE=str(trace))
            program = securite.INSTALL_CONFIG.replace(securite.CONF, str(conf))
            failed = subprocess.run(["sh", "-ec", program, "sh", securite.sha256(original).hexdigest()],
                                    input=b"[global]\nserver signing = mandatory\n", capture_output=True, env=env)
            self.assertNotEqual(failed.returncode, 0)
            self.assertEqual(conf.read_bytes(), original)
            self.assertEqual(trace.read_text(), "all reload-config\n")
            self.assertEqual(sorted(p.name for p in path.iterdir()), ["reload", "smb.conf", "smbcontrol", "testparm"])


class AccountTests(unittest.TestCase):
    def test_account_control_decimal_hex_and_missing_count(self):
        self.assertEqual(securite.account_attributes("dn: CN=Guest\nuserAccountControl: 514\n"), (514, 0))
        uac, count = securite.account_attributes("adminCount: 1\r\nUserAccountControl: 0x0202\r\n")
        self.assertTrue(uac & securite.ACCOUNTDISABLE)
        self.assertEqual(count, 1)
        self.assertFalse(securite.account_attributes("userAccountControl: 512\n")[0] & securite.ACCOUNTDISABLE)
        for malformed in ("adminCount: 1", "userAccountControl: foo", "userAccountControl: 2\nuserAccountControl: 0"):
            with self.subTest(malformed=malformed), self.assertRaises(ValueError):
                securite.account_attributes(malformed)

    def test_parse_member_names_and_empty_group(self):
        self.assertEqual(securite.parse_listmembers("Administrator\r\n\nDomain Admins\nAlice.Admin\n"),
                         {"administrator": "Administrator", "domain admins": "Domain Admins",
                          "alice.admin": "Alice.Admin"})
        self.assertEqual(securite.parse_listmembers("\n"), {})
        with self.assertRaises(ValueError):
            securite.parse_listmembers("Alice\nALICE\n")

    def test_recursive_memberships_follow_unexpected_groups_and_cycles(self):
        groups = {"administrators": "Administrators", "domain admins": "Domain Admins", "extra": "Extra"}
        cache = {"administrators": {"domain admins": "Domain Admins", "administrator": "Administrator"},
                 "domain admins": {"extra": "Extra"}, "extra": {"administrators": "Administrators", "a.user": "A.User"}}
        members, nested = securite.review_memberships(None, groups, ["Administrators"], cache)
        self.assertEqual(members["Administrators"], {"administrator": "Administrator", "a.user": "A.User"})
        self.assertEqual(nested - securite.DEFAULT_NESTING,
                         {("domain admins", "extra"), ("extra", "administrators")})

    def test_login_validation_and_optional_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "admins.json"
            self.assertEqual(securite.approved_accounts(path), (None, {}))
            def write(logins):
                path.write_text(json.dumps({"approuve_par": "Client", "comptes": [
                    {"login": login, "nom": "Alice Martin"} for login in logins]}))
            write(["alice.admin-2", "a" * 20])
            self.assertEqual(securite.approved_accounts(path)[1]["alice.admin-2"], "Alice Martin")
            for login in ("A.admin", "a", "a" * 21, "0admin", "a_b", "a/b", "admin\n", "aà", "guest", None):
                with self.subTest(login=login), self.assertRaises(ValueError):
                    write([login])
                    securite.approved_accounts(path)
            write(["alice.admin", "alice.admin"])
            with self.assertRaises(ValueError):
                securite.approved_accounts(path)

    def test_secret_in_argv_is_refused_and_creation_uses_environment(self):
        with patch.dict(os.environ, {"LAB_ADMIN_PASSWORD": "fake-admin-secret", "LAB_USER_PASSWORD": "fake-user-secret"}):
            runner = Runner(io.StringIO(), Path("."), "securite")
        with patch("runner.subprocess.run", return_value=result()) as run:
            for secret in (runner.password, runner.user_password):
                with self.assertRaisesRegex(ValueError, "environnement"):
                    runner.run(["cmd", f"--password={secret}"], timeout=10)
            run.assert_not_called()
            securite.provision_accounts(runner, {"alice.admin": "Alice Martin"}, {}, {})
            create, add = run.call_args_list
            self.assertIn("user create", " ".join(create.args[0]))
            self.assertEqual(create.kwargs["env"]["PASSWD"], runner.user_password)
            self.assertNotIn(runner.user_password, " ".join(create.args[0]))
            self.assertNotIn("PASSWD", add.kwargs["env"])
            self.assertIn("addmembers", add.args[0])
            run.reset_mock()
            securite.provision_accounts(runner, {"alice.admin": "Alice Martin"}, {"alice.admin": "alice.admin"},
                                        {"alice.admin": "alice.admin"})
            run.assert_not_called()

    def test_e9_default_is_read_only_and_marks_stale_admincount(self):
        groups = "\n".join(securite.ADMIN_GROUPS)
        members = {"Domain Admins": "Administrator", "Enterprise Admins": "Administrator",
                   "Schema Admins": "", "Administrators": "Administrator\nDomain Admins\nEnterprise Admins"}
        def command(runner, area, action, *args):
            if (area, action) == ("group", "list"):
                return result(stdout=groups)
            if (area, action) == ("group", "listmembers"):
                return result(stdout=members[args[-1]])
            if (area, action) == ("user", "list"):
                return result(stdout="Administrator\nGuest\nkrbtgt\nformer.admin")
            self.assertEqual((area, action), ("user", "show"))
            uac = 514 if args[-1] in {"Guest", "krbtgt"} else 512
            count = "\nadminCount: 1" if args[-1] == "former.admin" else ""
            return result(stdout=f"userAccountControl: {uac}{count}")
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            (out / "E9").mkdir()
            runner = Runner(io.StringIO(), out, "securite")
            with patch.object(securite, "DECISION", out / "admins.json"), \
                    patch.object(securite, "samba_tool", side_effect=command):
                securite.run_e9(runner, refaire=False)
            self.assertTrue(all(check["ok"] for check in runner.checks))
            self.assertIn("En attente", runner.checks[0]["detail"])
            rows = json.loads((out / "E9" / "comptes-privilegies.json").read_text())
            self.assertTrue(next(row for row in rows if row["login"] == "former.admin")["adminCount_sans_groupe_protege"])


class E10Tests(unittest.TestCase):
    def test_backup_precedes_install_and_survives_no_change_rerun(self):
        original = b"[global]\r\nserver signing = default\r\n[sysvol]\r\npath = /shares\r\n"
        desired = b"[global]\r\nserver signing = mandatory\r\n[sysvol]\r\npath = /shares\r\n"
        current = {name: target for name, (target, _) in securite.PARAMETERS.items()}
        current["server signing"] = "default"
        config = original
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            runner = Runner(io.StringIO(), out, "securite")
            backup = out / "smb.conf.avant"
            script = out / "restaurer-smbconf.sh"
            def command(argv, **kwargs):
                nonlocal config
                if argv[2] == securite.SNAPSHOT:
                    Path(argv[-1]).write_bytes(config)
                else:
                    self.assertEqual(config, backup.read_bytes())
                    self.assertEqual(argv[-2], securite.sha256(config).hexdigest())
                    self.assertIn(argv[-2], script.read_text())
                    self.assertEqual(script.stat().st_mode & 0o777, 0o700)
                    config = Path(argv[-1]).read_bytes()
                    current["server signing"] = "mandatory"
                return result()
            with patch.object(runner, "run", side_effect=command) as run, \
                    patch.object(securite, "parameter_values", side_effect=lambda _: current):
                securite.configure_dc02(runner, out)
                self.assertEqual(config, desired)
                securite.configure_dc02(runner, out)
                self.assertEqual(run.call_count, 3)
            self.assertEqual(backup.read_bytes(), original)
            self.assertEqual(runner.artefacts[0]["sha256"], securite.sha256(original).hexdigest())

    def test_gpo_mapping_is_explicit_and_unknown_is_a_gap(self):
        for setting, expected in (
            ({"extension": "Security", "name": "MinimumPasswordLength"}, securite.EQUIVALENT),
            ({"extension": "Registry", "name": "MinimumPasswordLength"}, securite.GAP),
            ({"extension": "Security", "name": "Blocked", "value": '<s:Blocked xmlns:s="urn:policy">false</s:Blocked>'},
             securite.NOT_APPLICABLE),
            ({"extension": "Security", "name": "UnknownEvenOnDefaultGPO"}, securite.GAP),
            ({"extension": "Registry", "name": "NoLMHash", "raw_path": r"HKLM\SYSTEM\CurrentControlSet\Control\Lsa"},
             securite.EQUIVALENT),
            ({"extension": "Security", "name": "SecurityOptions",
              "value": r"<SecurityOptions><KeyName>MACHINE\System\CurrentControlSet\Services\NTDS\Parameters\LDAPServerIntegrity</KeyName></SecurityOptions>"},
             securite.EQUIVALENT),
            ({"extension": "Security", "name": "SecurityOptions",
              "value": r"<SecurityOptions><KeyName>MACHINE\System\CurrentControlSet\Services\LanManServer\Parameters\EnableSecuritySignature</KeyName></SecurityOptions>"},
             securite.EQUIVALENT),
        ):
            with self.subTest(setting=setting):
                self.assertEqual(securite.classify_gpo(setting)[0], expected)

    def test_artifacts_contain_all_and_only_default_gpo_findings(self):
        fixture = HERE.parent / "inventaire" / "tests" / "fixtures" / "pme-dupont.txt"
        inventory = extract_inventory(fixture.read_bytes())
        defaults = [gpo for gpo in inventory["gpos"] if gpo["id"] in securite.DEFAULT_GPO_IDS]
        for gpo, count in zip(defaults, (16, 17), strict=True):
            gpo["settings"] = [{"extension": "Security", "name": f"Unknown {i}"} for i in range(count)]
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            source = out / "inventaire.json"
            source.write_text(json.dumps(inventory))
            runner = Runner(io.StringIO(), out, "securite")
            with patch.object(securite, "INVENTORY", source):
                self.assertTrue(securite.gpo_correspondence(runner, out)[0])
            rows = json.loads((out / "correspondance-gpo.json").read_text())
            self.assertEqual(len({row["constat"] for row in rows}), 33)
            self.assertEqual({row["classement"] for row in rows}, {securite.GAP})
            self.assertEqual(len((out / "correspondance-gpo.md").read_text().splitlines()), 37)
            self.assertEqual(len(runner.artefacts), 2)

    def test_real_lab_count_differs_from_the_plan_and_is_reported(self):
        # Seen in the lab: 29 + 18 findings, while the plan (LLM summary) announced 33.
        fixture = HERE.parent / "inventaire" / "tests" / "fixtures" / "pme-dupont.txt"
        inventory = extract_inventory(fixture.read_bytes())
        defaults = [gpo for gpo in inventory["gpos"] if gpo["id"] in securite.DEFAULT_GPO_IDS]
        for gpo, count in zip(defaults, (29, 18), strict=True):
            gpo["settings"] = [{"extension": "Security", "name": f"Unknown {i}"} for i in range(count)]
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            source = out / "inventaire.json"
            source.write_text(json.dumps(inventory))
            runner = Runner(io.StringIO(), out, "securite")
            with patch.object(securite, "INVENTORY", source):
                ok, detail = securite.gpo_correspondence(runner, out)
            self.assertTrue(ok)
            self.assertIn("47/47", detail)
            self.assertIn("annonçait 33", detail)

    def test_missing_inventory_stops_before_touching_dc02(self):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            runner = Runner(io.StringIO(), out, "securite")
            with patch.object(securite, "INVENTORY", out / "missing.json"), patch.object(runner, "run") as run:
                securite.run_e10(runner, refaire=False)
            run.assert_not_called()
            self.assertFalse(runner.checks[0]["ok"])
            self.assertIn("Inventaire absent", runner.checks[0]["detail"])

    def test_smb_requires_a_signed_session_and_the_server_flag(self):
        for signed, security, expected in (
            (result(), 0x3, True),            # dc02 after E10, seen in the lab
            (result(), 0x1, False),           # signing only enabled: the fichiers member server
            (result(1), 0x3, False),
        ):
            with self.subTest(signed=signed, security=security), patch.object(securite, "sh", return_value=signed) as sh:
                self.assertEqual(securite.check_smb_signing(None, probe=lambda ip: security)[0], expected)
                self.assertIn("client signing=required", sh.call_args.args[1])
        with patch.object(securite, "sh", return_value=result()):
            self.assertFalse(securite.check_smb_signing(None, probe=Mock(side_effect=OSError("refused")))[0])
        with patch.object(securite, "sh", return_value=result()) as sh:
            self.assertTrue(securite.check_smb_signing(None, kerberos=True, probe=lambda ip: 0x3)[0])
            self.assertIn("--use-kerberos=required", sh.call_args.args[1])
            self.assertIn("//dc02.pme.lan/netlogon", sh.call_args.args[1])

    def test_smb2_security_mode_parses_a_negotiate_answer(self):
        answer = b"\xfeSMB" + b"\0" * 60 + b"\x41\x00\x03\x00"
        connection = MagicMock()
        connection.__enter__.return_value.recv.side_effect = [struct.pack(">I", len(answer)) + answer]
        with patch.object(securite.socket, "create_connection", return_value=connection):
            self.assertEqual(securite.smb2_security_mode("10.50.0.20"), 0x3)
        sent = connection.__enter__.return_value.sendall.call_args.args[0]
        self.assertEqual(sent[4:8], b"\xfeSMB")
        self.assertEqual(struct.unpack_from("<H", sent, 4 + 64)[0], 36)

    def test_ldap_password_file_is_private_and_removed(self):
        with patch.dict(os.environ, {"LAB_ADMIN_PASSWORD": "fake-ldap-secret"}):
            runner = Runner(io.StringIO(), Path("."), "securite")
        paths = []
        def ldapsearch(command, **kwargs):
            path = Path(command[command.index("-y") + 1])
            paths.append(path)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(path.read_text(), runner.password)
            self.assertNotIn(runner.password, " ".join(command))
            return result(8, stderr="ldap_bind: Strong(er) authentication required (8)")
        with patch.object(runner, "run", side_effect=ldapsearch):
            self.assertTrue(securite.check_ldap_signing(runner)[0])
        self.assertFalse(paths[0].exists())


if __name__ == "__main__":
    unittest.main()
