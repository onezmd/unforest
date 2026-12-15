"""E11 and E14: verify domain health and department access."""

from collections import defaultdict
from ipaddress import ip_address
import json
import re
import secrets
import time
from uuid import UUID, uuid4

from common.dc01 import run_ps_in_memory
from construction import fsmo
from fichiers import GROUPS, container_info, in_container, owned_container, unique_ip, visibility
from migration import all_on, holders
from montage import COMMON_SHARE, DOMAIN, IMAGE, IP, NAME, SERVER, kerberos_smbclient, kdestroy, kinit
from montage import load_mappings, setup_container, smb_probe
from politiques import INVENTORY, SYSVOL
from runner import write_artifact
from samba import DC01, DC02, PODMAN, compare_dns, create_user, dns_data, dns_name, dns_zone_records
from samba import dn_key, inbound_dc02, parse_drs_json, parse_drs_text, samba_tool
from securite import parse_listmembers

LOGIN = re.compile(r"test-e11-[a-z][a-z0-9-]{0,10}")
ALLOWED, DENIED = "réussite", "refus NT_STATUS_ACCESS_DENIED"
DNS_MINIMUM = {DOMAIN: 37, f"_msdcs.{DOMAIN}": 21}
# After E16: the same zones minus the records citing DC01 listed by E14 (18 in the domain zone, 10 in _msdcs).
# E16 adds dc02 as apex NS where needed, so the live count is one higher than this floor.
DNS_MINIMUM_SANS_DC01 = {DOMAIN: 37 - 18, f"_msdcs.{DOMAIN}": 21 - 10}
CLOCK_LIMIT = 300
DC01_DATE = "([DateTimeOffset]::UtcNow).ToUnixTimeSeconds()"


def account_name(share):
    login = f"test-e11-{share.lower()}"
    if not share.isascii() or not LOGIN.fullmatch(login):
        raise ValueError(f"Nom de service incompatible avec un compte temporaire E11 : {share!r}.")
    return login


def generate_password():
    # Guarantee the four character classes even if the random segment omits one.
    return secrets.token_urlsafe(24) + "Aa1!"


def access_matrix(mappings):
    shares = [mapping["partage"] for mapping in mappings] + [COMMON_SHARE]
    services = []
    for mapping in mappings:
        own = mapping["partage"]
        services.append({
            "groupe": mapping["groupe"], "partage": own, "compte": account_name(own),
            "kerberos": None, "visibilite": None,
            "acces": {share: {"attendu": ALLOWED if share in (own, COMMON_SHARE) else DENIED, "obtenu": None}
                      for share in shares},
        })
    return {"version": 1, "partages": shares, "services": services}


def write_matrix(runner, matrix, step="E11"):
    def row(values):
        return "| " + " | ".join(value.replace("|", r"\|") for value in values) + " |"

    out = runner.out / step
    shares = matrix["partages"]
    table = [
        f"# Matrice des accès {step}", "",
        "Chaque cellule indique le résultat attendu / obtenu.", "",
        row(["Service", *shares]),
        row(["---"] * (len(shares) + 1)),
    ] if shares else [f"# Matrice des accès {step}", "", "Matrice indisponible."]

    for service in matrix["services"]:
        values = [f"{check['attendu']} / {check['obtenu'] or 'non testé'}" for check in service["acces"].values()]
        table.append(row([service["groupe"], *values]))
    data = json.dumps(matrix, ensure_ascii=False, indent=2) + "\n"
    write_artifact(runner, out / "matrice-acces.json", runner.redact(data).encode("utf-8"))
    write_artifact(runner, out / "matrice-acces.md", runner.redact("\n".join(table) + "\n").encode("utf-8"))


def temp_accounts(runner):
    names = parse_listmembers(samba_tool(runner, "user", "list").stdout)
    return {key: name for key, name in names.items() if LOGIN.fullmatch(key)}


def cleanup_accounts(runner, logins):
    def delete(login):
        result = samba_tool(runner, "user", "delete", "--", login, check=False)
        return result.returncode == 0, f"samba-tool user delete : code {result.returncode}."

    def verify():
        remaining = sorted(temp_accounts(runner).keys() & {login.casefold() for login in logins})
        return not remaining, ("Encore présents : " + ", ".join(remaining) if remaining
                               else f"{len(logins)} compte(s) absent(s) de dc02.")

    deleted = [runner.inspect(f"Suppression de {login}", lambda: delete(login)) for login in logins]
    absent = runner.inspect("Absence des comptes de test supprimés", verify)
    return all(deleted) and absent


