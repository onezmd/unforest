"""Save lab rollback points before the FSMO transfer and before stopping DC01."""

from datetime import datetime, timezone
from pathlib import Path
import re
import shlex
import tempfile
import time

import fichiers
from runner import write_artifact
from samba import DC02, PODMAN, parse_drs_text, replication_status, samba_tool
from common import noms

LAB = Path("/srv/labo")
BACKUPS = LAB / "sauvegardes"
BACKUP_TMP = "/tmp/unforest-backup"
VIRSH = ["virsh", "-c", "qemu:///system"]
VM, SNAPSHOT = noms.VM, "avant-fsmo"
E12_SNAPSHOT = "avant-arret"
MIN_FREE = 4_000_000_000
TAR_METADATA = ["--xattrs", "--xattrs-include=*", "--acls", "--selinux"]


def free_space(runner, directory=LAB, minimum=MIN_FREE):
    result = runner.run(["df", "-B1", "--output=avail", str(directory)], check=True, timeout=15)
    lines = result.stdout.split()
    if not lines or not re.fullmatch(r"\d+", lines[-1]):
        raise ValueError("Espace libre illisible dans la sortie de df.")
    available = int(lines[-1])
    return available >= minimum, f"{available} octets libres (minimum {minimum})."


def snapshots(runner):
    result = runner.run([*VIRSH, "snapshot-list", VM, "--name"], check=True, timeout=30)
    return set(result.stdout.splitlines())


def snapshot_present(runner, name=SNAPSHOT):
    present = name in snapshots(runner)
    return present, f"Instantané {name} {'listé' if present else 'introuvable'}."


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
        cleaned = runner.inspect("Nettoyage de la sauvegarde temporaire", lambda: clean_online_backup(runner))
    return cleaned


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
        replicated = runner.inspect("Réplication dc02 après redémarrage", lambda: start_dc02(runner))
    return replicated


def checksum(runner, path, *, timeout):
    digest = runner.run(["sudo", "-n", "sha256sum", "--", str(path)], check=True, timeout=timeout).stdout
    if not re.match(r"^[0-9a-f]{64}\s", digest):
        raise ValueError(f"Empreinte illisible pour {path.name}.")
    return digest[:64]


def file_size(runner, path):
    size = runner.run(["sudo", "-n", "stat", "-c", "%s", "--", str(path)], check=True, timeout=15).stdout.strip()
    if not re.fullmatch(r"\d+", size):
        raise ValueError(f"Taille illisible pour {path.name}.")
    return int(size)


def artifact(runner, path, *, timeout=120):
    info = {"chemin": str(path), "sha256": checksum(runner, path, timeout=timeout), "octets": file_size(runner, path)}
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


def dc01_running(runner):
    state = runner.run([*VIRSH, "domstate", VM], check=True, timeout=15).stdout.strip()
    return state == "running", state or "État introuvable."


def container_running(runner, name):
    info = fichiers.container_info(runner, name=name)
    running = bool(info and info.get("State", {}).get("Running"))
    return running, f"{name} : {'en service' if running else 'indisponible'}."


def start_fichiers(runner):
    runner.run([*PODMAN, "start", fichiers.NAME], check=True, timeout=30)
    return True, f"{fichiers.NAME} redémarré."


def fichiers_backup(runner, path):
    data = Path(fichiers.DATA)
    try:
        runner.run([*PODMAN, "stop", "-t", "20", fichiers.NAME], check=True, timeout=45)
        # Samba stores Windows ACLs in security.NTACL extended attributes.
        runner.run(["sudo", "-n", "tar", *TAR_METADATA, "-cf", str(path), "-C", str(data.parent), data.name],
                   check=True, timeout=600)
    finally:
        restarted = runner.inspect("Redémarrage de fichiers", lambda: start_fichiers(runner))
    return restarted


