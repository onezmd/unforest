#!/usr/bin/env python3
"""Export the unforest migration as a local, dependency-free JS snapshot."""

import argparse
from datetime import datetime, timezone
from ipaddress import ip_address
import json
from pathlib import Path
import re
import sys
from tempfile import NamedTemporaryFile
from xml.etree import ElementTree

HERE = Path(__file__).resolve().parent
AGENTS = HERE.parent / "agents"
sys.path.insert(0, str(AGENTS / "inventaire"))
from inventaire import KERBEROS_POLICY_NAMES, extract_inventory  # noqa: E402

FIXTURE = Path("inventaire/tests/fixtures/pme-dupont.txt")
KEEP = {"start", "done", "error", "analysing", "collecting"}
STATES = {"fait", "echec", "en cours"}
USER_FIELDS = ("sam", "displayName", "title", "department", "enabled", "adminCount")
PASSWORD_FIELDS = ("minPasswordLength", "complexityEnabled", "passwordHistoryCount", "minPasswordAge", "maxPasswordAge")
LOCKOUT_FIELDS = ("lockoutThreshold", "lockoutDuration", "lockoutObservationWindow")
PRIVATE_TEXT = re.compile(
    r"[/\\]|\bS-1-(?:\d+-)+\d+\b|\b[\da-f]{32,64}\b|\b(?:password|passwd|secret|token|hash)\s*[:=]",
    re.IGNORECASE,
)
PUBLIC_STATUS = re.compile(
    r"Inventory started\.|Reading DC01 over WinRM\.|Reading saved collector stdout\."
    r"|Validating the inventory and evaluating migration rules\."
    r"|Inventory written with \d+ findings\."
    r"|Claude lit l'inventaire \(\d+ constats\)"
    r"|Rapport écrit : \d+ tâches pour l'architecte, \d+ rejetées"
    r"|Conception du plan cible \(\d+ tâches à couvrir\)"
    r"|Garde-fous : \d+ erreur\(s\), Claude corrige \(essai \d+\)"
    r"|Plan refusé par les garde-fous après \d+ essais"
    r"|Plan prêt : \d+ étapes, en attente de validation humaine"
    r"|Audit de durcissement|Audit (?:complet|incomplet) : \d+ constat\(s\)"
)
CHECK_NAMES = {
    "Espace libre sur /srv/labo": "Espace libre sur le volume du labo",
    r"Copie depuis \\DC01\SYSVOL (lecture seule)": "Copie du SYSVOL de DC01 (lecture seule)",
}


def public_text(value):
    if isinstance(value, str) and value.strip() and not PRIVATE_TEXT.search(value):
        return " ".join(value.split())[:160]
    return None


def fields(record, keys):
    result = {}
    for key in keys:
        value = record.get(key)
        safe = value if type(value) in (bool, int) else public_text(value)
        if safe is not None:
            result[key] = safe
    return result


