"""E13: observe the lab while DC01 is off and restart it on failure."""

from datetime import date, datetime, timezone
import json
from pathlib import Path
import signal
import socket
import time
from uuid import uuid4

from common.dc01 import run_ps_in_memory
import fichiers
from montage import COMMON_SHARE, NAME as CLIENT, kdestroy, kinit, smb_probe
from retour_arriere import E12_SNAPSHOT, VIRSH, VM, container_running, dc01_running, snapshot_present
from runner import write_artifact
from samba import DC01, DC02, PODMAN, dn_key, inbound_dc02, parse_drs_json, parse_drs_text, samba_tool
from testeur import ALLOWED, DENIED, account_name, check_fsmo, check_visibility, cleanup_accounts
from testeur import generate_password, parse_dig_answers, provision, temp_accounts

DECISION = Path(__file__).resolve().parent / "decisions" / "go-E13.json"
SIGN_OFF = "Feu vert signé pour E13"
ROLLBACK = "Retour arrière : DC01 redémarré"
DNS_INDEPENDENCE = "dc02 indépendant du DNS de DC01"
POLL_INTERVAL = 5
ROUND_INTERVAL = 300
DOMAIN = fichiers.DOMAIN
DOMAIN_NC = "DC=pme,DC=lan"
CONFIG_NC = f"CN=Configuration,{DOMAIN_NC}"
REPLICATION_CONTEXTS = (
    DOMAIN_NC, CONFIG_NC, f"CN=Schema,{CONFIG_NC}",
    f"DC=DomainDnsZones,{DOMAIN_NC}", f"DC=ForestDnsZones,{DOMAIN_NC}",
)
DNS_QUERIES = (
    (f"dc02.{DOMAIN}", "A", DC02),
    (f"fichiers.{DOMAIN}", "A", fichiers.IP),
    (f"_ldap._tcp.{DOMAIN}", "SRV", f"dc02.{DOMAIN}"),
    (f"_kerberos._tcp.{DOMAIN}", "SRV", f"dc02.{DOMAIN}"),
)


