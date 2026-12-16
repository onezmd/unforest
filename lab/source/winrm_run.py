#!/usr/bin/env python3
import base64
from contextlib import suppress
import getpass
import hashlib
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import time
import uuid
import warnings

from winrm.exceptions import WinRMError, WinRMOperationTimeoutError, WinRMTransportError
from winrm.protocol import Protocol


HOST = "10.50.0.10"
PORT = 5985
ENDPOINT = f"http://{HOST}:{PORT}/wsman"
PARAMETERS = {
    "promote-dc.ps1": ("DsrmPassword", "LAB_DSRM_PASSWORD"),
    "populate.ps1": ("UserPassword", "LAB_USER_PASSWORD"),
}
WINRM_ERRORS = (OSError, WinRMError, WinRMOperationTimeoutError, WinRMTransportError)
# The chunk is base64 inside a UTF-16LE EncodedCommand. Keep the full command below 8 KB.
CHUNK_SIZE = 1536


def script_input(filename):
    if filename not in PARAMETERS:
        return "", None
    parameter, variable = PARAMETERS[filename]
    secret = os.environ.get(variable)
    if not secret:
        raise ValueError(f"Set {variable}.")
    if len(secret) < 12:
        raise ValueError("Use a complex lab password of at least 12 characters.")
    return parameter, base64.b64encode(secret.encode("utf-8")) + b"\r\n"


