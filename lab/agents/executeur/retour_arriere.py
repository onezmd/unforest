"""E2: save a rollback point for the lab before the FSMO transfer."""

from datetime import datetime, timezone
from pathlib import Path
import re
import shlex
import tempfile
import time

from samba import DC02, PODMAN, parse_drs_text, replication_status, samba_tool

LAB = Path("/srv/labo")
BACKUPS = LAB / "sauvegardes"
BACKUP_TMP = "/tmp/n9la-backup"
VIRSH = ["virsh", "-c", "qemu:///system"]
VM, SNAPSHOT = "n9la-dc01", "avant-fsmo"
MIN_FREE = 4_000_000_000
TAR_METADATA = ["--xattrs", "--xattrs-include=*", "--acls", "--selinux"]


def free_space(runner):
    result = runner.run(["df", "-B1", "--output=avail", str(LAB)], check=True, timeout=15)
    lines = result.stdout.split()
    if not lines or not re.fullmatch(r"\d+", lines[-1]):
        raise ValueError("Espace libre illisible dans la sortie de df.")
    available = int(lines[-1])
    return available >= MIN_FREE, f"{available} octets libres (minimum {MIN_FREE})."


def snapshots(runner):
    result = runner.run([*VIRSH, "snapshot-list", VM, "--name"], check=True, timeout=30)
    return set(result.stdout.splitlines())


def snapshot_present(runner):
    present = SNAPSHOT in snapshots(runner)
    return present, f"Instantané {SNAPSHOT} {'listé' if present else 'introuvable'}."


def online_backup(runner, path):
    runner.run([*PODMAN, "exec", "dc02", "mkdir", "-m", "700", BACKUP_TMP], check=True, timeout=15)
    try:
        samba_tool(runner, "domain", "backup", "online", f"--targetdir={BACKUP_TMP}",
                   f"--server={DC02}", authenticated=True, timeout=600)
        result = runner.run([*PODMAN, "exec", "dc02", "find", BACKUP_TMP, "-maxdepth", "1",
                             "-type", "f", "-name", "*.tar.bz2", "-printf", "%f\n"], check=True, timeout=15)
        names = result.stdout.splitlines()
        if len(names) != 1 or not re.fullmatch(r"[\w.+-]+\.tar\.bz2", names[0]):
            raise ValueError("Une seule archive .tar.bz2 est attendue dans le conteneur.")
        runner.run([*PODMAN, "cp", f"dc02:{BACKUP_TMP}/{names[0]}", str(path)], check=True, timeout=120)
    finally:
        runner.inspect("Nettoyage de la sauvegarde temporaire", lambda: clean_online_backup(runner))


def clean_online_backup(runner):
    runner.run([*PODMAN, "exec", "dc02", "rm", "-rf", "--", BACKUP_TMP], check=True, timeout=30)
    return True, f"{BACKUP_TMP} supprimé dans dc02."


def start_dc02(runner):
    runner.run([*PODMAN, "start", "dc02"], check=True, timeout=30)
    deadline = time.monotonic() + 120
    detail = "Aucune réponse de samba-tool drs showrepl."
    while (remaining := deadline - time.monotonic()) > 0:
        try:
            result = samba_tool(runner, "drs", "showrepl", check=False, timeout=min(10, remaining))
            if result.returncode == 0:
                ok, detail = replication_status(parse_drs_text(result.stdout))
                if ok:
                    return True, detail
            else:
                detail = f"showrepl a renvoyé le code {result.returncode}."
        except (RuntimeError, ValueError) as error:
            detail = str(error)
        time.sleep(max(0, min(2, deadline - time.monotonic())))
    return False, f"Délai de 120 s écoulé. {detail}"


def exact_backup(runner, path):
    try:
        runner.run([*PODMAN, "stop", "-t", "20", "dc02"], check=True, timeout=45)
        runner.run(["sudo", "-n", "tar", *TAR_METADATA, "-cf", str(path), "-C", str(LAB), "dc02"],
                   check=True, timeout=600)
    finally:
        runner.inspect("Réplication dc02 après redémarrage", lambda: start_dc02(runner))


def artifact(runner, path):
    digest = runner.run(["sudo", "-n", "sha256sum", "--", str(path)], check=True, timeout=120).stdout
    size = runner.run(["sudo", "-n", "stat", "-c", "%s", "--", str(path)], check=True, timeout=15).stdout.strip()
    if not re.match(r"^[0-9a-f]{64}\s", digest) or not re.fullmatch(r"\d+", size):
        raise ValueError(f"Empreinte ou taille illisible pour {path.name}.")
    info = {"chemin": str(path), "sha256": digest[:64], "octets": int(size)}
    runner.artefacts.append(info)
    return info


