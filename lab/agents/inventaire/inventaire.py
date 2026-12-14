#!/usr/bin/env python3
"""Collect and analyse a schema-1 snapshot of the PME Dupont source lab."""

import argparse
import base64
from collections import Counter
from contextlib import suppress
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile


HERE = Path(__file__).resolve().parent
BEGIN = "N9LA-INVENTORY-BEGIN"
END = "N9LA-INVENTORY-END"
SECTIONS = {
    "domain": dict, "ous": list, "users": list, "groups": list, "computers": list,
    "gpos": list, "sysvol": list, "shares": list, "dns": list, "server": dict,
    "errors": list, "meta": dict,
}
FSMO_ROLES = ("pdcEmulator", "ridMaster", "infrastructureMaster", "schemaMaster", "domainNamingMaster")
# DC02 runs Samba 4.22 with ad dc functional level = 2016.
SAMBA_LEVELS = {"2008r2", "2012", "2012r2", "2016"}
ACCOUNT_POLICY_NAMES = {
    "cleartextpassword", "lockoutbadcount", "lockoutduration", "lockoutthreshold",
    "maximumpasswordage", "minimumpasswordage", "minimumpasswordlength",
    "minimumpasswordlengthaudit", "passwordcomplexity", "passwordhistorysize",
    "relaxminimumpasswordlengthlimits", "resetlockoutcount",
}


def collect_remote():
    password = os.environ.get("LAB_ADMIN_PASSWORD")
    if not password:
        raise ValueError("Set LAB_ADMIN_PASSWORD before collecting from DC01.")

    # Keep --from-file usable without pywinrm or a network connection.
    sys.path.insert(0, str(HERE.parents[1] / "source"))
    try:
        import winrm_run
    except ImportError as error:
        raise RuntimeError("Run online collection with the lab virtual environment (pywinrm).") from error

    script = (HERE / "collect.ps1").read_text(encoding="utf-8-sig")
    stdin = base64.b64encode(script.encode("utf-8")) + b"\r\n"
    try:
        protocol, shell = winrm_run.open_when_ready(
            r"PME\administrator", password, winrm_run.wait_seconds(), check_dns=False,
        )
        try:
            # Execute in memory. The provisioning runner's upload path creates a guest file.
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


def extract_inventory(raw):
    lines = raw.decode("utf-8-sig").split("\n")
    markers = [(index, line.strip()) for index, line in enumerate(lines) if line.strip() in (BEGIN, END)]
    if [marker for _, marker in markers] != [BEGIN, END]:
        raise ValueError(f"Expected exactly one {BEGIN} / {END} marker pair in order.")
    try:
        return json.loads("\n".join(lines[markers[0][0] + 1:markers[1][0]]))
    except json.JSONDecodeError as error:
        raise ValueError(f"Invalid inventory JSON: {error}") from None


def validate_inventory(inventory):
    if not isinstance(inventory, dict):
        raise ValueError("Inventory JSON must be an object.")
    for key, expected_type in SECTIONS.items():
        if key not in inventory:
            raise ValueError(f"Missing required inventory key '{key}'.")
        if not isinstance(inventory[key], expected_type):
            expected = "array" if expected_type is list else "object"
            raise ValueError(f"Inventory key '{key}' must be an {expected}.")
        if expected_type is list and any(not isinstance(item, dict) for item in inventory[key]):
            raise ValueError(f"Inventory key '{key}' must contain only objects.")
    if inventory["meta"].get("schema") != "1":
        raise ValueError("Unsupported inventory schema. Expected meta.schema to be '1'.")


KERBEROS_POLICY_NAMES = {"maxticketage", "maxrenewage", "maxserviceage", "maxclockskew", "ticketvalidateclient"}
DEFAULT_GPOS = {"default domain policy", "default domain controllers policy"}