def approval():
    path = "decisions/go-E13.json"
    try:
        data = json.loads(DECISION.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ValueError(f"Fichier {path} absent. Le responsable doit donner son accord.") from None
    except (UnicodeError, json.JSONDecodeError):
        raise ValueError(f"Fichier {path} illisible. Un objet JSON est attendu.") from None
    if not isinstance(data, dict):
        raise ValueError(f"Fichier {path} invalide. Un objet JSON est attendu.")
    if data.get("decision") == "no-go":
        raise ValueError(f"Le responsable a refusé l’arrêt dans {path}.")
    if data.get("decision") != "go":
        raise ValueError(f"Le champ decision de {path} doit valoir exactement « go ».")
    approver = data.get("approuve_par")
    if not isinstance(approver, str) or not approver.strip() or not approver.isprintable():
        raise ValueError("Le champ approuve_par doit contenir le nom du responsable sur une ligne.")
    when = data.get("date")
    try:
        valid_date = isinstance(when, str) and date.fromisoformat(when).isoformat() == when
    except ValueError:
        valid_date = False
    if not valid_date:
        raise ValueError("Le champ date doit contenir une date valide au format AAAA-MM-JJ.")
    minutes = data.get("periode_observation_minutes")
    if type(minutes) is not int or not 1 <= minutes <= 1440:
        raise ValueError("Le champ periode_observation_minutes doit être un entier de 1 à 1440.")
    return approver.strip(), when, minutes


def dc01_ready(runner, *, refaire):
    ok, detail = dc01_running(runner)
    if detail == "shut off":
        detail = "DC01 est déjà éteint (shut off)."
        if refaire:
            detail += " Redémarrer DC01 avant de relancer avec --refaire."
    return ok, detail


def dc02_dns_independent(runner):
    command = [*PODMAN, "exec", "dc02"]
    resolv = runner.run([*command, "cat", "/etc/resolv.conf"], check=True, timeout=15).stdout
    forwarders = runner.run([*command, "testparm", "-s", "--parameter-name=dns forwarder"],
                            check=True, timeout=15).stdout.split()
    resolvers = [line.partition("#")[0].partition(";")[0].split() for line in resolv.splitlines()]
    dependencies = []
    if any(fields[:2] == ["nameserver", DC01] for fields in resolvers):
        dependencies.append(f"/etc/resolv.conf (nameserver {DC01})")
    if any(address.partition(":")[0] == DC01 for address in forwarders):
        dependencies.append(f"smb.conf (dns forwarder = {DC01})")
    if dependencies:
        return False, "dc02 utilise le DNS de DC01 dans " + " et dans ".join(dependencies) + "."
    return True, f"{DC01} est absent des directives nameserver et dns forwarder de dc02."


def dc01_off(runner, *, timeout=15):
    state = runner.run([*VIRSH, "domstate", VM], check=True, timeout=timeout).stdout.strip()
    return state == "shut off", state or "État introuvable."


def poll(probe, seconds, *, monotonic, sleep):
    deadline = monotonic() + seconds
    detail = "Aucune réponse."
    while (remaining := deadline - monotonic()) > 0:
        ok, detail = probe(remaining)
        if ok:
            return True, detail
        sleep(max(0, min(POLL_INTERVAL, deadline - monotonic())))
    return False, f"Délai de {seconds} s écoulé. Dernier état : {detail}"


# Windows Server ignores the ACPI power button while nobody is logged on (ShutdownWithoutLogon = 0 by default,
# seen in the lab): ask Windows itself over WinRM, as an administrator would, and keep ACPI as a fallback.
WINDOWS_SHUTDOWN = 'shutdown.exe /s /t 5 /d p:4:1 /c "unforest E13 : arret d essai de DC01"; exit $LASTEXITCODE'


def windows_shutdown(runner):
    runner.log(f"$ WinRM DC01 (PowerShell en mémoire)\n{WINDOWS_SHUTDOWN}")
    try:
        stdout, stderr, status = run_ps_in_memory(WINDOWS_SHUTDOWN)
    except (OSError, RuntimeError, ValueError) as error:
        runner.log(f"WinRM indisponible : {error}")
        return False
    runner.output(status, stdout, stderr)
    return status == 0


def shutdown(runner, *, monotonic, sleep):
    if not windows_shutdown(runner):
        runner.run([*VIRSH, "shutdown", VM, "--mode", "acpi"], check=True, timeout=15)
    ok, detail = poll(lambda remaining: dc01_off(runner, timeout=min(15, remaining)), 300,
                      monotonic=monotonic, sleep=sleep)
    if ok:
        return ok, detail
    # Confirm the state at the deadline before starting a VM that may have just shut off.
    ok, state = dc01_off(runner, timeout=POLL_INTERVAL)
    return ok, state if ok else f"Délai de 300 s écoulé. Dernier état : {state}"


def winrm_ready(remaining):
    try:
        with socket.create_connection((DC01, 5985), timeout=min(3, remaining)):
            return True, f"WinRM répond sur {DC01}:5985."
    except OSError:
        return False, f"WinRM ne répond pas sur {DC01}:5985."


def force_dc01_replication(runner, contexts, *, timeout):
    commands = []
    for nc in contexts:
        commands.extend((f"repadmin /replicate dc01 dc02 '{nc}' /force",
                         f'Write-Output "E13|{nc}|$LASTEXITCODE"',
                         "if ($LASTEXITCODE -ne 0) { $failed = 1 }"))
    script = "\n".join(["$ErrorActionPreference = 'Continue'", "$failed = 0", *commands, "exit $failed"])
    runner.log(f"$ WinRM DC01 (PowerShell en mémoire)\n{script}")

    def deadline_reached(_signum, _frame):
        raise RuntimeError(f"délai WinRM de {timeout:g} s dépassé")

    # The WinRM helper can wait through LAB_WAIT_SECONDS independently of the E13 deadline.
    previous_handler = signal.signal(signal.SIGALRM, deadline_reached)
    try:
        # Also interrupt cleanup calls if WinRM is still unresponsive after the deadline.
        signal.setitimer(signal.ITIMER_REAL, timeout, 1)
        stdout, stderr, status = run_ps_in_memory(script)
    except (OSError, RuntimeError, ValueError) as error:
        runner.log(f"WinRM indisponible : {error}")
        return dict.fromkeys(contexts, "résultat indisponible"), str(error)
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous_handler)

    runner.output(status, stdout, stderr)
    if status == 0:
        return dict.fromkeys(contexts, 0), ""
    outcomes = dict.fromkeys(contexts, f"résultat indisponible (WinRM code {status})")
    for line in stdout.decode("utf-8-sig", errors="replace").splitlines():
        fields = line.strip().split("|")
        if len(fields) == 3 and fields[0] == "E13" and fields[1] in outcomes:
            try:
                outcomes[fields[1]] = int(fields[2])
            except ValueError:
                continue
    error = ""
    if not any(isinstance(result, int) for result in outcomes.values()):
        lines = stderr.decode("utf-8-sig", errors="replace").strip().splitlines()
        error = f"code {status}" + (f" : {lines[0]}" if lines else "")
    return outcomes, error


