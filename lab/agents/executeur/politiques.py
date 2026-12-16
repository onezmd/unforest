"""E4: copy the GPO files (SYSVOL) from DC01 to dc02. E5: password, lockout and Kerberos policy in Samba."""

import json
from pathlib import Path
import re
import time

from common.dc01 import run_ps_in_memory
from samba import ADMIN, PODMAN, inbound_dc02, samba_tool

INVENTORY = Path(__file__).resolve().parents[1] / "inventaire" / "out" / "inventaire.json"
SYSVOL = "/var/lib/samba/sysvol/pme.lan"
STAGING = "/tmp/unforest-sysvol"
# Fresh hashes of every policy file, read on DC01 itself (the inventory scan was partial).
DC01_HASHES = r"""
$root = 'C:\Windows\SYSVOL\domain\Policies'
$files = @(Get-ChildItem -LiteralPath $root -Recurse -File | ForEach-Object {
  [pscustomobject]@{ p = $_.FullName.Substring($root.Length + 1).Replace('\', '/');
                     h = (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash.ToLower() } })
$scripts = @(Get-ChildItem -LiteralPath 'C:\Windows\SYSVOL\domain\scripts' -Recurse -File -ErrorAction SilentlyContinue)
ConvertTo-Json -Compress -InputObject @{ files = $files; scripts = $scripts.Count }
"""
KDC = {"kdc:user ticket lifetime": "10", "kdc:service ticket lifetime": "10", "kdc:renewal lifetime": "168"}


def sh(runner, script, *, timeout=120, secret=False):
    """Run a shell snippet inside dc02 (snippets are constants or built from fixed paths only)."""
    if secret:
        command = ["sudo", "-n", "--preserve-env=PASSWD", "podman", "exec", "-e", "PASSWD", "dc02", "sh", "-c", script]
    else:
        command = [*PODMAN, "exec", "dc02", "sh", "-c", script]
    return runner.run(command, env_secret=secret, timeout=timeout)


def dc01_policy_hashes(runner):
    runner.log("$ WinRM DC01 (PowerShell en mémoire)\n" + DC01_HASHES.strip())
    stdout, stderr, status = run_ps_in_memory(DC01_HASHES)
    runner.output(status, stdout, stderr)
    if status:
        raise RuntimeError(f"Lecture des empreintes SYSVOL sur DC01 : code {status}.")
    data = json.loads(stdout.decode("utf-8-sig"))
    return {row["p"]: row["h"] for row in data["files"]}, int(data["scripts"])


def dc02_hashes(runner, root):
    result = sh(runner, f"cd {root} && find . -type f -exec sha256sum {{}} +")
    hashes = {}
    for line in result.stdout.splitlines():
        digest, _, path = line.partition("  ")
        hashes[path.removeprefix("./")] = digest
    return hashes


def same_files(source, copy):
    missing, extra = sorted(source.keys() - copy.keys()), sorted(copy.keys() - source.keys())
    changed = sorted(path for path in source.keys() & copy.keys() if source[path] != copy[path])
    detail = [f"DC01 : {len(source)} fichier(s) | dc02 : {len(copy)} fichier(s)"]
    for label, paths in (("manquants", missing), ("en trop", extra), ("différents", changed)):
        if paths:
            detail.append(f"{label} : " + ", ".join(paths))
    return not (missing or extra or changed) and bool(source), " | ".join(detail)


