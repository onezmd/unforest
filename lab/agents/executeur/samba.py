"""Samba commands and parsers shared by the execution runbooks."""

import json
import re

PODMAN = ["sudo", "-n", "podman"]
ADMIN = r"PME\administrator"
DC01, DC02 = "10.50.0.10", "10.50.0.20"
DOMAIN_DN = "dc=pme,dc=lan"
CONFIG_DN = f"cn=configuration,{DOMAIN_DN}"
CONTEXTS = {
    DOMAIN_DN, CONFIG_DN, f"cn=schema,{CONFIG_DN}",
    f"dc=domaindnszones,{DOMAIN_DN}", f"dc=forestdnszones,{DOMAIN_DN}",
}


def samba_tool(runner, *args, authenticated=False, check=True, timeout=30):
    command = [*PODMAN, "exec", "dc02", "samba-tool", *args]
    if authenticated:
        # Preserve the variable across sudo without putting its value in argv.
        command = ["sudo", "-n", "--preserve-env=PASSWD", "podman", "exec", "-e", "PASSWD",
                   "dc02", "samba-tool", *args, "-U", ADMIN]
    return runner.run(command, env_secret=authenticated, check=check, timeout=timeout)


def create_user(runner, login, *options, password=None):
    # Feed the local Samba password prompt twice using a shell builtin and stdin.
    command = 'printf "%s\\n%s\\n" "$PASSWD" "$PASSWD" | env -u PASSWD samba-tool user create "$@"'
    secret = {"password": password} if password is not None else {"env_secret": True, "user_secret": True}
    return runner.run(["sudo", "-n", "--preserve-env=PASSWD", "podman", "exec", "-e", "PASSWD", "dc02",
                       "sh", "-ec", command, "sh", login, "--use-username-as-cn", *options],
                      **secret, check=True, timeout=30)


def host_name(dsa):
    return dsa.strip().split("\\")[-1].split(".")[0].casefold()


def dn_key(dn):
    return ",".join(part.strip().casefold() for part in dn.split(","))


def replication_status(rows):
    seen = {dn_key(nc) for nc, _, _ in rows}
    missing = sorted(CONTEXTS - seen)
    errors = [f"{nc}: {failures} échec(s), dernière tentative {'OK' if success else 'échouée'}"
              for nc, failures, success in rows if failures or not success]
    detail = [f"{len(seen & CONTEXTS)}/{len(CONTEXTS)} contextes attendus"]
    if missing:
        detail.append("manquants : " + ", ".join(missing))
    detail.extend(errors)
    if not errors:
        detail.append("0 échec consécutif sur les lignes relevées" if rows else "aucune ligne relevée")
    return not missing and not errors, " | ".join(detail)


def parse_drs_json(stdout):
    data = json.loads(stdout)
    rows = data.get("repsFrom") if isinstance(data, dict) else None
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError("repsFrom doit être une liste d’objets.")
    inbound = []
    for row in rows:
        nc = row.get("NC dn")
        if not isinstance(nc, str) or not nc.strip():
            raise ValueError("Contexte de nommage JSON illisible (NC dn).")
        failures = row.get("consecutive failures")
        if type(failures) is not int or failures < 0:
            raise ValueError("Compteur d’échecs JSON illisible.")
        inbound.append((nc, failures, row.get("last attempt message") == "was successful"))
    return inbound


def parse_drs_text(stdout, *, all_partners=False):
    sections = re.split(r"(?m)^={3,}\s+(.+?)\s+={3,}[ \t]*$", stdout)
    try:
        inbound = sections[sections.index("INBOUND NEIGHBORS") + 1]
    except ValueError:
        raise ValueError("Section INBOUND NEIGHBORS introuvable.") from None
    blocks = re.split(r"(?mi)^[ \t]*(?=(?:DC|CN)=)", inbound)
    rows = []
    if all_partners and blocks[0].strip():
        raise ValueError("Section de réplication entrante illisible.")
    for block in blocks[1:]:
        nc, _, body = block.partition("\n")
        partner = re.search(r"(?mi)^\s*(\S+)\s+via\s+\S+", body)
        if not partner:
            raise ValueError(f"Partenaire de réplication illisible pour {nc.strip()}.")
        if not all_partners and host_name(partner[1]) != "dc01":
            continue
        failures = re.search(r"(?mi)^\s*(\d+) consecutive failure\(s\)\.?\s*$", body)
        attempt = re.search(r"(?mi)^\s*Last attempt\s+@[^\n]+", body)
        if not failures or not attempt:
            raise ValueError(f"Statut de réplication illisible pour {nc.strip()}.")
        success = attempt[0].strip().casefold().rstrip(".").endswith(" was successful")
        rows.append((nc.strip(), int(failures[1]), success))
    return rows