def dc_ready(check_dns):
    try:
        with socket.create_connection((HOST, PORT), timeout=2):
            pass
        if not check_dns:
            return True
        result = subprocess.run(
            ["dig", f"@{HOST}", "+short", "+time=1", "+tries=1", "SRV", "_ldap._tcp.pme.lan"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=2, check=False,
        )
        return result.returncode == 0 and bool(re.search(
            rb"^[0-9]+ [0-9]+ 389 dc01\.pme\.lan\.$", result.stdout, re.IGNORECASE | re.MULTILINE,
        ))
    except (OSError, subprocess.TimeoutExpired):
        return False


def open_when_ready(user, password, wait_seconds, check_dns):
    print(f"Waiting for WinRM on {HOST} (up to {wait_seconds} seconds).", flush=True)
    deadline = time.monotonic() + wait_seconds
    last_error = ""
    first_attempt = True
    while first_attempt or time.monotonic() < deadline:
        first_attempt = False
        if dc_ready(check_dns):
            # A failed negotiation can leave the transport without an encryption context.
            protocol = Protocol(
                endpoint=ENDPOINT, transport="ntlm", message_encryption="always",
                username=user, password=password, proxy=None,
            )
            try:
                return protocol, protocol.open_shell(codepage=65001)
            except WINRM_ERRORS as error:
                last_error = f" Last WinRM error: {type(error).__name__}."
                protocol.transport.close_session()
        remaining = deadline - time.monotonic()
        if remaining > 0:
            time.sleep(min(5, remaining))
    raise RuntimeError(f"DC01 did not become ready at {HOST}.{last_error}")


def capture_powershell(protocol, shell, script, stdin=None):
    """Run an in-memory PowerShell command and return (stdout, stderr, status)."""
    # Progress records otherwise reach stderr as CLIXML noise; child scripts inherit this preference.
    script = "$ProgressPreference = 'SilentlyContinue'\n" + script
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    command = protocol.run_command(
        shell, "powershell.exe",
        ["-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-EncodedCommand", encoded],
        console_mode_stdin=False, skip_cmd_shell=True,
    )
    try:
        if stdin is not None:
            protocol.send_command_input(shell, command, stdin, end=True)
        return protocol.get_command_output(shell, command)
    finally:
        with suppress(*WINRM_ERRORS):
            protocol.cleanup_command(shell, command)


def run_powershell(protocol, shell, script, stdin=None):
    stdout, stderr, status = capture_powershell(protocol, shell, script, stdin)
    print(stdout.decode("utf-8", errors="replace"), end="", flush=True)
    print(stderr.decode("utf-8", errors="replace"), end="", file=sys.stderr, flush=True)
    return status


def upload(protocol, shell, path, data):
    for offset in range(0, max(1, len(data)), CHUNK_SIZE):
        chunk = base64.b64encode(data[offset:offset + CHUNK_SIZE]).decode("ascii")
        mode = "Append" if offset else "CreateNew"
        # A DC01 built before the rename only has C:\n9la: the first chunk creates the folder when it is missing.
        folder = "" if offset else f"$null = New-Item -ItemType Directory -Force -Path (Split-Path -LiteralPath '{path}')\n"
        status = run_powershell(protocol, shell, f"""
$ErrorActionPreference = 'Stop'
{folder}$bytes = [Convert]::FromBase64String('{chunk}')
$file = [IO.File]::Open('{path}', '{mode}')
try {{ $file.Write($bytes, 0, $bytes.Length) }} finally {{ $file.Dispose() }}
""")
        if status:
            raise RuntimeError(f"Upload failed at byte {offset} (exit {status}).")

    digest = hashlib.sha256(data).hexdigest()
    status = run_powershell(protocol, shell, f"""
$ErrorActionPreference = 'Stop'
if ((Get-FileHash -LiteralPath '{path}' -Algorithm SHA256).Hash -ne '{digest}') {{
    throw 'Uploaded script SHA-256 mismatch.'
}}
""")
    if status:
        raise RuntimeError("Could not verify the uploaded script SHA-256 on DC01.")


def run_script(protocol, shell, data, parameter, stdin):
    path = rf"C:\unforest\unforest-{uuid.uuid4()}.ps1"
    try:
        upload(protocol, shell, path, data)
        return run_powershell(protocol, shell, f"""
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$path = '{path}'
$parameter = '{parameter}'
try {{
    $arguments = @{{}}
    if ($parameter) {{
        $bytes = [Convert]::FromBase64String([Console]::ReadLine())
        $arguments[$parameter] = ConvertTo-SecureString ([Text.Encoding]::UTF8.GetString($bytes)) -AsPlainText -Force
    }}
    $global:LASTEXITCODE = 0
    & $path @arguments
    exit $LASTEXITCODE
}} finally {{
    Remove-Item -LiteralPath $path -ErrorAction SilentlyContinue
}}
""", stdin)
    except (RuntimeError, *WINRM_ERRORS, KeyboardInterrupt):
        # Also remove a partial upload if execution never reached the guest's finally block.
        with suppress(*WINRM_ERRORS):
            run_powershell(protocol, shell, f"Remove-Item -LiteralPath '{path}' -ErrorAction SilentlyContinue")
        raise
    finally:
        # Promotion can reboot the guest after the exit status has been collected.
        with suppress(*WINRM_ERRORS):
            protocol.close_shell(shell)


def wait_seconds():
    wait = os.environ.get("LAB_WAIT_SECONDS") or "3600"
    if not re.fullmatch(r"0|[1-9][0-9]{0,4}", wait):
        raise ValueError("LAB_WAIT_SECONDS must be an integer from 0 to 99999.")
    return int(wait)


def main(argv):
    if len(argv) != 1 or not argv[0].endswith(".ps1") or not Path(argv[0]).is_file():
        raise ValueError("Usage: winrm_run.py <file.ps1>")
    file = Path(argv[0]).resolve()
    wait = wait_seconds()
    parameter, stdin = script_input(file.name)
    check_dns = parameter == "UserPassword"
    if check_dns and not shutil.which("dig"):
        raise ValueError("Install dig to wait for AD DNS.")
    try:
        data = file.read_bytes()
    except OSError:
        raise ValueError(f"Cannot read {file}.") from None
    user = os.environ.get("LAB_WINRM_USER") or "administrator"
    password = os.environ.pop("LAB_ADMIN_PASSWORD", None)
    for _, variable in PARAMETERS.values():
        os.environ.pop(variable, None)
    if password is None:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            password = getpass.getpass("DC01 Administrator password: ")
    protocol, shell = open_when_ready(user, password, wait, check_dns)
    return run_script(protocol, shell, data, parameter, stdin)


if __name__ == "__main__":
    try:
        raise SystemExit(main(sys.argv[1:]))
    except (ValueError, RuntimeError) as error:
        raise SystemExit(str(error)) from None
    except (EOFError, getpass.GetPassWarning):
        raise SystemExit("Set LAB_ADMIN_PASSWORD or run from a terminal to enter the password.") from None
    except WINRM_ERRORS as error:
        raise SystemExit(f"Could not run the script on DC01 ({type(error).__name__}).") from None