def restore_e12_script(stamp, description, archives):
    hashes = "\n".join(f"{entry['sha256']}  {Path(entry['chemin']).name}" for entry in archives)
    tar_metadata = shlex.join(TAR_METADATA)
    return f'''#!/usr/bin/env bash
# unforest E12 rollback point, created {stamp} UTC.
set -euo pipefail
export LC_ALL=C  # stable sha256sum and virsh output
if (( $# )) && {{ (( $# != 1 )) || [[ "$1" != --verifier ]]; }}; then
    printf '%s\\n' 'Usage: restaurer.sh [--verifier]' >&2
    exit 2
fi
cd -- "$(dirname -- "${{BASH_SOURCE[0]}}")"
sha256sum --check <<'SHA256'
{hashes}
SHA256
tar -tjf dc02-online.tar.bz2 >/dev/null
tar -tf dc02-data.tar >/dev/null
tar -tf fichiers-data.tar >/dev/null

# An E12 rerun can replace the snapshot while older backup directories still exist.
snapshot_description=$(virsh -c qemu:///system snapshot-dumpxml {VM} {E12_SNAPSHOT} |
    python3 -c 'import sys, xml.etree.ElementTree as ET; print(ET.parse(sys.stdin).findtext("description", ""))')
if [[ "$snapshot_description" != {shlex.quote(description)} ]]; then
    printf '%s\\n' 'The snapshot does not match this backup directory.' >&2
    exit 1
fi
if [[ "${{1:-}}" == --verifier ]]; then
    exit 0
fi

restore_data() {{
    local name=$1 data=$2 previous
    previous=$(mktemp -d -- "$data-before-restore.XXXXXXXX")
    podman stop -t 20 "$name"
    mv -T -- "$data" "$previous"
    printf 'Previous %s data saved at %s\\n' "$name" "$previous"
    tar {tar_metadata} -xf "$name-data.tar" -C "$(dirname -- "$data")"
    podman start "$name"
}}

virsh -c qemu:///system snapshot-revert {VM} {E12_SNAPSHOT} --running
restore_data dc02 {LAB}/dc02
restore_data {fichiers.NAME} {fichiers.DATA}
printf '%s\\n' 'Verify replication, DNS, authentication, the file server trust and share permissions.'
printf '%s\\n' 'Compare the live firewall rules with nft-ruleset.txt.'
'''


def check_e12_restore(runner, script):
    runner.run(["sudo", "-n", "bash", "-n", str(script)], check=True, timeout=15)
    runner.run(["sudo", "-n", "bash", str(script), "--verifier"], check=True, timeout=900)
    return True, "Syntaxe, empreintes, archives et instantané vérifiés."


def save_e12_report(runner, directory, image, image_id):
    lines = ["# E12 — Instantané final", "", f"- DC01 : instantané `{E12_SNAPSHOT}`.",
             f"- Image fichiers : `{image}` (`{image_id}`)."]
    lines.extend(f"- `{Path(entry['chemin']).name}` — {entry['octets']} octets, SHA-256 `{entry['sha256'][:12]}`."
                 for entry in runner.artefacts if Path(entry["chemin"]).parent == directory)
    lines.extend([
        "", "## Retour arrière", "",
        f"Depuis le serveur du labo, lancer `sudo -n bash {directory}/restaurer.sh --verifier`.",
        "Pour restaurer DC01, dc02 et fichiers, relancer la même commande sans `--verifier`.",
        "Le script déplace les données actuelles dans des dossiers à part avant de restaurer les archives.",
        "", "## Feu vert pour E13", "",
        "E13 éteint DC01. Il ne démarre que si le responsable a signé ce fichier sur le serveur du labo :",
        "`lab/agents/executeur/decisions/go-E13.json`", "",
        "```json",
        '{"decision": "go", "approuve_par": "Nom Prénom", "date": "AAAA-MM-JJ", "periode_observation_minutes": 30}',
        "```", "",
        "Sans ce fichier, ou avec `\"decision\": \"no-go\"`, DC01 reste allumé.", "",
    ])
    report = "\n".join(lines)
    path = directory / "go-nogo.md"
    save_file(runner, path, report, mode="600")
    artifact(runner, path)
    write_artifact(runner, runner.out / "E12" / path.name, report.encode("utf-8"))