def client_ready(runner):
    info = container_info(runner, name=NAME)
    if info is not None and not owned_container(info, name=NAME, image=IMAGE, expected_mounts=set()):
        return False, "Le conteneur poste-test ne correspond pas à l’image cliente du labo."
    ok, detail = unique_ip(runner, info, name=NAME, ip=IP)
    if not ok:
        return ok, detail
    setup_container(runner, info, refaire=False)
    live = container_info(runner, name=NAME)
    if not live or not live.get("State", {}).get("Running"):
        return False, "Le conteneur poste-test n’a pas démarré."
    return unique_ip(runner, live, name=NAME, ip=IP)


def provision(runner, service, password):
    login = service["compte"]
    create_user(runner, login, password=password)
    for group in (service["groupe"], GROUPS[COMMON_SHARE]):
        samba_tool(runner, "group", "addmembers", "--", group, login)
    return True, f"Compte créé sur dc02, groupes {service['groupe']} et {GROUPS[COMMON_SHARE]}."


def wait_for_ticket(runner, login, cache, password):
    # E5 has a five-attempt lockout threshold. Use four attempts on each fresh account.
    for delay in (0, 2, 4, 6):
        if delay:
            time.sleep(delay)
        ok, detail = kinit(runner, login, cache, password=password)
        if ok:
            return ok, detail
    return False, f"{detail} Quatre tentatives."


def check_visibility(runner, cache, share):
    result = kerberos_smbclient(runner, cache, "-g", "-L", f"//{SERVER}")
    ok, detail = visibility(result.stdout, (share, COMMON_SHARE))
    return result.returncode == 0 and ok, f"smbclient -L : code {result.returncode} | {detail}"


def check_access(runner, service, password):
    login = service["compte"]
    cache = f"FILE:/tmp/krb5cc_{login}_{uuid4().hex}"

    def probe(share, check):
        check["obtenu"] = "erreur SMB, Kerberos ou réseau"
        observed, detail = smb_probe(runner, cache, share)
        check["obtenu"] = observed
        return observed == check["attendu"], f"{detail} | attendu : {check['attendu']}."

    try:
        service["kerberos"] = runner.inspect(f"Ticket Kerberos de {login}",
                                              lambda: wait_for_ticket(runner, login, cache, password))
        if not service["kerberos"]:
            return
        for share, check in service["acces"].items():
            runner.inspect(f"{login} → {share}", lambda: probe(share, check))
        service["visibilite"] = runner.inspect(f"Partages visibles pour {login}",
                                               lambda: check_visibility(runner, cache, service["partage"]))
    finally:
        runner.inspect(f"Destruction du cache Kerberos de {login}", lambda: kdestroy(runner, cache))


def check_fsmo(runner):
    stdout = samba_tool(runner, "fsmo", "show").stdout
    roles = holders(runner, stdout=stdout)
    ok, detail = fsmo(runner, stdout=stdout)
    return ok and all_on(roles, "dc02"), detail


def parse_date(stdout):
    if isinstance(stdout, bytes):
        stdout = stdout.decode("utf-8-sig")
    if not re.fullmatch(r"[0-9]+", stdout.strip()):
        raise ValueError(f"Horodatage Unix illisible : {stdout!r}.")
    return int(stdout.strip())


def clock_skew(*epochs):
    return max(epochs) - min(epochs)


def check_clocks(runner):
    runner.log(f"$ WinRM DC01 (PowerShell en mémoire)\n{DC01_DATE}")
    stdout, stderr, status = run_ps_in_memory(DC01_DATE)
    runner.output(status, stdout, stderr)
    if status:
        return False, f"Lecture de l’heure de DC01 : code {status}."
    epochs = {"DC01": parse_date(stdout)}
    for host in ("dc02", NAME):
        result = runner.run([*PODMAN, "exec", host, "date", "+%s"], check=True, timeout=15)
        epochs[host] = parse_date(result.stdout)
    skew = clock_skew(*epochs.values())
    return skew < CLOCK_LIMIT, (" | ".join(f"{host} : {epoch}" for host, epoch in epochs.items())
                               + f" | écart maximal : {skew} s (attendu < {CLOCK_LIMIT} s).")