def inbound_dc02(runner, *, timeout=30):
    result = samba_tool(runner, "drs", "showrepl", "--json", check=False, timeout=timeout)
    if result.returncode == 0:
        rows = parse_drs_json(result.stdout)
        ok, detail = replication_status(rows)
        return ok and len(rows) == len(CONTEXTS), f"JSON | {len(rows)} lignes repsFrom | {detail}"
    result = samba_tool(runner, "drs", "showrepl", timeout=timeout)
    ok, detail = replication_status(parse_drs_text(result.stdout))
    return ok, f"Texte | {detail}"


DNS_NODE = re.compile(r"Name=(.*?),\s*Records=(\d+),\s*Children=(\d+)")
DNS_RECORD = re.compile(
    r"([A-Z][A-Z0-9]*):\s*(.*?)\s+\(flags=(?:0x)?[0-9a-f]+,\s*serial=\d+,\s*ttl=\d+\)",
    re.IGNORECASE,
)
DNS_MAX_DEPTH = 4


def dns_name(value):
    return value.strip().rstrip(".").casefold() or "@"


def dns_data(kind, value):
    if kind == "SOA":
        fields = dict(re.findall(r"(\w+)=([^,\s]+)", value))
        expected = {"serial", "refresh", "retry", "expire", "minttl", "ns", "email"}
        if fields.keys() != expected:
            raise ValueError("Champs SOA illisibles.")
        return ", ".join(f"{key}={dns_name(fields[key]) if key in {'ns', 'email'} else fields[key]}"
                         for key in sorted(expected - {"serial"}))
    if kind in {"NS", "CNAME", "PTR"}:
        return dns_name(value)
    if kind in {"MX", "SRV"}:
        # Samba displays these as a target followed by labelled numeric fields.
        target, *fields = value.split()
        return " ".join([dns_name(target), *fields])
    return value


def parse_dns(stdout, parent="@"):
    records = set()
    branches = set()
    name = None
    remaining = 0
    for line in stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        if node := DNS_NODE.fullmatch(line):
            if remaining:
                raise ValueError(f"Enregistrements DNS manquants pour {name}.")
            label, remaining = dns_name(node[1]), int(node[2])
            if label == "@":
                name = parent
            else:
                name = label if parent == "@" else f"{label}.{parent}"
                if int(node[3]) > 0:
                    branches.add(name)
        elif (record := DNS_RECORD.fullmatch(line)) and remaining:
            kind = record[1].upper()
            records.add((name, kind, dns_data(kind, record[2])))
            remaining -= 1
        else:
            raise ValueError(f"Ligne DNS illisible : {line}")
    if remaining or name is None:
        raise ValueError("Réponse DNS vide ou incomplète.")
    return records, branches


def dns_zone_records(runner, server, zone):
    records = set()
    queried = set()

    def visit(name):
        if name in queried:
            return
        if name != "@" and name.count(".") + 1 > DNS_MAX_DEPTH:
            raise ValueError(f"Profondeur DNS maximale ({DNS_MAX_DEPTH}) dépassée pour {name} dans {zone} sur {server}.")
        queried.add(name)
        result = samba_tool(runner, "dns", "query", server, zone, name, "ALL", authenticated=True)
        found, branches = parse_dns(result.stdout, name)
        records.update(found)
        for branch in sorted(branches):
            visit(branch)

    visit("@")
    if not records:
        raise ValueError("Aucun enregistrement DNS relevé.")
    return records


def same_soa_primary(records):
    # AD-integrated DNS: each controller answers the SOA with itself as primary (seen once dc02 resolved through
    # itself); the other SOA fields must still match.
    return {(name, kind, re.sub(r"\bns=[^,]+", "ns=<serveur interrogé>", value) if kind == "SOA" else value)
            for name, kind, value in records}


def compare_dns(left, right):
    left, right = same_soa_primary(left), same_soa_primary(right)
    detail = [f"DC01 : {len(left)} | DC02 : {len(right)} enregistrement(s) normalisé(s)"]
    for host, difference in (("DC01", left - right), ("DC02", right - left)):
        if difference:
            detail.append(f"{host} seulement : " + " | ".join(" ".join(row) for row in sorted(difference)))
    return left == right, "\n".join(detail)
