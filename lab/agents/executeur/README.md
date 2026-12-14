# Plan executor

Run the executor on the Fedora lab host with the lab virtual environment, the current architect approval and passwordless access to the lab commands.

```bash
cd ~/n9la/lab
source ~/.config/n9la/labo.env
.venv/bin/python agents/executeur/executer.py --etat
.venv/bin/python agents/executeur/executer.py --etape E1
.venv/bin/python agents/executeur/executer.py --etape E2
```

- E1 reads the two domain controllers. It records the DC02 OS and Samba versions, checks the five inbound replication naming contexts in both directions, checks Samba database integrity and the domain and forest levels, lists all seven FSMO holders, and compares the DNS record sets for both zones. The report includes the observed record counts.
- E2 requires a running DC01 and at least 4 GB (4,000,000,000 bytes) free on `/srv/labo`. It takes the live `avant-fsmo` snapshot with memory, creates a Samba online backup and a tar archive of the stopped DC02 bind mounts, and saves the nftables ruleset. It restarts DC02 even if the data archive fails and gives inbound replication up to 120 seconds to recover. Each backup directory under `/srv/labo/sauvegardes` is root-owned with mode `0700`.
- `--refaire` allows a completed step to run again. For E2, it also replaces an existing `avant-fsmo` snapshot. Older backup directories keep their archives, and their restoration scripts check that the current snapshot belongs to their own backup before reverting it.
- Samba authentication uses `LAB_ADMIN_PASSWORD` from the environment. The executor supplies `PASSWD` through `sudo -n --preserve-env=PASSWD` and `podman exec -e PASSWD`. The Fedora sudo policy must allow preserving that variable for the authenticated commands.
- `--rapport` uses the configured headless Claude CLI for a five-line French report. The checks determine the verdict independently. Report errors go to the step journal.

The executor serializes runs and uses atomic replacement for `out/etat.json` and each `resultat.json`. The state is `en cours` while a run is active and records `fait` or `echec` when it finishes. It writes one `out/<ID>/journal.txt` and `out/<ID>/resultat.json` per latest run and emits start, check and end events to `out/events.jsonl`. Each result records checks and the paths, sizes and SHA-256 digests of E2 host artifacts. E3 through E17 are listed in `--etat` and require future runbooks.

E2 writes `restaurer.sh` with mode `0700` and runs `bash -n` on it. During a recovery, invoke the matching script as root. The script validates both archive digests and the snapshot description, reverts DC01, stops DC02, moves its current bind-mount data aside, extracts the exact data archive and starts DC02. It prints post-restore checks for the operator.

## Samba output formats used by the checks

- `drs showrepl --json` reads the five `repsFrom` entries using `NC dn`, integer `consecutive failures` equal to zero and `last attempt message` equal to `was successful`. The text fallback reads the `INBOUND NEIGHBORS` section, with a naming context DN, a `site\DC01 via ...` line, `Last attempt @ ... was successful` and `0 consecutive failure(s).` for each healthy neighbor. E2 uses this text form after restarting DC02.
- `dbcheck --cross-ncs` ends with `Checked N objects (M errors)` on stdout. The check reconciles `M` with all `ERROR:` lines in stdout and stderr. It allows only the exact missing-description errors on the Windows-created `Deleted Objects` containers in `DomainDnsZones` and `ForestDnsZones` for `pme.lan`. Any fix requires a human decision.
- `domain level show` prints `Forest function level: (Windows) 2012 R2` and `Domain function level: (Windows) 2012 R2`. The check records the `Lowest function level of a DC` line, which shows `(Windows) 2016` in the capture.
- `fsmo show` uses `<Role> owner: CN=NTDS Settings,CN=<DC>,...` for the five AD roles and the `DomainDnsZonesMasterRole` and `ForestDnsZonesMasterRole` roles.
- `dns query` groups records under `Name=<name>, Records=<count>, Children=<count>` with lines `<TYPE>: <data> (flags=<hex>, serial=<integer>, ttl=<integer>)`. Starting at `@ ALL` on each server and zone, E1 follows entries with `Children>0`, qualifying names relative to the queried node, for example `_ldap._tcp`. It queries names up to four labels below the zone apex and fails the check if a deeper query is required. The comparison discards the parenthesized metadata and the SOA `serial` field, and preserves the other data fields.

## Offline tests

```bash
.venv/bin/python -m unittest discover -s agents/executeur/tests -v
```