def dig_data(kind, value):
    if kind == "SOA":
        ns, email, serial, refresh, retry, expire, minttl = value.split()
        value = f"ns={ns}, email={email}, serial={serial}, refresh={refresh}, retry={retry}, expire={expire}, minttl={minttl}"
    elif kind == "SRV":
        priority, weight, port, target = value.split()
        value = f"{target} ({port}, {priority}, {weight})"
    elif kind == "MX":
        preference, target = value.split()
        value = f"{target} ({preference})"
    if kind in {"A", "AAAA"}:
        return str(ip_address(value))
    return dns_data(kind, value)


def parse_dig_answers(stdout, owner, kind):
    answers = set()
    for line in stdout.splitlines():
        if not line.strip() or line.lstrip().startswith(";"):
            continue
        name, _, record_class, record_type, value = line.split(maxsplit=4)
        if record_class == "IN" and record_type == kind and dns_name(name) == dns_name(owner):
            answers.add(dig_data(kind, value))
    return answers


def resolve_dns(runner, zone, records, *, minimum=None):
    queries = defaultdict(set)
    for name, kind, value in records:
        owner = f"{zone}." if name == "@" else f"{name}.{zone}."
        if kind == "SOA":
            # AD-integrated DNS: each controller answers the SOA with itself as primary (seen in the lab:
            # stored ns=dc01, dc02 answers ns=dc02). Expect the queried server; the other fields must match.
            value = re.sub(r"\bns=[^,]+", f"ns={dns_name(f'dc02.{DOMAIN}')}", value)
        queries[owner, kind].add(str(ip_address(value)) if kind in {"A", "AAAA"} else value)
    missing = []
    resolved = 0
    for (owner, kind), expected in sorted(queries.items()):
        result = runner.run([*PODMAN, "exec", NAME, "dig", f"@{DC02}", "-q", owner, "-t", kind,
                             "+noall", "+answer", "+time=2", "+tries=1"], timeout=8)
        actual = parse_dig_answers(result.stdout, owner, kind) if result.returncode == 0 else set()
        resolved += len(expected & actual)
        if difference := expected - actual:
            missing.append(f"{owner} {kind} : {', '.join(sorted(difference))}")
    minimum = DNS_MINIMUM[zone] if minimum is None else minimum
    detail = f"{resolved}/{len(records)} enregistrement(s) retrouvé(s) via {DC02} | minimum du plan : {minimum}."
    if missing:
        detail += "\nManquants : " + " | ".join(missing)
    return not missing and len(records) >= minimum, detail


def check_dns(runner, zone, *, dc01_online=True, dc01_removed=False):
    records = set()

    def read_dc02():
        records.update(dns_zone_records(runner, DC02, zone))
        return True, f"{len(records)} enregistrement(s) relevé(s) sur dc02."

    minimum = (DNS_MINIMUM_SANS_DC01 if dc01_removed else DNS_MINIMUM)[zone]
    if runner.inspect(f"Inventaire DNS dc02 {zone}", read_dc02):
        runner.inspect(f"Résolution DNS depuis poste-test {zone}", lambda: resolve_dns(runner, zone, records, minimum=minimum))
        if dc01_online:
            runner.inspect(f"DNS DC01 = dc02 {zone}",
                           lambda: compare_dns(dns_zone_records(runner, DC01, zone), records))
        return records