def run_e4(runner, *, refaire):
    source, scripts = dc01_policy_hashes(runner)
    gpo_dirs = sorted({path.split("/")[0] for path in source})
    runner.record("Empreintes SYSVOL relues sur DC01", len(gpo_dirs) == 6,
                  f"{len(source)} fichier(s) dans {len(gpo_dirs)} dossier(s) de GPO ; scripts NETLOGON : {scripts}")

    fetch = (f"rm -rf {STAGING} && mkdir -p {STAGING} && smbclient //10.50.0.10/SYSVOL -U {ADMIN.replace(chr(92), '/')} "
             f"--use-kerberos=off -c 'prompt OFF; recurse ON; cd pme.lan/Policies; lcd {STAGING}; mget *'")
    result = sh(runner, fetch, secret=True, timeout=300)
    runner.record("Copie depuis \\\\DC01\\SYSVOL (lecture seule)", result.returncode == 0, f"smbclient mget : code {result.returncode}")
    if result.returncode:
        return
    ok = runner.inspect("Empreintes copie = DC01 (avant installation)", lambda: same_files(source, dc02_hashes(runner, STAGING)))
    if not ok:
        return

    # Keep whatever dc02 had, so the rollback is a plain move back.
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    install = (f"set -e; if [ -e {SYSVOL}/Policies ]; then mv {SYSVOL}/Policies {SYSVOL}/Policies.avant-E4-{stamp}; fi; "
               f"cp -a {STAGING} {SYSVOL}/Policies && rm -rf {STAGING}")
    result = sh(runner, install)
    runner.record("Installation dans le SYSVOL de dc02", result.returncode == 0,
                  f"code {result.returncode} ; ancien contenu éventuel : Policies.avant-E4-{stamp}")
    if result.returncode:
        return
    runner.inspect("Empreintes SYSVOL dc02 = DC01", lambda: same_files(source, dc02_hashes(runner, f"{SYSVOL}/Policies")))

    reset = samba_tool(runner, "ntacl", "sysvolreset", check=False, timeout=300)
    runner.record("Droits SYSVOL (ntacl sysvolreset)", reset.returncode == 0, f"code {reset.returncode}")
    check = samba_tool(runner, "ntacl", "sysvolcheck", check=False, timeout=300)
    runner.record("Contrôle des droits (ntacl sysvolcheck)", check.returncode == 0 and not check.stderr.strip(),
                  f"code {check.returncode}" + (f" | {check.stderr.strip()[:300]}" if check.stderr.strip() else ""))

    listing = samba_tool(runner, "gpo", "listall", check=False, timeout=120).stdout
    guids = re.findall(r"(?m)^GPO\s*:\s*(\{[0-9A-Fa-f-]+\})", listing)
    on_disk = {name.casefold() for name in gpo_dirs}
    missing = [guid for guid in guids if guid.casefold() not in on_disk]
    runner.record("samba-tool gpo listall", len(guids) == 6 and not missing,
                  f"{len(guids)} GPO listée(s)" + (f" | sans fichiers : {', '.join(missing)}" if missing else " | toutes ont leurs fichiers"))


def inventory_policy():
    domain = json.loads(INVENTORY.read_text(encoding="utf-8"))["domain"]
    return domain["defaultPasswordPolicy"]


def days(span):
    """'42.00:00:00' -> 42 ; '00:15:00' -> 0 (days part only)."""
    return int(span.split(".")[0]) if "." in span else 0


def minutes(span):
    hours, mins, _ = span.split(".")[-1].split(":")
    return int(hours) * 60 + int(mins)


def expected_settings():
    policy = inventory_policy()
    return {
        "Password complexity": "on" if policy["complexityEnabled"] else "off",
        "Password history length": str(policy["passwordHistoryCount"]),
        "Minimum password length": str(policy["minPasswordLength"]),
        "Minimum password age (days)": str(days(policy["minPasswordAge"])),
        "Maximum password age (days)": str(days(policy["maxPasswordAge"])),
        "Account lockout duration (mins)": str(minutes(policy["lockoutDuration"])),
        "Account lockout threshold (attempts)": str(policy["lockoutThreshold"]),
        "Reset account lockout after (mins)": str(minutes(policy["lockoutObservationWindow"])),
        "Store plaintext passwords": "on" if policy["reversibleEncryptionEnabled"] else "off",
    }


