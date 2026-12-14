"""Run PowerShell on DC01 without writing scripts to the guest."""

import base64
from contextlib import suppress
import os
from pathlib import Path
import sys

SOURCE = Path(__file__).resolve().parents[2] / "source"


def run_ps_in_memory(script_text):
    """Return (stdout bytes, stderr bytes, exit status) from Windows PowerShell."""
    password = os.environ.get("LAB_ADMIN_PASSWORD")
    if not password:
        raise ValueError("Set LAB_ADMIN_PASSWORD before connecting to DC01.")

    # Offline callers can import this module without pywinrm installed.
    if str(SOURCE) not in sys.path:
        sys.path.insert(0, str(SOURCE))
    try:
        import winrm_run
    except ImportError as error:
        raise RuntimeError("Use the lab virtual environment with pywinrm for DC01.") from error

    stdin = base64.b64encode(script_text.encode("utf-8")) + b"\r\n"
    try:
        protocol, shell = winrm_run.open_when_ready(
            r"PME\administrator", password, winrm_run.wait_seconds(), check_dns=False,
        )
        try:
            return winrm_run.capture_powershell(protocol, shell, """
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$bytes = [Convert]::FromBase64String([Console]::ReadLine())
& ([ScriptBlock]::Create([Text.Encoding]::UTF8.GetString($bytes)))
""", stdin)
        finally:
            with suppress(*winrm_run.WINRM_ERRORS):
                protocol.close_shell(shell)
    except winrm_run.WINRM_ERRORS as error:
        raise RuntimeError(f"WinRM collection failed ({type(error).__name__}).") from None