def check_gpos(runner, inventory):
    try:
        expected = {str(UUID(gpo["id"])) for gpo in inventory["gpos"]}
    except (AttributeError, KeyError, TypeError) as error:
        raise ValueError(f"Identifiant GPO invalide dans l’inventaire : {error}.") from None
    if len(expected) != 6 or len(inventory["gpos"]) != 6:
        return False, "Six GPO distinctes sont attendues dans l’inventaire."
    result = samba_tool(runner, "gpo", "listall", timeout=120)
    listed = [str(UUID(guid)) for guid in re.findall(r"(?m)^GPO\s*:\s*(\{[0-9A-Fa-f-]+\})", result.stdout)]
    dirs = runner.run([*PODMAN, "exec", "dc02", "find", f"{SYSVOL}/Policies", "-maxdepth", "1",
                       "-mindepth", "1", "-type", "d", "-printf", "%f\n"], check=True, timeout=15)
    on_disk = {name[1:-1].casefold() for name in dirs.stdout.splitlines()
               if name.startswith("{") and name.endswith("}")}
    missing_gpos = sorted(expected - set(listed))
    extra_gpos = sorted(set(listed) - expected)
    missing_dirs = sorted(expected - on_disk)
    ok = len(listed) == 6 and not (missing_gpos or extra_gpos or missing_dirs)
    return ok, (f"{len(listed)} GPO listée(s) | manquantes : {', '.join(missing_gpos) or 'aucune'} | "
                f"inattendues : {', '.join(extra_gpos) or 'aucune'} | "
                f"sans dossier SYSVOL : {', '.join(missing_dirs) or 'aucune'}.")


def check_trust(runner):
    result = in_container(runner, "wbinfo", "-t", check=False)
    return result.returncode == 0, f"wbinfo -t dans fichiers : code {result.returncode}."


def observe_replication(runner, observations=None):
    for options, parse in ((["--json"], parse_drs_json), ([], parse_drs_text)):
        code = "inconnu"
        stderr = []
        try:
            result = samba_tool(runner, "drs", "showrepl", *options, check=False)
            code = result.returncode
            stderr = result.stderr.strip().splitlines()
            if code == 0:
                rows = parse(result.stdout)
                failed = {dn_key(nc) for nc, failures, success in rows if failures or not success}
                detail = f"Réplication depuis DC01 : {len(failed)} partition(s) en échec sur {len(rows)} relevée(s)."
                break
            reason = "aucun message d’erreur"
        except (OSError, RuntimeError, ValueError) as error:
            reason = str(error).split("\n", 1)[0]
        detail = f"Réplication : lecture impossible (code {code} : {stderr[0] if stderr else reason})"
    if observations is not None:
        observations.append(detail)
    return True, detail


def run_e11(runner, *, refaire):
    run_acceptance(runner, refaire=refaire, step="E11", dc01_online=True)


def run_acceptance(runner, *, refaire, step, dc01_online, dc01_removed=False):
    zones = {}
    attempted = []
    matrix = access_matrix([])
    try:
        existing = temp_accounts(runner)
        if refaire and existing and not cleanup_accounts(runner, sorted(existing.values())):
            return
        inventory = json.loads(INVENTORY.read_text(encoding="utf-8-sig"))
        try:
            mappings, source = load_mappings(runner, inventory)
        except (AttributeError, KeyError, TypeError) as error:
            raise ValueError(f"Inventaire E11 illisible : {error}.") from None
        matrix = access_matrix(mappings)
        runner.record("Lecteurs P: et filtres de groupe", True, f"{len(mappings)} services | {source}.")
        if existing and not refaire:
            runner.record("Comptes temporaires disponibles", False,
                          "Comptes E11 déjà présents. Relancer avec --refaire : " + ", ".join(sorted(existing.values())))
            return

        runner.inspect("Rôles FSMO sur dc02", lambda: check_fsmo(runner))
        if dc01_online:
            runner.inspect("Réplication entrante sur dc02", lambda: inbound_dc02(runner))
        else:
            runner.inspect("État de la réplication (observation)", lambda: observe_replication(runner))
        runner.inspect("GPO de l’inventaire et dossiers SYSVOL", lambda: check_gpos(runner, inventory))
        runner.inspect("Confiance du compte machine fichiers", lambda: check_trust(runner))
        if not runner.inspect("Conteneur poste-test", lambda: client_ready(runner)):
            return
        if dc01_online:
            runner.inspect("Écart d’horloge DC01 / dc02 / poste-test", lambda: check_clocks(runner))
        for zone in DNS_MINIMUM:
            zones[zone] = check_dns(runner, zone, dc01_online=dc01_online, dc01_removed=dc01_removed)

        for service in matrix["services"]:
            password = generate_password()
            runner.add_secret(password)
            attempted.append(service["compte"])
            if runner.inspect(f"Création de {service['compte']}", lambda: provision(runner, service, password)):
                check_access(runner, service, password)
    finally:
        try:
            if attempted:
                cleanup_accounts(runner, attempted)
        finally:
            write_matrix(runner, matrix, step)
    return zones