SET_FLAGS = {
    "Password complexity": "--complexity", "Password history length": "--history-length",
    "Minimum password length": "--min-pwd-length", "Minimum password age (days)": "--min-pwd-age",
    "Maximum password age (days)": "--max-pwd-age", "Account lockout duration (mins)": "--account-lockout-duration",
    "Account lockout threshold (attempts)": "--account-lockout-threshold",
    "Reset account lockout after (mins)": "--reset-account-lockout-after", "Store plaintext passwords": "--store-plaintext",
}


def current_settings(runner):
    output = samba_tool(runner, "domain", "passwordsettings", "show").stdout
    return dict(re.findall(r"(?m)^([A-Z][^:\n]+):\s*(\S+)\s*$", output))


def compare(expected, current):
    diff = {key: (current.get(key), value) for key, value in expected.items() if current.get(key) != value}
    return diff, " | ".join(f"{key} = {current.get(key)}" for key in expected)


def kdc_values(runner):
    values = {}
    for name in KDC:
        result = sh(runner, f"testparm -s --parameter-name='{name}' 2>/dev/null")
        values[name] = result.stdout.strip()
    return values


def run_e5(runner, *, refaire):
    expected = expected_settings()
    diff, _ = compare(expected, current_settings(runner))
    if diff:
        flags = [f"{SET_FLAGS[key]}={want}" for key, (_, want) in sorted(diff.items())]
        result = samba_tool(runner, "domain", "passwordsettings", "set", *flags, check=False)
        runner.record("Réglage des mots de passe", result.returncode == 0,
                      f"{len(diff)} valeur(s) corrigée(s) : " + ", ".join(flags))
    else:
        runner.record("Réglage des mots de passe", True,
                      "Déjà identiques à l'inventaire (répliqués depuis DC01 avec l'annuaire) : aucun changement.")
    diff, detail = compare(expected, current_settings(runner))
    runner.record("Mots de passe et verrouillage = inventaire", not diff,
                  detail + (f" | écarts : {diff}" if diff else ""))

    # Kerberos lifetimes: Windows 10 h / 7 d / 600 min = Samba defaults, written explicitly so they are documented.
    before = kdc_values(runner)
    if before != KDC:
        lines = "\\n".join(f"\\t{name} = {value}" for name, value in KDC.items())
        edit = ("set -e; cp -a /etc/samba/smb.conf /etc/samba/smb.conf.avant-E5; "
                + "".join(f"sed -i '/^\\s*{re.escape(name)}\\s*=/d' /etc/samba/smb.conf; " for name in KDC)
                + f"sed -i '0,/^\\[global\\]/s//[global]\\n{lines}/' /etc/samba/smb.conf")
        result = sh(runner, edit)
        runner.record("Durées Kerberos écrites dans smb.conf", result.returncode == 0,
                      f"code {result.returncode} ; copie : /etc/samba/smb.conf.avant-E5")
        if result.returncode:
            return
        runner.run([*PODMAN, "restart", "-t", "20", "dc02"], check=True, timeout=90)
        for _ in range(30):
            if samba_tool(runner, "drs", "showrepl", check=False, timeout=30).returncode == 0:
                break
            time.sleep(4)
    after = kdc_values(runner)
    runner.record("Durées Kerberos (ticket 10 h, service 10 h, renouvellement 7 j)", after == KDC,
                  " | ".join(f"{name} = {value or 'absent'}" for name, value in after.items())
                  + " | décalage d'horloge : 5 min, valeur fixe du KDC Samba = MaxClockSkew de Windows")
    runner.inspect("Réplication après E5", lambda: inbound_dc02(runner))

    blocked = [g["displayName"] for g in json.loads(INVENTORY.read_text(encoding="utf-8"))["gpos"]
               for s in g.get("settings", []) if s.get("name") == "Blocked" and ">false<" not in s.get("value", "")]
    runner.record("Extensions GPO non bloquées (Blocked = false)", not blocked,
                  "Toutes à false dans l'inventaire" if not blocked else "Bloquées : " + ", ".join(blocked))