def classify_setting(setting, default_gpo=False):
    extension = setting.get("extension", "").casefold()
    name = setting.get("name", "").casefold()
    location = setting.get("raw_path", "").casefold()
    if extension == "security" and name in ACCOUNT_POLICY_NAMES:
        return "gpo-samba-policy", "info", "Password or lockout setting covered by Samba domain policy."
    if extension in {"drive maps", "drive maps preferences", "scripts", "logon scripts"}:
        return "gpo-linux-login", "warning", "Needs a Linux equivalent (pam_mount/autofs or a login script)."
    value = str(setting.get("value", "")).casefold().strip()
    removable_deny = (
        ("removablestoragedevices" in location and name.startswith("deny"))
        or ("removable storage" in name and "deny" in name)
        or (extension in {"removable storage", "removable storage access"} and "deny" in name)
    )
    if removable_deny and value not in {"0", "false", "disabled"} and not re.search(
        r"<(?:[\w-]+:)?state>\s*disabled\s*</", value,
    ):
        return "gpo-removable-storage", "warning", "Removable storage deny needs a udev/USBGuard equivalent."
    if extension == "registry":
        return "gpo-registry", "warning", "Windows-only registry policy. Translate with ADSys/dconf/polkit or drop."
    if extension == "security" and name in KERBEROS_POLICY_NAMES:
        return "gpo-kerberos-policy", "info", "Kerberos policy: set the matching Samba KDC options."
    if extension == "security" and default_gpo:
        return ("gpo-security-default", "info",
                "Windows default security setting. Samba provisions its own default GPOs: compare, do not copy.")
    if extension == "security":
        return "gpo-security-review", "warning", "Security setting needs review for a Samba/Linux equivalent."
    return "gpo-unknown-extension", "blocker", "Unknown GPO extension, needs human review."


def make_findings(inventory):
    findings = {}

    def add(rule, severity, category, subject, message, evidence):
        identity = json.dumps([subject, evidence], sort_keys=True, ensure_ascii=False)
        suffix = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:16]
        finding_id = f"{rule}-{suffix}"
        findings[finding_id] = {
            "id": finding_id, "severity": severity, "category": category,
            "object": subject, "message": message, "evidence": evidence,
        }

    gpo_names = {gpo["id"]: gpo.get("displayName") or gpo["id"] for gpo in inventory["gpos"]}
    for folder in inventory["sysvol"]:
        files = folder.get("files", [])
        if files:
            gpo_id = folder["gpoId"]
            add("sysvol-copy", "warning", "migration", gpo_names.get(gpo_id, gpo_id),
                "Samba does not replicate SYSVOL. Copy the GPO files.",
                {"gpoId": gpo_id, "paths": sorted(file["path"] for file in files)})

    for gpo in inventory["gpos"]:
        for setting in gpo.get("settings", []):
            default_gpo = (gpo.get("displayName") or "").casefold() in DEFAULT_GPOS
            rule, severity, message = classify_setting(setting, default_gpo)
            add(rule, severity, "gpo", gpo_names[gpo["id"]], message, {"gpoId": gpo["id"], **setting})

    for share in inventory["shares"]:
        name = share["name"]
        if share.get("folderEnumerationMode", "").casefold() == "accessbased":
            add("share-abe", "info", "acl", name,
                "Preserve Access-Based Enumeration with Samba access based share enum / hide unreadable.",
                {"folderEnumerationMode": share["folderEnumerationMode"]})
        if share.get("truncated"):
            add("share-scan-truncated", "warning", "collection", name,
                "Share totals or child ACLs cover a partial scan.",
                {"reasons": share.get("truncationReasons", []), "scannedItems": share.get("scannedItems"),
                 "fileStatsComplete": share.get("fileStatsComplete")})

        acl_layers = (
            ("share", share.get("shareAcl", [])),
            ("ntfs-root", (share.get("rootAcl") or {}).get("aces", [])),
            ("ntfs-child", share.get("explicitAces", [])),
        )
        for layer, aces in acl_layers:
            for ace in aces:
                if ace.get("type", "").casefold() == "deny":
                    add("share-deny-ace", "warning", "acl", name, "Reproduce the deny ACE with Samba ACLs.",
                        {"layer": layer, **ace})
                if layer == "ntfs-child":
                    add("share-child-ace", "warning", "acl", name, "Reproduce the explicit child ACE with Samba ACLs.",
                        ace)

    for user in inventory["users"]:
        sam = user["sam"]
        if "lastLogonTimestamp" in user and user["lastLogonTimestamp"] is None:
            add("user-no-logon", "info", "user", sam, "No replicated logon timestamp is recorded.",
                {"lastLogonTimestamp": None})
        if user.get("enabled") is False:
            add("user-disabled", "info", "user", sam, "Account is disabled.", {"enabled": False})
        if user.get("passwordNeverExpires") is True:
            add("user-password-no-expiry", "warning", "user", sam, "Account password is configured to never expire.",
                {"passwordNeverExpires": True})
        if user.get("adminCount") == 1:
            add("user-admin-count", "warning", "user", sam, "Review current and past privileged membership.",
                {"adminCount": 1})

    domain = inventory["domain"]
    domain_name = domain.get("dnsName", "pme.lan")
    roles = domain.get("fsmo", {})
    if all((roles.get(role) or "").casefold().split(".")[0] == "dc01" for role in FSMO_ROLES):
        add("domain-fsmo-dc01", "info", "migration", domain_name, "Plan to transfer all five FSMO roles from DC01.",
            {"fsmo": roles})

    levels = {key: domain.get(key) for key in ("domainFunctionalLevel", "forestFunctionalLevel")}
    if any(levels.values()):
        normalized = {
            re.sub(r"^windows|(?:domain|forest)$", "", (level or "").casefold())
            for level in levels.values()
        }
        supported = normalized <= SAMBA_LEVELS
        message = (
            "Both functional levels are supported by the lab Samba 4.22 configuration."
            if supported else
            "Confirm both functional levels against the lab Samba 4.22 configuration before migration."
        )
        add("domain-functional-levels", "info", "migration", domain_name, message, {"samba": "4.22", **levels})

    for error in inventory["errors"]:
        add("collector-error", "warning", "collection", error["section"], error["message"], error)

    return sorted(findings.values(), key=lambda finding: finding["id"])