def restart(runner, *, monotonic, sleep):
    result = runner.run([*VIRSH, "start", VM], timeout=30)
    if result.returncode and not dc01_running(runner)[0]:
        return False, f"virsh start a renvoyé le code {result.returncode}."
    ok, winrm = poll(winrm_ready, 600, monotonic=monotonic, sleep=sleep)
    if not ok:
        return False, winrm

    pulls_dc02 = dict.fromkeys(REPLICATION_CONTEXTS, "non tentée")
    pulls_dc01 = dict.fromkeys(REPLICATION_CONTEXTS, "non tentée")
    inbound_ok, inbound_detail = False, "Aucun contrôle effectué."
    winrm_error = ""

    def replication(remaining):
        nonlocal inbound_ok, inbound_detail, winrm_error
        deadline = monotonic() + remaining
        pending = [nc for nc, status in pulls_dc02.items() if status != 0]
        for index, nc in enumerate(pending):
            # Share the remaining time between pending commands, WinRM and showrepl.
            timeout = min(10, (deadline - monotonic()) / (len(pending) - index + 2))
            if timeout <= 0:
                break
            try:
                result = samba_tool(runner, "drs", "replicate", "dc02", f"dc01.{DOMAIN}", nc,
                                    authenticated=True, check=False, timeout=timeout)
                pulls_dc02[nc] = result.returncode
            except (OSError, RuntimeError, ValueError) as error:
                pulls_dc02[nc] = str(error)

        pending = [nc for nc, status in pulls_dc01.items() if status != 0]
        timeout = min(30, (deadline - monotonic()) / 2)
        if pending and timeout > 0:
            outcomes, error = force_dc01_replication(runner, pending, timeout=timeout)
            pulls_dc01.update(outcomes)
            if error:
                winrm_error = error

        timeout = min(10, (deadline - monotonic()) / 2)
        if timeout <= 0:
            return False, inbound_detail
        try:
            # inbound_dc02 can make two calls when the JSON form is unavailable.
            inbound_ok, inbound_detail = inbound_dc02(runner, timeout=timeout)
        except (OSError, RuntimeError, ValueError) as error:
            inbound_ok, inbound_detail = False, str(error)
        forced = all(status == 0 for pulls in (pulls_dc02, pulls_dc01) for status in pulls.values())
        return forced and inbound_ok, inbound_detail

    _, detail = poll(replication, 120, monotonic=monotonic, sleep=sleep)
    forced_details = []
    for direction, pulls in (("DC01 → dc02", pulls_dc02), ("dc02 → DC01", pulls_dc01)):
        results = " / ".join(f"{nc} (code {status})" if isinstance(status, int) else f"{nc} ({status})"
                             for nc, status in pulls.items())
        forced_details.append(f"{direction} : {results}")
    if winrm_error:
        forced_details.append(f"Dernière erreur WinRM : {winrm_error}")
    detail = f"{winrm} Réplication forcée | {' | '.join(forced_details)} | Réplication entrante sur dc02 : {detail}"
    if inbound_ok and not dc01_running(runner)[0]:
        return False, f"{detail} | DC01 a répondu au redémarrage, mais n’est plus en cours d’exécution."
    return inbound_ok, detail


