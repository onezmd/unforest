import base64
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "source"))
import winrm_run
from winrm.exceptions import InvalidCredentialsError


def powershell(call):
    arguments = call.args[2]
    return base64.b64decode(arguments[-1]).decode("utf-16-le")


class WinRMRunTests(unittest.TestCase):
    def test_population_upload_preserves_bytes_and_sends_password_only_on_stdin(self):
        data = b"\xef\xbb\xbf" + "# équipe\r\n".encode("utf-8") * 1600
        self.assertGreater(len(data), 13 * 1024)
        secret = "OnlyStdin!123"
        encoded = base64.b64encode(secret.encode("utf-8"))
        protocol = Mock()
        protocol.open_shell.return_value = "shell"
        protocol.run_command.side_effect = (f"command-{i}" for i in range(100))
        chunk_count = (len(data) + winrm_run.CHUNK_SIZE - 1) // winrm_run.CHUNK_SIZE
        protocol.get_command_output.side_effect = (
            [(b"", b"", 0)] * (chunk_count + 1) + [(b"population output\n", b"population diagnostic\n", 37)]
        )

        with tempfile.TemporaryDirectory() as directory:
            script = Path(directory) / "populate.ps1"
            script.write_bytes(data)
            env = {
                "LAB_USER_PASSWORD": secret,
                "LAB_ADMIN_PASSWORD": "FakeAdmin!123",
                "LAB_WINRM_USER": r"PME\administrator",
            }
            with (
                patch.dict(os.environ, env, clear=True),
                patch.object(winrm_run, "Protocol", return_value=protocol) as connect,
                patch.object(winrm_run, "dc_ready", return_value=True) as ready,
                patch.object(winrm_run.shutil, "which", return_value="/usr/bin/dig"),
                redirect_stdout(io.StringIO()) as stdout,
                redirect_stderr(io.StringIO()) as stderr,
            ):
                self.assertEqual(winrm_run.main([str(script)]), 37)

        ready.assert_called_once_with(True)
        connect.assert_called_once_with(
            endpoint="http://10.50.0.10:5985/wsman", transport="ntlm",
            message_encryption="always", username=r"PME\administrator",
            password=env["LAB_ADMIN_PASSWORD"], proxy=None,
        )
        calls = protocol.run_command.call_args_list
        uploads = [powershell(call) for call in calls[:-2]]
        self.assertGreater(len(uploads), 1)
        chunks = [re.search(r"FromBase64String\('([^']*)'\)", command)[1] for command in uploads]
        self.assertEqual(b"".join(base64.b64decode(chunk) for chunk in chunks), data)
        self.assertIn("'CreateNew'", uploads[0])
        self.assertTrue(all("'Append'" in script for script in uploads[1:]))
        verify, wrapper = map(powershell, calls[-2:])
        self.assertIn(hashlib.sha256(data).hexdigest(), verify)
        self.assertIn("-Algorithm SHA256", verify)
        self.assertIn("$parameter = 'UserPassword'", wrapper)
        self.assertIn("[Console]::ReadLine()", wrapper)
        self.assertIn("ConvertTo-SecureString", wrapper)
        self.assertRegex(wrapper, r"(?s)finally\s*\{\s*Remove-Item -LiteralPath \$path")
        for call in calls:
            command = " ".join((call.args[1], *call.args[2]))
            self.assertLess(len(command.encode("ascii")), 8000)
            for value in (secret, encoded.decode("ascii"), env["LAB_ADMIN_PASSWORD"]):
                self.assertNotIn(value, command)
                self.assertNotIn(value, powershell(call))
        protocol.send_command_input.assert_called_once_with(
            "shell", f"command-{len(calls) - 1}", encoded + b"\r\n", end=True,
        )
        self.assertIn("population output\n", stdout.getvalue())
        self.assertEqual("population diagnostic\n", stderr.getvalue())
        self.assertNotIn(secret, stdout.getvalue() + stderr.getvalue())
        protocol.close_shell.assert_called_once_with("shell")

    def test_parameter_mapping_and_validation(self):
        dsrm = "Paßword-DSRM!"
        user = "UserPassword!123"
        with patch.dict(os.environ, {"LAB_DSRM_PASSWORD": dsrm, "LAB_USER_PASSWORD": user}, clear=True):
            for filename, parameter, secret in (
                ("promote-dc.ps1", "DsrmPassword", dsrm),
                ("populate.ps1", "UserPassword", user),
            ):
                with self.subTest(filename=filename):
                    name, stdin = winrm_run.script_input(filename)
                    self.assertEqual(name, parameter)
                    self.assertEqual(base64.b64decode(stdin.strip()).decode("utf-8"), secret)
            self.assertEqual(winrm_run.script_input("other.ps1"), ("", None))
        with patch.dict(os.environ, {"LAB_USER_PASSWORD": "too-short"}, clear=True):
            with self.assertRaisesRegex(ValueError, "LAB_DSRM_PASSWORD"):
                winrm_run.script_input("promote-dc.ps1")
            with self.assertRaisesRegex(ValueError, "at least 12"):
                winrm_run.script_input("populate.ps1")

    def test_reboot_after_exit_does_not_replace_remote_status(self):
        for status in (0, 29):
            with self.subTest(status=status):
                protocol = Mock()
                protocol.get_command_output.return_value = (b"", b"", status)
                protocol.cleanup_command.side_effect = ConnectionResetError
                protocol.close_shell.side_effect = ConnectionResetError
                with patch.object(winrm_run, "upload"):
                    self.assertEqual(winrm_run.run_script(protocol, "shell", b"", "", None), status)
                protocol.close_shell.assert_called_once_with("shell")

    def test_failed_hash_prevents_execution_and_cleans_up(self):
        protocol = Mock()
        protocol.get_command_output.side_effect = [(b"", b"", code) for code in (0, 1, 0)]
        with self.assertRaisesRegex(RuntimeError, "SHA-256"):
            winrm_run.run_script(protocol, "shell", b"# example", "UserPassword", b"unused")
        protocol.send_command_input.assert_not_called()
        self.assertIn("Remove-Item -LiteralPath", powershell(protocol.run_command.call_args))
        protocol.close_shell.assert_called_once_with("shell")

    def test_wait_retries_winrm_authentication_and_connection(self):
        failed_auth, failed_connection, ready = Mock(), Mock(), Mock()
        failed_auth.open_shell.side_effect = InvalidCredentialsError
        failed_connection.open_shell.side_effect = ConnectionResetError
        ready.open_shell.return_value = "shell"
        with (
            patch.object(winrm_run, "dc_ready", side_effect=[False, True, True, True]),
            patch.object(winrm_run, "Protocol", side_effect=[failed_auth, failed_connection, ready]),
            patch.object(winrm_run.time, "sleep") as sleep,
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(winrm_run.open_when_ready("administrator", "fake", 30, True), (ready, "shell"))
        self.assertEqual(sleep.call_count, 3)
        failed_auth.transport.close_session.assert_called_once_with()
        failed_connection.transport.close_session.assert_called_once_with()

    def test_populate_readiness_checks_the_expected_dns_target_and_port(self):
        cmd = ["dig", "@10.50.0.10", "+short", "+time=1", "+tries=1", "SRV", "_ldap._tcp.pme.lan"]
        for record, ready in (
            (b"0 100 389 DC01.PME.LAN.\n", True),
            (b"0 100 636 dc01.pme.lan.\n", False),
            (b"0 100 389 other.pme.lan.\n", False),
        ):
            with (
                self.subTest(record=record),
                patch.object(winrm_run.socket, "create_connection") as tcp,
                patch.object(winrm_run.subprocess, "run", return_value=subprocess.CompletedProcess(cmd, 0, record)) as dig,
            ):
                self.assertEqual(winrm_run.dc_ready(True), ready)
                tcp.assert_called_once_with(("10.50.0.10", 5985), timeout=2)
                self.assertEqual(dig.call_args.args[0], cmd)


if __name__ == "__main__":
    unittest.main()