def run_e12(runner, *, refaire):
    if not runner.inspect("Espace libre sur /srv/labo", lambda: free_space(runner)):
        return
    if not runner.inspect("DC01 en cours d’exécution", lambda: dc01_running(runner)):
        return
    for name in ("dc02", fichiers.NAME):
        if not runner.inspect(f"Conteneur {name} en service", lambda: container_running(runner, name)):
            return
    runner.record("Identifiants Samba", bool(runner.password),
                  "LAB_ADMIN_PASSWORD défini." if runner.password else "LAB_ADMIN_PASSWORD doit être défini.")
    if not runner.password:
        return

    exists = E12_SNAPSHOT in snapshots(runner)
    if exists and not refaire:
        runner.record("Disponibilité du nom d’instantané", False, f"{E12_SNAPSHOT} existe déjà. Utiliser --refaire.")
        return
    runner.record("Disponibilité du nom d’instantané", True,
                  f"{E12_SNAPSHOT} sera remplacé." if exists else f"{E12_SNAPSHOT} est disponible.")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    directory = BACKUPS / f"E12-{stamp}"
    description = f"unforest E12 before stopping DC01 {stamp}"
    # A new snapshot can invalidate the report from an earlier run.
    (runner.out / "E12" / "go-nogo.md").unlink(missing_ok=True)
    if exists:
        runner.run([*VIRSH, "snapshot-delete", VM, E12_SNAPSHOT], check=True, timeout=600)
    runner.run([*VIRSH, "snapshot-create-as", VM, E12_SNAPSHOT, description], check=True, timeout=600)
    if not runner.inspect("Instantané avant-arret", lambda: snapshot_present(runner, E12_SNAPSHOT)):
        return
    runner.run(["sudo", "-n", "mkdir", "-p", "--", str(BACKUPS)], check=True, timeout=15)
    runner.run(["sudo", "-n", "mkdir", "-m", "700", "--", str(directory)], check=True, timeout=15)

    archive_start = len(runner.artefacts)
    online_path = directory / "dc02-online.tar.bz2"
    if not online_backup(runner, online_path):
        return
    if not runner.inspect("Archive Samba en ligne", lambda: verify_archive(runner, online_path, compressed=True)):
        return

    exact_path = directory / "dc02-data.tar"
    if not exact_backup(runner, exact_path):
        return
    if not runner.inspect("Archive exacte dc02", lambda: verify_archive(runner, exact_path, compressed=False)):
        return

    fichiers_path = directory / "fichiers-data.tar"
    if not fichiers_backup(runner, fichiers_path):
        return
    if not runner.inspect("Archive exacte fichiers", lambda: verify_archive(runner, fichiers_path, compressed=False)):
        return
    if not runner.inspect("Relation d’approbation fichiers", lambda: fichiers.trust(runner, attempts=15)):
        return
    archives = runner.artefacts[archive_start:]

    image = f"localhost/{fichiers.IMAGE}:e12-{stamp}"
    image_id = runner.run([*PODMAN, "commit", fichiers.NAME, image], check=True, timeout=600).stdout.strip()
    image_ok = bool(re.fullmatch(r"(?:sha256:)?[0-9a-f]{64}", image_id))
    runner.record("Image fichiers consignée", image_ok,
                  f"{image} | {image_id}" if image_ok else f"Identifiant illisible pour {image}.")
    if not image_ok:
        return

    xml = directory / "dc01.xml"
    dump = runner.run([*VIRSH, "dumpxml", VM], check=True, timeout=30)
    save_file(runner, xml, dump.stdout, mode="600")
    artifact(runner, xml)

    ruleset = directory / "nft-ruleset.txt"
    nft = runner.run(["sudo", "-n", "nft", "list", "ruleset"], check=True, timeout=30)
    save_file(runner, ruleset, nft.stdout, mode="600")
    artifact(runner, ruleset)

    script = directory / "restaurer.sh"
    save_file(runner, script, restore_e12_script(stamp, description, archives), mode="700")
    artifact(runner, script)
    if not runner.inspect("Restauration testée à sec", lambda: check_e12_restore(runner, script)):
        return
    save_e12_report(runner, directory, image, image_id)
