"""E16: remove the offline DC01 from AD and DNS."""

import json
from pathlib import Path
import re
import time

import arret
import conservation
import retour_arriere as backup
import revue
import samba
import testeur
from common import noms

DECISION = arret.DECISION.with_name("accord-retrait-E16.json")
SEARCHES = (
    ("OU Domain Controllers", f"OU=Domain Controllers,{arret.DOMAIN_NC}", "(cn=DC01)"),
    ("Sites", f"CN=Sites,{arret.CONFIG_NC}", "(&(objectClass=server)(cn=DC01))"),
)


def preserved_files(runner):
    data = json.loads((runner.out / "E15/resultat.json").read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("verdict") != "fait" or not isinstance(data.get("artefacts"), list):
        raise ValueError("Résultat E15 absent, invalide ou non terminé.")
    files = {}
    for item in data["artefacts"]:
        if not isinstance(item, dict) or not isinstance(item.get("chemin"), str):
            raise ValueError("Artefact E15 illisible.")
        path = Path(item["chemin"])
        if path.name not in ("dc02-online.tar.bz2", f"{noms.VM}.qcow2"):
            continue
        if (not path.is_relative_to(conservation.ROOT) or ".." in path.parts or path.name in files
                or not re.fullmatch(r"[a-zA-Z0-9_./-]+", str(path))):
            raise ValueError("Chemin E15 invalide ou ambigu.")
        files[path.name] = path, item
    if len(files) != 2:
        raise ValueError("Archive ou image E15 manquante.")
    archive, meta = files["dc02-online.tar.bz2"]
    image, disk = files[f"{noms.VM}.qcow2"]
    if backup.checksum(runner, archive, timeout=120) != meta.get("sha256"):
        raise ValueError("Empreinte SHA-256 de l’archive E15 incorrecte.")
    size = disk.get("octets")
    if type(size) is not int or size <= 0 or backup.file_size(runner, image) != size:
        raise ValueError("Taille de l’image E15 incorrecte.")
    return archive, image


def rollback(runner, archive, image):
    revue.save(runner, "E16", "retour-arriere.md", f"""# Retour arrière manuel de E16

Image conservée : `{image}`. Ne supprimer aucune sauvegarde.
Vérifier l’espace disponible et choisir deux répertoires neufs pour la restauration et la mise à l’écart.

1. Arrêter dc02 avec `sudo podman stop dc02`.
2. Dans un environnement Samba compatible ayant accès à l’archive, exécuter
   `samba-tool domain backup restore --backup-file={archive} --targetdir=/srv/labo/dc02-restaure --newservername=<nom>`.
   À vérifier avant usage : `--newservername` est obligatoire et Samba refuse un nom déjà présent dans l’archive,
   donc cette restauration recrée un contrôleur sous un nouveau nom. Pour retrouver dc02 à l’identique, préférer
   le point de retour pris juste avant E16 par `lab/avant-e16.sh` : `/srv/labo/sauvegardes/avant-E16-*/restaurer.sh
   --verifier` puis `restaurer.sh` (essayé sur le labo le 16/12/2026). Le `restaurer.sh` de E12 rallume DC01 et
   annule aussi E13.
3. Vérifier la restauration et les volumes du conteneur. Conserver le répertoire actuel avec
   `sudo mv -T /srv/labo/dc02 /srv/labo/dc02-avant-restauration`, puis installer la restauration avec
   `sudo mv -T /srv/labo/dc02-restaure /srv/labo/dc02`.
4. Redémarrer dc02 avec `sudo podman start dc02` et vérifier son fonctionnement.
5. Uniquement si DC01 doit revenir, exécuter `virsh -c qemu:///system snapshot-revert {noms.VM} avant-retrait`
   puis `virsh start {noms.VM}` sur la même connexion système.
6. Exécuter `lab/demarrer-labo.sh`.
""")


def present(runner, base, query):
    result = runner.run([*samba.PODMAN, "exec", "dc02", "ldbsearch", "-H", "/var/lib/samba/private/sam.ldb",
                         "-b", base, query, "dn"], check=True, timeout=30)
    # LDIF folds long lines (the Sites DN is longer than 80 characters): continuation lines start with one space.
    text = re.sub(r"\r?\n ", "", result.stdout)
    entries = [line.strip() for line in text.splitlines() if line.strip() and not line.startswith("#")]
    if any(not line.casefold().startswith("dn: cn=dc01,") for line in entries):
        raise ValueError(f"Réponse ldbsearch inattendue dans {base}.")
    if not entries and re.search(r"(?im)^# returned [1-9]", result.stdout):
        raise ValueError(f"Objet sans DN lisible dans {base}.")
    return bool(entries)


def dns_value(kind, value):
    if kind == "SRV":
        match = re.fullmatch(r"(\S+) \((\d+),\s*(\d+),\s*(\d+)\)", value)
        if not match:
            raise ValueError("Valeur SRV illisible.")
        return " ".join(match.groups())
    if kind == "MX":
        return value.replace("(", "").replace(")", "")
    return value


def zones(runner):
    return {zone: samba.dns_zone_records(runner, samba.DC02, zone) for zone in testeur.DNS_MINIMUM}


def cleanup(runner):
    records = zones(runner)
    ns = ("@", "NS", "dc02.pme.lan")
    for row in revue.dc01_records(records):
        zone, name, kind, value = (row[key] for key in ("zone", "nom", "type", "valeur"))
        if kind == "SOA":
            runner.record(f"SOA de {zone}", False, "DC01 encore cité, décision manuelle nécessaire.")
            continue
        if (name, kind) == ns[:2] and ns not in records[zone]:
            samba.samba_tool(runner, "dns", "add", samba.DC02, zone, *ns, authenticated=True)
            records[zone].add(ns)
            runner.record(f"Ajout NS de {zone}", True, ns[2])
        samba.samba_tool(runner, "dns", "delete", samba.DC02, zone, name, kind, dns_value(kind, value),
                         authenticated=True)
        runner.record(f"Suppression DNS {zone} {name} {kind}", True, value)


def replication(runner):
    try:
        result = samba.samba_tool(runner, "drs", "showrepl", "--json", check=False)
        if result.returncode:
            raise ValueError("JSON indisponible.")
        rows = samba.parse_drs_json(result.stdout)
    except ValueError:
        result = samba.samba_tool(runner, "drs", "showrepl")
        rows = samba.parse_drs_text(result.stdout, all_partners=True)
    failed = [nc for nc, failures, success in rows if failures or not success]
    return not failed, f"{len(rows)} lien(s) entrant(s), {len(failed)} en échec. " + ", ".join(failed)


REPLICATION_WAIT = 120


def replication_settled(runner, *, seconds=None):
    # Right after the demotion dc02 still lists its inbound links from DC01 until the KCC recomputes the
    # topology (seen on the lab on 16/12: 5 failing links at the end of E16, "[ALL GOOD]" moments later).
    # Ask the KCC for it, then wait a little before calling it a failure.
    ok, detail = replication(runner)
    if ok:
        return ok, detail
    samba.samba_tool(runner, "drs", "kcc", check=False)
    ok, detail = replication(runner)
    wait = REPLICATION_WAIT if seconds is None else seconds
    if ok or wait <= 0:
        return ok, detail
    last = [detail]

    def probe(_remaining):
        ok, last[0] = replication(runner)
        return ok, last[0]

    ok, _ = arret.poll(probe, wait, monotonic=time.monotonic, sleep=time.sleep)
    return ok, last[0]


def remove(runner, refaire):
    found = [present(runner, base, query) for _, base, query in SEARCHES]
    if any(found):
        samba.samba_tool(runner, "domain", "demote", "--remove-other-dead-server=DC01", authenticated=True,
                         timeout=900)
    runner.record("Retrait de DC01", True, "Rétrogradation effectuée." if any(found) else "DC01 déjà absent.")
    cleanup(runner)
    for label, base, query in SEARCHES:
        def absent():
            exists = present(runner, base, query)
            return not exists, "DC01 présent." if exists else "DC01 absent."
        runner.inspect(f"Absence de DC01 dans {label}", absent)

    def dns_clean():
        rows = revue.dc01_records(zones(runner))
        return not rows, f"{len(rows)} enregistrement(s) citant DC01."

    runner.inspect("Nettoyage DNS", dns_clean)
    runner.inspect("Rôles FSMO après retrait", lambda: testeur.check_fsmo(runner))
    runner.inspect("Réplication entrante sans échec",
                   lambda: replication_settled(runner))
    revue.review_offline(runner, refaire=refaire, step="E16")


def run_e16(runner, *, refaire):
    runner.container_locale = "C"
    try:
        approver, when, _ = arret.approval(DECISION, require_minutes=False)
    except (OSError, ValueError) as error:
        runner.record(conservation.SIGN_OFF, False, str(error))
        return
    runner.record(conservation.SIGN_OFF, True, f"Accord donné par {approver} le {when}.")
    try:
        archive, image = preserved_files(runner)
    except (OSError, RuntimeError, ValueError) as error:
        runner.record("Conservation E15", False, str(error))
        return
    runner.record("Conservation E15", True, f"Empreinte de {archive} et taille de {image} vérifiées.")
    if not runner.inspect("Instantané E15", lambda: backup.snapshot_present(runner, conservation.SNAPSHOT)):
        return
    if not runner.password:
        runner.record("Identifiants Samba", False, "LAB_ADMIN_PASSWORD doit être défini.")
        return
    if not runner.inspect("DC01 éteint", lambda: arret.dc01_off(runner)):
        return
    for host in revue.CONTAINERS:
        if not runner.inspect(f"Conteneur {host} en service", lambda: backup.container_running(runner, host)):
            return
    if not runner.inspect("Rôles FSMO sur dc02", lambda: testeur.check_fsmo(runner)):
        return
    revue.clear_review(runner, "E16")
    rollback(runner, archive, image)
    try:
        remove(runner, refaire)
    except (OSError, RuntimeError, ValueError, KeyboardInterrupt) as error:
        runner.record("Retrait et vérifications", False, str(error) or "Exécution interrompue.")
    finally:
        lines = ["# E16 — Retrait de DC01", "", "Retour arrière manuel : [procédure](retour-arriere.md).", ""]
        for check in runner.checks:
            status = "OK" if check["ok"] else "ÉCHEC"
            lines.append(f"- {status} — {check['nom']} : {check['detail']}")
        revue.save(runner, "E16", "compte-rendu.md", "\n".join(lines) + "\n")
