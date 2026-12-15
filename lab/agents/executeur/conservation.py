"""E15: preserve DC01 and a fresh dc02 backup before removal."""

from datetime import datetime, timezone
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import arret
from retour_arriere import VIRSH, VM, artifact, checksum, container_running, file_size, free_space
from retour_arriere import online_backup, save_file, snapshot_present, snapshots, verify_archive
from runner import write_artifact

DECISION = arret.DECISION.with_name("accord-retrait-E15.json")
SIGN_OFF = "Accord écrit pour le retrait de DC01"
DATA = Path("/srv/donnees")
ROOT = DATA / "unforest-conservation"
SNAPSHOT = "avant-retrait"


def disk_source(runner):
    listing = runner.run([*VIRSH, "domblklist", VM, "--details"], check=True, timeout=30).stdout
    rows = [line.split(None, 3) for line in listing.splitlines()]
    disks = [row for row in rows if row[1:2] == ["disk"]]
    if len(disks) != 1 or len(disks[0]) != 4 or disks[0][0] != "file" or not disks[0][3].startswith("/"):
        raise ValueError("Un seul disque de type fichier avec un chemin absolu est attendu.")
    return Path(disks[0][3])


def cold_snapshot(runner, stamp):
    if SNAPSHOT not in snapshots(runner):
        runner.run([*VIRSH, "snapshot-create-as", VM, SNAPSHOT, f"unforest E15 avant retrait {stamp}", "--atomic"],
                   check=True, timeout=600)
    if not runner.inspect("Instantané avant-retrait", lambda: snapshot_present(runner, SNAPSHOT)):
        return
    xml = runner.run([*VIRSH, "snapshot-dumpxml", VM, SNAPSHOT], check=True, timeout=30).stdout
    try:
        valid = ET.fromstring(xml).findtext("description", "").startswith("unforest E15")
    except ET.ParseError:
        valid = False
    runner.record("Origine de l’instantané", valid,
                  "Instantané E15." if valid else "Description absente, illisible ou étrangère à E15.")
    return xml if valid else None


def verify_copy(runner, source, copy):
    digest = checksum(runner, source, timeout=3600)
    if artifact(runner, copy, timeout=3600)["sha256"] != digest:
        return False, "Les empreintes SHA-256 du disque et de sa copie diffèrent."
    result = runner.run(["sudo", "-n", "qemu-img", "info", "-U", "--output=json", str(copy)],
                        check=True, timeout=120)
    info = json.loads(result.stdout)
    entries = info.get("snapshots") if isinstance(info, dict) else None
    if not isinstance(entries, list) or not any(isinstance(s, dict) and s.get("name") == SNAPSHOT for s in entries):
        return False, "Instantané avant-retrait introuvable dans la copie."
    return True, f"Instantané avant-retrait présent, SHA-256 identique : {digest}."


def save_metadata(runner, directory, snapshot_xml, approver, when):
    def save(name, contents):
        path = directory / name
        save_file(runner, path, runner.redact(contents), mode="600")
        return artifact(runner, path)

    save("dc01.xml", runner.run([*VIRSH, "dumpxml", VM], check=True, timeout=30).stdout)
    save("avant-retrait.xml", snapshot_xml)
    files = [item for item in runner.artefacts if Path(item["chemin"]).parent == directory]
    sums = "".join(f"{item['sha256']}  {Path(item['chemin']).name}\n" for item in files)
    files.append(save("SHA256SUMS", sums))
    lines = ["# E15 — Conservation avant retrait de DC01", "", f"Accord donné par {approver} le {when}.",
             f"Dossier : `{directory}`.", f"Instantané : `{SNAPSHOT}`.", ""]
    lines.extend(f"- `{Path(item['chemin']).name}` — {item['octets']} octets, SHA-256 `{item['sha256']}`."
                 for item in files)
    lines.extend(["", "Aucune modification du domaine. DC01 reste éteint et les archives restent disponibles.", ""])
    write_artifact(runner, runner.out / "E15" / "conservation.md", runner.redact("\n".join(lines)).encode("utf-8"))


def run_e15(runner, *, refaire):
    try:
        approver, when, _ = arret.approval(DECISION, require_minutes=False)
    except (OSError, ValueError) as error:
        runner.record(SIGN_OFF, False, str(error))
        return
    runner.record(SIGN_OFF, True, f"Accord donné par {approver} le {when}.")
    if not runner.password:
        runner.record("Identifiants Samba", False, "LAB_ADMIN_PASSWORD doit être défini.")
        return
    if not runner.inspect("DC01 éteint", lambda: arret.dc01_off(runner)):
        return
    if not runner.inspect("Conteneur dc02 en service", lambda: container_running(runner, "dc02")):
        return
    try:
        source = disk_source(runner)
    except (OSError, RuntimeError, ValueError) as error:
        runner.record("Disque unique de DC01", False, str(error))
        return
    runner.record("Disque unique de DC01", True, str(source))
    if not runner.inspect("Espace libre sur /srv/donnees",
                          lambda: free_space(runner, DATA, file_size(runner, source) + 2_000_000_000)):
        return

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    directory = ROOT / f"E15-{stamp}"
    runner.run(["sudo", "-n", "mkdir", "-p", "--", str(ROOT)], check=True, timeout=15)
    runner.run(["sudo", "-n", "mkdir", "-m", "700", "--", str(directory)], check=True, timeout=15)
    archive = directory / "dc02-online.tar.bz2"
    if not online_backup(runner, archive):
        return
    if not runner.inspect("Archive Samba en ligne", lambda: verify_archive(runner, archive, compressed=True)):
        return
    if not runner.inspect("DC01 éteint avant l’instantané", lambda: arret.dc01_off(runner)):
        return
    xml = cold_snapshot(runner, stamp)
    if not xml or not runner.inspect("DC01 éteint avant la copie", lambda: arret.dc01_off(runner)):
        return
    copy = directory / f"{VM}.qcow2"
    runner.run(["sudo", "-n", "cp", "--sparse=always", "--", str(source), str(copy)], check=True, timeout=3600)
    if not runner.inspect("DC01 éteint après la copie", lambda: arret.dc01_off(runner)):
        return
    if runner.inspect("Copie du disque de DC01", lambda: verify_copy(runner, source, copy)):
        save_metadata(runner, directory, xml, approver, when)