def verify_archive(runner, path, *, compressed):
    info = artifact(runner, path)
    flag = "-tjf" if compressed else "-tf"
    listing = runner.run(["sudo", "-n", "tar", flag, str(path)], check=True, timeout=180).stdout
    entries = len(listing.splitlines())
    return bool(listing.strip()), (f"{path.name} | SHA-256 {info['sha256']} | {info['octets']} octets"
                                   f" | relue par tar {flag} : {entries} entrée(s)")


def save_file(runner, path, contents, *, mode):
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8") as source:
        source.write(contents)
        source.flush()
        runner.run(["sudo", "-n", "install", "-m", mode, source.name, str(path)], check=True, timeout=15)


def restore_script(timestamp, description, archives):
    hashes = "\n".join(f"{entry['sha256']}  {Path(entry['chemin']).name}" for entry in archives)
    tar_metadata = shlex.join(TAR_METADATA)
    return f'''#!/usr/bin/env bash
# unforest E2 rollback point, created {timestamp} UTC.
set -euo pipefail
cd -- "$(dirname -- "${{BASH_SOURCE[0]}}")"
sha256sum --check <<'SHA256'
{hashes}
SHA256

# An E2 rerun can replace the snapshot while older backup directories still exist.
snapshot_description=$(virsh -c qemu:///system snapshot-dumpxml {VM} {SNAPSHOT} |
    python3 -c 'import sys, xml.etree.ElementTree as ET; print(ET.parse(sys.stdin).findtext("description", ""))')
if [[ "$snapshot_description" != {shlex.quote(description)} ]]; then
    printf '%s\\n' 'The snapshot does not match this backup directory.' >&2
    exit 1
fi

virsh -c qemu:///system snapshot-revert {VM} {SNAPSHOT} --running
podman stop -t 20 dc02
previous=$(mktemp -d -- {LAB}/dc02-before-restore.XXXXXXXX)
mv -T -- {LAB}/dc02 "$previous"
tar {tar_metadata} -xf dc02-data.tar -C {LAB}
podman start dc02
printf 'Previous dc02 data saved at %s\\n' "$previous"
printf '%s\\n' 'Verify both inbound replication directions, DNS, authentication and the FSMO owners.'
printf '%s\\n' 'Compare the live firewall rules with nft-ruleset.txt.'
'''


def run_e2(runner, *, refaire):
    if not runner.inspect("Espace libre sur /srv/labo", lambda: free_space(runner)):
        return
    exists = SNAPSHOT in snapshots(runner)
    if exists and not refaire:
        runner.record("Disponibilité du nom d’instantané", False, f"{SNAPSHOT} existe déjà. Utiliser --refaire.")
        return
    state = runner.run([*VIRSH, "domstate", VM], check=True, timeout=15).stdout.strip()
    runner.record("DC01 en cours d’exécution", state == "running", state or "État introuvable.")
    if state != "running":
        return
    if not runner.password:
        runner.record("Identifiants Samba", False, "LAB_ADMIN_PASSWORD doit être défini.")
        return

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    directory = BACKUPS / f"E2-{stamp}"
    description = f"unforest E2 before FSMO transfer {stamp}"
    runner.run(["sudo", "-n", "mkdir", "-p", "--", str(BACKUPS)], check=True, timeout=15)
    runner.run(["sudo", "-n", "mkdir", "-m", "700", "--", str(directory)], check=True, timeout=15)
    if exists:
        runner.run([*VIRSH, "snapshot-delete", VM, SNAPSHOT], check=True, timeout=600)
    runner.run([*VIRSH, "snapshot-create-as", VM, SNAPSHOT, description], check=True, timeout=600)
    if not runner.inspect("Instantané avant-fsmo", lambda: snapshot_present(runner)):
        return

    online_path = directory / "dc02-online.tar.bz2"
    online_backup(runner, online_path)
    if not runner.inspect("Archive Samba en ligne", lambda: verify_archive(runner, online_path, compressed=True)):
        return

    exact_path = directory / "dc02-data.tar"
    exact_backup(runner, exact_path)
    if not runner.inspect("Archive exacte dc02", lambda: verify_archive(runner, exact_path, compressed=False)):
        return

    ruleset = directory / "nft-ruleset.txt"
    nft = runner.run(["sudo", "-n", "nft", "list", "ruleset"], check=True, timeout=30)
    save_file(runner, ruleset, nft.stdout, mode="600")
    artifact(runner, ruleset)

    script = directory / "restaurer.sh"
    save_file(runner, script, restore_script(stamp, description, runner.artefacts[:2]), mode="700")
    runner.run(["sudo", "-n", "bash", "-n", str(script)], check=True, timeout=15)
    artifact(runner, script)
    runner.record("Script de restauration", True, f"{script} | bash -n OK")
