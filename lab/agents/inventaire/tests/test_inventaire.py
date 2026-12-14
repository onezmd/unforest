import base64
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch


AGENT = Path(__file__).resolve().parents[1]
FIXTURE = Path(__file__).parent / "fixtures" / "pme-dupont.txt"
sys.path.insert(0, str(AGENT))
import inventaire


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.raw = FIXTURE.read_bytes()
        self.inventory = inventaire.extract_inventory(self.raw)

    def test_extract_and_validate_fixture(self):
        inventaire.validate_inventory(self.inventory)
        self.assertEqual(len(self.inventory["users"]), 15)
        self.assertEqual(len(self.inventory["groups"]), 5)
        self.assertEqual(len(self.inventory["shares"]), 5)
        self.assertEqual(len(self.inventory["gpos"]), 6)
        self.assertEqual(len(self.inventory["sysvol"]), 1)

    def test_extraction_rejects_missing_repeated_or_malformed_payload(self):
        for raw in (b"no markers", self.raw + self.raw, self.raw.split(b"N9LA-INVENTORY-END")[0]):
            with self.subTest(raw_length=len(raw)), self.assertRaisesRegex(ValueError, "marker pair"):
                inventaire.extract_inventory(raw)
        with self.assertRaisesRegex(ValueError, "Invalid inventory JSON"):
            inventaire.extract_inventory(b"N9LA-INVENTORY-BEGIN\r\n{broken}\r\nN9LA-INVENTORY-END")
        self.assertEqual(inventaire.extract_inventory(b"\xef\xbb\xbf" + self.raw.replace(b"\n", b"\r\n")), self.inventory)

    def test_validate_rejects_missing_key_wrong_type_and_schema(self):
        missing = dict(self.inventory)
        del missing["dns"]
        with self.assertRaisesRegex(ValueError, "Missing required inventory key 'dns'"):
            inventaire.validate_inventory(missing)
        with self.assertRaisesRegex(ValueError, "'users' must be an array"):
            inventaire.validate_inventory(dict(self.inventory, users={}))
        with self.assertRaisesRegex(ValueError, "Unsupported inventory schema"):
            inventaire.validate_inventory(dict(self.inventory, meta={"schema": 1}))

    def test_security_settings_are_not_blockers(self):
        security = {"extension": "Security", "name": "SeBackupPrivilege", "value": "x", "raw_path": ""}
        kerberos = {"extension": "Security", "name": "MaxTicketAge", "value": "10", "raw_path": ""}
        self.assertEqual(inventaire.classify_setting(kerberos)[:2], ("gpo-kerberos-policy", "info"))
        self.assertEqual(inventaire.classify_setting(security, True)[:2], ("gpo-security-default", "info"))
        self.assertEqual(inventaire.classify_setting(security)[:2], ("gpo-security-review", "warning"))
        unknown = {"extension": "Wireless", "name": "SSID", "value": "x", "raw_path": ""}
        self.assertEqual(inventaire.classify_setting(unknown)[:2], ("gpo-unknown-extension", "blocker"))

    def test_fixture_exercises_all_finding_rules(self):
        findings = inventaire.make_findings(self.inventory)
        expected = {
            "sysvol-copy": ("warning", "PME - Department drive P", "does not replicate SYSVOL"),
            "gpo-samba-policy": ("info", "PME - Password and lockout", "covered by Samba domain policy"),
            "gpo-linux-login": ("warning", "PME - Department drive P", "pam_mount/autofs"),
            "gpo-registry": ("warning", "PME - Logon notice", "ADSys/dconf/polkit"),
            "gpo-removable-storage": ("warning", "PME - Deny removable storage in accounting", "udev/USBGuard"),
            "gpo-security-default": ("info", "Default Domain Controllers Policy", "compare, do not copy"),
            "gpo-unknown-extension": ("blocker", "Default Domain Controllers Policy", "Unknown GPO extension"),
            "share-deny-ace": ("warning", "Compta", "deny ACE"),
            "share-child-ace": ("warning", "Compta", "explicit child ACE"),
            "share-abe": ("info", "Commun", "hide unreadable"),
            "share-scan-truncated": ("warning", "Technique", "partial scan"),
            "user-no-logon": ("info", "thomas.leclerc", "No replicated logon timestamp"),
            "user-disabled": ("info", "claire.martin", "Account is disabled"),
            "user-password-no-expiry": ("warning", "lucie.rousseau", "never expire"),
            "user-admin-count": ("warning", "marie.dupont", "privileged membership"),
            "domain-fsmo-dc01": ("info", "pme.lan", "five FSMO roles from DC01"),
            "domain-functional-levels": ("info", "pme.lan", "supported by the lab Samba 4.22"),
            "collector-error": ("warning", "dns", "fixture read timed out"),
        }
        for rule, (severity, subject, message) in expected.items():
            with self.subTest(rule=rule):
                self.assertTrue(any(
                    finding["id"].startswith(rule + "-") and finding["severity"] == severity
                    and finding["object"] == subject and message in finding["message"]
                    for finding in findings
                ))
        self.assertTrue(any(f["evidence"].get("extension") == "Scripts" and
                            f["id"].startswith("gpo-linux-login-") for f in findings))
        self.assertEqual({f["evidence"]["layer"] for f in findings if f["id"].startswith("share-deny-ace-")},
                         {"share", "ntfs-child"})
        self.assertEqual(sum(f["id"].startswith("share-abe-") for f in findings), 5)
        self.assertEqual(len({f["id"] for f in findings}), len(findings))
        for key in ("users", "gpos", "shares"):
            self.inventory[key].reverse()
        self.assertEqual(inventaire.make_findings(self.inventory), findings)

    def test_replay_writes_sorted_utf8_and_appends_events(self):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            with redirect_stdout(io.StringIO()), patch.object(inventaire, "collect_remote") as remote:
                for _ in range(2):
                    self.assertEqual(inventaire.main(["--from-file", str(FIXTURE), "--out", directory]), 0)
                remote.assert_not_called()
            self.assertEqual((out / "raw.txt").read_bytes(), self.raw)
            output = (out / "inventaire.json").read_text(encoding="utf-8")
            self.assertIn("Comptabilité", output)
            self.assertIn("Hélène", output)
            self.assertEqual(output, json.dumps(self.inventory, sort_keys=True, indent=2, ensure_ascii=False) + "\n")
            self.assertEqual(json.loads((out / "findings.json").read_bytes()), inventaire.make_findings(self.inventory))
            self.assertIn("users: 15", (out / "summary.txt").read_text())
            events = [json.loads(line) for line in (out / "events.jsonl").read_text().splitlines()]
            self.assertEqual([e["state"] for e in events], ["start", "collecting", "analysing", "done"] * 2)
            self.assertTrue(all(e["agent"] == "inventaire" and e["ts"].endswith("+00:00") for e in events))

    def test_invalid_payload_writes_raw_and_emits_error(self):
        with tempfile.TemporaryDirectory() as directory:
            fixture = Path(directory) / "broken.txt"
            fixture.write_bytes(b"N9LA-INVENTORY-BEGIN\n{}\nN9LA-INVENTORY-END\n")
            out = Path(directory) / "out"
            with redirect_stderr(io.StringIO()) as stderr:
                self.assertEqual(inventaire.main(["--from-file", str(fixture), "--out", str(out)]), 1)
            self.assertIn("Missing required inventory key 'domain'", stderr.getvalue())
            self.assertEqual((out / "raw.txt").read_bytes(), fixture.read_bytes())
            self.assertFalse((out / "inventaire.json").exists())
            events = [json.loads(line) for line in (out / "events.jsonl").read_text().splitlines()]
            self.assertEqual(events[-1]["state"], "error")

    def test_online_path_captures_stdout_without_guest_upload(self):
        sys.path.insert(0, str(AGENT.parents[1] / "source"))
        import winrm_run

        protocol = Mock()
        protocol.get_command_output.return_value = (self.raw, b"", 0)
        with (
            patch.dict(os.environ, {"LAB_ADMIN_PASSWORD": "fake-lab-password", "LAB_WAIT_SECONDS": "0"}),
            patch.object(winrm_run, "open_when_ready", return_value=(protocol, "shell")) as connect,
            patch.object(winrm_run, "upload") as upload,
        ):
            self.assertEqual(inventaire.collect_remote(), (self.raw, b"", 0))
        connect.assert_called_once_with(r"PME\administrator", "fake-lab-password", 0, check_dns=False)
        upload.assert_not_called()
        sent = protocol.send_command_input.call_args
        self.assertEqual(base64.b64decode(sent.args[2]).decode("utf-8"), (AGENT / "collect.ps1").read_text())
        self.assertTrue(sent.kwargs["end"])
        wrapper = protocol.run_command.call_args.args[2]
        code = base64.b64decode(wrapper[-1]).decode("utf-16-le")
        self.assertIn("Set-StrictMode -Version Latest", code)
        self.assertIn("[ScriptBlock]::Create", code)
        protocol.close_shell.assert_called_once_with("shell")

    def test_collector_has_no_state_changing_cmdlets(self):
        script = (AGENT / "collect.ps1").read_text(encoding="utf-8-sig")
        code = re.sub(r"<#.*?#>|#[^\r\n]*", "", script, flags=re.DOTALL)
        forbidden = re.compile(
            r"^(?:Set|New|Remove|Add|Enable|Disable|Rename|Move|Grant|Revoke|"
            r"Install|Uninstall|Restart|Stop|Start|Clear|Reset|Unlock|Invoke-GPUpdate)-"
            r"|^Invoke-GPUpdate$", re.IGNORECASE,
        )
        tokens = re.findall(r"[\w-]+", code)
        self.assertEqual([token for token in tokens if forbidden.match(token)], [])


if __name__ == "__main__":
    unittest.main()