def read_json(path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        if default is None:
            raise
        return default


def drive_mappings(gpos, netbios):
    for gpo in gpos:
        if gpo.get("userEnabled") is False:
            continue
        for setting in gpo.get("settings", []):
            value = setting.get("value")
            if setting.get("extension") != "Drive Maps" or not isinstance(value, dict):
                continue
            if str(value.get("letter")).upper().rstrip(":") != "P" or value.get("action") not in {"C", "R", "U"}:
                continue
            unc = re.fullmatch(r"\\\\[^\\/]+\\([^\\/]+)", value.get("path") or "")
            try:
                filters = ElementTree.fromstring(value.get("targetingXml") or "")
            except ElementTree.ParseError:
                continue
            if not unc or filters.tag != "Filters" or len(filters) != 1 or filters[0].tag != "FilterGroup":
                continue
            rule = filters[0]
            domain, _, group = rule.get("name", "").partition("\\")
            if (domain.casefold() == netbios and group and rule.get("userContext", "1") == "1"
                    and all(rule.get(flag, "0") == "0" for flag in ("not", "localGroup", "primaryGroup"))):
                yield unc[1], group


def dns_attributes(record):
    attrs = fields(record, ("type",))
    data = record.get("data") or {}
    kind = attrs.get("type")
    if kind in {"A", "AAAA"}:
        value = data.get("IPv4Address" if kind == "A" else "IPv6Address")
        if isinstance(value, str) and "%" not in value:
            try:
                attrs["cible"] = str(ip_address(value))
            except ValueError:
                pass
    else:
        key = {"CNAME": "HostNameAlias", "SRV": "DomainName", "NS": "NameServer",
               "PTR": "PtrDomainName", "MX": "MailExchange"}.get(kind)
        value = data.get(key)
        if (isinstance(value, str) and len(value) <= 253
                and re.fullmatch(r"(?:[a-zA-Z0-9_-]+\.)+[a-zA-Z0-9_-]*|\.", value)):
            attrs["cible"] = value
        if kind == "SRV" and type(data.get("Port")) is int and 0 <= data["Port"] <= 65535:
            attrs["port"] = data["Port"]
    return attrs


def build_objects(inventory):
    domain = inventory.get("domain", {})
    netbios = (domain.get("netbios") or "").casefold()
    objects = []
    by_type = {}

    def add(kind, name, step, attributes):
        name = public_text(name)
        if name is None:
            return None
        by_type[kind] = by_type.get(kind, 0) + 1
        item = {"id": f"{kind}:{by_type[kind]}", "type": kind, "nom": name, "attributs": attributes,
                "liens": [], "etape": step}
        objects.append(item)
        return item

    def link(source, target):
        if target["id"] not in source["liens"]:
            source["liens"].append(target["id"])

    ous = {}
    for row in inventory.get("ous", []):
        item = add("ou", row.get("name"), "E1", {})
        if item and row.get("dn"):
            ous[row["dn"].casefold()] = item["nom"]

    groups = {}
    groups_by_dn = {}
    for row in inventory.get("groups", []):
        item = add("groupe", row.get("sam"), "E1", fields(row, ("sam",)))
        if item:
            groups[row["sam"].casefold()] = item
            if row.get("dn"):
                groups_by_dn[row["dn"].casefold()] = item

    def memberships(item, dns):
        names = []
        for dn in dns or []:
            group = groups_by_dn.get(dn.casefold())
            if group:
                names.append(group["nom"])
                link(item, group)
            elif (dn[:3].casefold() == "cn=" and (name := public_text(dn[3:].split(",", 1)[0]))):
                names.append(name)
        if names:
            item["attributs"]["groupes"] = sorted(set(names), key=str.casefold)

    for row in inventory.get("groups", []):
        if item := groups.get((row.get("sam") or "").casefold()):
            memberships(item, row.get("memberOf"))

    for row in inventory.get("users", []):
        attrs = fields(row, USER_FIELDS)
        if ou := ous.get((row.get("ouDn") or "").casefold()):
            attrs["ou"] = ou
        if item := add("utilisateur", attrs.get("displayName") or attrs.get("sam"), "E1", attrs):
            memberships(item, row.get("directGroups"))

    for zone in inventory.get("dns", []):
        if item := add("zone-dns", zone.get("name"), "E1", {}):
            for record in zone.get("records", []):
                if name := public_text(record.get("name")):
                    add("dns", name, "E1", {"zone": item["nom"], **dns_attributes(record)})

    for role, owner in sorted((domain.get("fsmo") or {}).items()):
        add("fsmo", role, "E3", fields({"detenteurSource": owner}, ("detenteurSource",)))

    gpos = inventory.get("gpos", [])
    kerberos = {}
    for gpo in gpos:
        settings = gpo.get("settings", [])
        if name := public_text(gpo.get("displayName")):
            add("gpo", name, "E4", {"nom": name, "reglages": len(settings)})
        for setting in settings:
            name = (setting.get("name") or "").casefold()
            if name in KERBEROS_POLICY_NAMES:
                value = str(setting.get("value"))
                if re.fullmatch(r"\d{1,8}|true|false", value, re.IGNORECASE):
                    kerberos[name] = value

    if domain.get("dnsName"):
        policy = domain.get("defaultPasswordPolicy") or {}
        add("politique", "Mots de passe", "E5", fields(policy, PASSWORD_FIELDS))
        add("politique", "Verrouillage", "E5", fields(policy, LOCKOUT_FIELDS))
        add("politique", "Kerberos", "E5", kerberos)

    def acl_groups(entries, key):
        allowed, denied = set(), set()
        for ace in entries:
            account = (ace.get(key) or "").casefold()
            scope, separator, name = account.partition("\\")
            group = groups.get(name if separator else scope)
            if group and (not separator or scope in {netbios, "builtin"}):
                if ace.get("type", "").casefold() == "allow":
                    allowed.add(group["nom"])
                elif ace.get("type", "").casefold() == "deny":
                    denied.add(group["nom"])
        return allowed, denied

    shares = {}
    for row in inventory.get("shares", []):
        name = public_text(row.get("name"))
        if not name or row.get("system") or name.casefold() in {"sysvol", "netlogon"}:
            continue
        smb, smb_denied = acl_groups(row.get("shareAcl") or [], "account")
        root, root_denied = acl_groups((row.get("rootAcl") or {}).get("aces") or [], "identity")
        item = add("partage", name, "E7", {
            "nom": name, **fields(row, ("fileCount",)),
            "groupesAcl": {"partage": sorted(smb, key=str.casefold), "racine": sorted(root, key=str.casefold),
                           "refus": sorted(smb_denied | root_denied, key=str.casefold)},
        })
        shares[name.casefold()] = item
        for group in sorted(smb | root | smb_denied | root_denied, key=str.casefold):
            link(groups[group.casefold()], item)

    for share_name, group_name in dict.fromkeys(drive_mappings(gpos, netbios)):
        share, group = shares.get(share_name.casefold()), groups.get(group_name.casefold())
        if share and group:
            add("lecteur", f"P: · {share['nom']}", "E8", {"partage": share["nom"], "groupes": [group["nom"]]})

    return objects


def events(agents, steps):
    rows = []
    labels = {"start": "Démarrage", "done": "Terminé", "error": "Échec", "analysing": "Analyse", "collecting": "Collecte"}
    for folder in ("inventaire", "architecte", "executeur", "auditeur"):
        path = agents / folder / "out" / "events.jsonl"
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                event = json.loads(line)
                state = event["state"]
                if state not in KEEP:
                    continue
                ts = datetime.fromisoformat(event["ts"].replace("Z", "+00:00"))
                if ts.tzinfo is None:
                    continue
            except (TypeError, ValueError, KeyError, AttributeError):
                continue
            row = {"ts": ts.astimezone(timezone.utc).isoformat(timespec="milliseconds"), "agent": folder,
                   "state": state, "message": labels[state]}
            message = str(event.get("message", "")).split("\n", 1)[0][:160]
            step_id = message.partition(" — ")[0]
            if folder == "executeur" and step_id in steps:
                row.update(agent=steps[step_id]["agent"], etape=step_id, message=f"{step_id} — {labels[state]}")
            elif folder != "executeur" and PUBLIC_STATUS.fullmatch(message):
                row["message"] = message
            rows.append(row)
    return sorted(rows, key=lambda row: row["ts"])


GRAVITES = ("critique", "haute", "moyenne", "faible")
CONTROL_ID = re.compile(r"[a-z][a-z0-9_]{1,39}")


def audit(agents):
    """Audit summary and hidden-failles score, reduced to control ids, severities and counts."""
    result = read_json(agents / "auditeur" / "out" / "constats.json", {})
    if result.get("verdict") not in ("complet", "incomplet"):
        return None
    constats = [{"controle": f["id"], "gravite": f["gravite"]} for f in result.get("constats", [])
                if CONTROL_ID.fullmatch(str(f.get("id", ""))) and f.get("gravite") in GRAVITES]
    summary = {"verdict": result["verdict"], "genere_le": public_text(result.get("genere_le")),
               "controles": len(result.get("controles", [])), "constats": constats, "exercice": None}
    score = read_json(agents.parent / "target" / "failles" / "out" / "score.json", {})
    rows = [{"controle": row["controle"], "trouvee": row.get("trouvee") is True}
            for row in score.get("detail", []) if CONTROL_ID.fullmatch(str(row.get("controle", "")))]
    if rows:
        summary["exercice"] = {"cachees": len(rows), "trouvees": sum(row["trouvee"] for row in rows),
                               "en_trop": len(score.get("en_trop", [])), "detail": rows}
    return summary


def build(*, demo=False, done=(), agents=AGENTS):
    plan = read_json(agents / "architecte" / "out" / "plan-cible.json")["etapes"]
    steps = {step["id"]: step for step in plan}
    if set(done) - steps.keys():
        raise ValueError(f"Étapes inconnues : {', '.join(sorted(set(done) - steps.keys()))}")
    out = agents / "executeur" / "out"
    if demo:
        inventory = extract_inventory((agents / FIXTURE).read_bytes())
        state = dict.fromkeys(done, "fait")
    else:
        inventory = read_json(agents / "inventaire" / "out" / "inventaire.json")
        state = read_json(out / "etat.json", {})

    etapes = []
    for step_id, step in steps.items():
        status = state.get(step_id)
        status = status if status in STATES else "a faire"
        checks = []
        if not demo and status in {"fait", "echec"}:
            result = read_json(out / step_id / "resultat.json", {})
            raw = (result.get("checks") or []) if result.get("verdict") == status else []
            if status == "fait" and not (raw and all(check.get("ok") is True for check in raw)):
                status = "non confirme"
            for index, check in enumerate(raw, 1):
                name = str(check.get("nom", ""))
                safe = public_text(re.sub(r"(?<=\d)/(?=\d)", "⁄", CHECK_NAMES.get(name, name)))
                checks.append({"nom": safe or f"Contrôle {index}", "ok": check.get("ok") is True})
        etapes.append({"id": step_id, "titre": step["titre"], "agent": step["agent"], "etat": status, "controles": checks})

    domain = inventory.get("domain", {})
    return {
        "genere_le": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": "Jeu de test PME Dupont" if demo else "Sorties des agents du labo unforest",
        "demo": demo,
        "domaine": {"nom": public_text(domain.get("dnsName")),
                    "niveaux": fields(domain, ("domainFunctionalLevel", "forestFunctionalLevel"))},
        "objets": build_objects(inventory),
        "etapes": etapes,
        "evenements": [] if demo else events(agents, steps),
        "audit": None if demo else audit(agents),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true", help="exporter le jeu de test PME Dupont")
    parser.add_argument("--fait", default="", help="étapes faites en démonstration, séparées par des virgules")
    args = parser.parse_args(argv)
    done = [step.strip().upper() for step in args.fait.split(",") if step.strip()]
    if done and not args.demo:
        parser.error("--fait requiert --demo")
    try:
        data = build(demo=args.demo, done=done)
    except FileNotFoundError as error:
        parser.error(f"données manquantes ({Path(error.filename).name})")
    except ValueError as error:
        parser.error(str(error))
    target = HERE / "donnees.js"
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=HERE, delete=False) as handle:
        temporary = Path(handle.name)
        try:
            handle.write("window.UNFOREST = " + json.dumps(data, ensure_ascii=False, indent=2) + ";\n")
            handle.close()
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)
    print(f"donnees.js — {len(data['objets'])} objets, {len(data['etapes'])} étapes")


if __name__ == "__main__":
    main()