def summary(inventory, findings):
    counts = [
        f"{key}: {len(inventory[key]) if expected_type is list else int(bool(inventory[key]))}"
        for key, expected_type in SECTIONS.items() if key != "meta"
    ]
    severities = Counter(finding["severity"] for finding in findings)
    severity_counts = ", ".join(f"{key}={severities[key]}" for key in ("blocker", "warning", "info"))
    return "\n".join([
        f"Inventory for {inventory['domain'].get('dnsName', 'pme.lan')}",
        ", ".join(counts),
        f"Findings: {len(findings)} ({severity_counts})",
        "",
    ])


def write_output(path, data):
    # Publish complete files and keep inventory data private on the lab host.
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temp_path = Path(handle.name)
        try:
            handle.write(data)
            handle.close()
            temp_path.replace(path)
        finally:
            temp_path.unlink(missing_ok=True)


def write_json(path, data):
    payload = json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False)
    write_output(path, (payload + "\n").encode("utf-8"))


def event(out, state, message):
    data = {"ts": datetime.now(timezone.utc).isoformat(), "agent": "inventaire", "state": state, "message": message}
    with (out / "events.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(data, ensure_ascii=False) + "\n")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--from-file", type=Path, help="Replay saved collector stdout instead of connecting to DC01")
    parser.add_argument("--out", type=Path, default=HERE / "out", help="Output directory")
    args = parser.parse_args(argv)
    out = args.out

    try:
        out.mkdir(mode=0o700, parents=True, exist_ok=True)
        event(out, "start", "Inventory started.")
        if args.from_file is None:
            event(out, "collecting", "Reading DC01 over WinRM.")
            raw, _, status = collect_remote()
        else:
            event(out, "collecting", "Reading saved collector stdout.")
            raw = args.from_file.read_bytes()
            status = 0
        write_output(out / "raw.txt", raw)
        if status:
            raise RuntimeError(f"PowerShell collector exited with status {status}. See {out / 'raw.txt'}.")

        event(out, "analysing", "Validating the inventory and evaluating migration rules.")
        inventory = extract_inventory(raw)
        validate_inventory(inventory)
        findings = make_findings(inventory)
        report = summary(inventory, findings)
        write_json(out / "inventaire.json", inventory)
        write_json(out / "findings.json", findings)
        write_output(out / "summary.txt", report.encode("utf-8"))
        event(out, "done", f"Inventory written with {len(findings)} findings.")
        print(report, end="")
        return 0
    except (OSError, RuntimeError, TypeError, ValueError, KeyError) as error:
        with suppress(OSError):
            event(out, "error", str(error))
        print(f"Inventory failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