def check_dns(runner, owner, kind, expected, observations):
    result = runner.run([*PODMAN, "exec", CLIENT, "dig", f"@{DC02}", "-q", f"{owner}.", "-t", kind,
                         "+noall", "+answer", "+time=2", "+tries=1"], check=True, timeout=8)
    answers = parse_dig_answers(result.stdout, owner, kind)
    targets = {answer.split()[0] for answer in answers}
    detail = f"Attendu : {expected} | Reçu : {', '.join(sorted(answers)) or 'aucune réponse'}."
    if kind == "SRV" and f"dc01.{DOMAIN}" in targets:
        observation = f"{owner} annonce toujours dc01. Nettoyage prévu en E16."
        observations.append(observation)
        detail += f" Observation : {observation}"
    return expected in targets, detail


def check_ldap(runner):
    result = samba_tool(runner, "user", "show", "julien.morel", check=False)
    return result.returncode == 0, f"Compte julien.morel sur dc02 | samba-tool user show : code {result.returncode}."


def observe_replication(runner, observations):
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
    observations.append(detail)
    return True, detail


def check_department(runner, service, password, other, inspect):
    login, own = service["compte"], service["partage"]
    cache = f"FILE:/tmp/krb5cc_{login}_{uuid4().hex}"
    try:
        ok = inspect(f"Ticket Kerberos de {login}", lambda: kinit(runner, login, cache, password=password))
        for share, expected in ((own, ALLOWED), (COMMON_SHARE, ALLOWED), (other, DENIED)):
            if not ok:
                break
            ok = inspect(f"{login} → {share}", lambda: smb_probe(runner, cache, share, expected))
        if ok:
            ok = inspect(f"Partages visibles pour {login}", lambda: check_visibility(runner, cache, own))
    finally:
        destroyed = inspect(f"Destruction du cache Kerberos de {login}", lambda: kdestroy(runner, cache))
    return ok and destroyed


def passe(runner, number, accounts, observations):
    def inspect(name, probe):
        return runner.inspect(f"Tour {number} {name}", probe)

    if not inspect("DC01 éteint", lambda: dc01_off(runner)):
        return False
    for owner, kind, expected in DNS_QUERIES:
        if not inspect(f"DNS {owner} {kind}", lambda: check_dns(runner, owner, kind, expected, observations)):
            return False
    if not inspect("LDAP sur dc02", lambda: check_ldap(runner)):
        return False
    if not inspect("Confiance du compte machine fichiers", lambda: fichiers.trust(runner)):
        return False
    inspect("État de la réplication (observation)", lambda: observe_replication(runner, observations))
    for index, (service, password) in enumerate(accounts):
        other = accounts[(index + 1) % len(accounts)][0]["partage"]
        if not check_department(runner, service, password, other, inspect):
            return False
    return True


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def observe(runner, accounts, minutes, rounds, *, monotonic, sleep):
    scheduled = monotonic()
    deadline = scheduled + minutes * 60
    while True:
        started = monotonic()
        number = len(rounds) + 1
        round_data = {"tour": number, "horodatage": timestamp(), "observations": []}
        first_check = len(runner.checks)
        try:
            ok = passe(runner, number, accounts, round_data["observations"])
        except KeyboardInterrupt:
            runner.record(f"Tour {number} interrompu", False, "Observation interrompue.")
            raise
        finally:
            checks = runner.checks[first_check:]
            round_data["ok"] = [check["nom"] for check in checks if check["ok"]]
            round_data["echecs"] = [check["nom"] for check in checks if not check["ok"]]
            rounds.append(round_data)
        if not ok or started >= deadline:
            return ok
        now = monotonic()
        scheduled += ROUND_INTERVAL
        # Skip elapsed intermediate slots if a round takes longer than its interval.
        while scheduled < now and scheduled < deadline:
            scheduled += ROUND_INTERVAL
        sleep(max(0, min(scheduled, deadline) - now))


def write_observation(runner, out, rounds):
    data = json.dumps(rounds, ensure_ascii=False, indent=2) + "\n"
    write_artifact(runner, out / "observation.json", runner.redact(data).encode("utf-8"))
    lines = ["# Observation de l’arrêt de DC01", "",
             "| Tour | Heure UTC | Réussis | Échecs | Observations |", "| --- | --- | --- | --- | --- |"]
    for row in rounds:
        failed = ", ".join(row["echecs"]) or "—"
        observations = " ".join(row["observations"]) or "—"
        lines.append(f"| {row['tour']} | {row['horodatage']} | {len(row['ok'])} | {failed} | {observations} |")
    if not rounds:
        lines.extend(["", "Aucun tour effectué."])
    write_artifact(runner, out / "observation.md", runner.redact("\n".join(lines) + "\n").encode("utf-8"))


def write_report(runner, out, approver, when, minutes, off_at, rounds):
    report = (f"Accord donné par {approver} le {when}.\n"
              f"DC01 éteint le {off_at} (UTC).\n"
              f"Observation pendant {minutes} min, avec {len(rounds)} tours.\n"
              "La connexion au domaine, le DNS, le LDAP et l’accès aux partages ont fonctionné.\n"
              "Les comptes de test ont été supprimés. DC01 reste éteint.\n"
              f"Pour le remettre en service, lancer `virsh start {VM}`, puis `lab/demarrer-labo.sh`.\n"
              "En cas de dégâts, utiliser le script `restaurer.sh` produit par E12.\n")
    write_artifact(runner, out / "compte-rendu-arret.md", runner.redact(report).encode("utf-8"))


def run_e13(runner, *, refaire, monotonic=time.monotonic, sleep=time.sleep):
    """Return whether the shutdown was attempted. The checks determine the verdict."""
    try:
        approver, when, minutes = approval()
    except (OSError, ValueError) as error:
        runner.record(SIGN_OFF, False, str(error))
        return False
    runner.record(SIGN_OFF, True, f"Accord donné par {approver} le {when} pour {minutes} min.")
    runner.container_locale = "C"

    if not runner.inspect("Instantané avant-arret", lambda: snapshot_present(runner, E12_SNAPSHOT)):
        return False
    if not runner.inspect("DC01 en cours d’exécution", lambda: dc01_ready(runner, refaire=refaire)):
        return False
    for name in ("dc02", fichiers.NAME, CLIENT):
        if not runner.inspect(f"Conteneur {name} en service", lambda: container_running(runner, name)):
            return False
    if not runner.inspect("Rôles FSMO sur dc02", lambda: check_fsmo(runner)):
        return False
    if not runner.inspect("Réplication entrante sur dc02", lambda: inbound_dc02(runner)):
        return False
    if not runner.inspect(DNS_INDEPENDENCE, lambda: dc02_dns_independent(runner)):
        return False

    services = [{"compte": account_name(share), "partage": share, "groupe": group}
                for share, group in fichiers.GROUPS.items() if share != COMMON_SHARE]

    def accounts_available():
        existing = sorted(temp_accounts(runner).keys() & {service["compte"] for service in services})
        if existing:
            return False, "Comptes de test déjà présents sur dc02 : " + ", ".join(existing) + "."
        return True, "Les noms des comptes temporaires sont disponibles sur dc02."

    if not runner.inspect("Comptes temporaires disponibles", accounts_available):
        return False

    out = runner.out / "E13"
    report = out / "compte-rendu-arret.md"
    report.unlink(missing_ok=True)
    rounds, attempted, accounts = [], [], []
    passed = completed = observation_attempted = False

    def rollback():
        runner.inspect(ROLLBACK, lambda: restart(runner, monotonic=monotonic, sleep=sleep))

    try:
        try:
            if runner.inspect("Arrêt progressif de DC01", lambda: shutdown(runner, monotonic=monotonic, sleep=sleep)):
                off_at = timestamp()
                for service in services:
                    password = generate_password()
                    attempted.append(service["compte"])
                    if not runner.inspect(f"Création de {service['compte']}", lambda: provision(runner, service, password)):
                        break
                    accounts.append((service, password))
                else:
                    passed = observe(runner, accounts, minutes, rounds, monotonic=monotonic, sleep=sleep)
        finally:
            try:
                if not passed:
                    rollback()
            finally:
                cleaned = not attempted or cleanup_accounts(runner, attempted)

        if passed and cleaned and runner.inspect("DC01 éteint", lambda: dc01_off(runner)):
            observation_attempted = True
            write_observation(runner, out, rounds)
            write_report(runner, out, approver, when, minutes, off_at, rounds)
            completed = True
    finally:
        try:
            if passed and not completed:
                rollback()
        finally:
            if not observation_attempted:
                write_observation(runner, out, rounds)
    return True
