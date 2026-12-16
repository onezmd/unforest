# Plan executor

Run the executor on the Fedora lab host with the lab virtual environment, the current architect approval and passwordless access to the lab commands.

```bash
cd unforest/lab
source ~/.config/unforest/labo.env
.venv/bin/python agents/executeur/executer.py --etat
.venv/bin/python agents/executeur/executer.py --etape E1
.venv/bin/python agents/executeur/executer.py --etape E2
.venv/bin/python agents/executeur/executer.py --etape E6
.venv/bin/python agents/executeur/executer.py --etape E7
.venv/bin/python agents/executeur/executer.py --etape E8
.venv/bin/python agents/executeur/executer.py --etape E9
.venv/bin/python agents/executeur/executer.py --etape E10
.venv/bin/python agents/executeur/executer.py --etape E11
.venv/bin/python agents/executeur/executer.py --etape E12
.venv/bin/python agents/executeur/executer.py --etape E13
```

- E1 reads the two domain controllers. It records the DC02 OS and Samba versions, checks the five inbound replication naming contexts in both directions, checks Samba database integrity and the domain and forest levels, lists all seven FSMO holders, and compares the DNS record sets for both zones. The report includes the observed record counts.
- E2 requires a running DC01 and at least 4 GB (4,000,000,000 bytes) free on `/srv/labo`. It takes the live `avant-fsmo` snapshot with memory, creates a Samba online backup and a tar archive of the stopped DC02 bind mounts, and saves the nftables ruleset. It restarts DC02 even if the data archive fails and gives inbound replication up to 120 seconds to recover. Each backup directory under `/srv/labo/sauvegardes` is root-owned with mode `0700`.
- `--refaire` allows a completed step to run again. For E2, it also replaces an existing `avant-fsmo` snapshot. Older backup directories keep their archives, and their restoration scripts check that the current snapshot belongs to their own backup before reverting it.
- Administrative Samba authentication uses `LAB_ADMIN_PASSWORD` from the environment. E7 uses `LAB_USER_PASSWORD` for `PME\julien.morel`, and E8 uses it for the department test accounts. The executor supplies `PASSWD` through `sudo -n --preserve-env=PASSWD` and `podman exec -e PASSWD`. The Fedora sudo policy must allow preserving that variable for the authenticated commands.
- `--rapport` uses the configured headless Claude CLI for a five-line French report. The checks determine the verdict independently. Report errors go to the step journal. An existing E16 removal report takes precedence.

The executor serializes runs and uses atomic replacement for `out/etat.json` and each `resultat.json`. The state is `en cours` while a run is active and records `fait` or `echec` when it finishes. It writes one `out/<ID>/journal.txt` and `out/<ID>/resultat.json` per latest run and emits start, check and end events to `out/events.jsonl`. Each result records checks and the paths, sizes and SHA-256 digests of its artifacts. E17 is listed in `--etat` and requires a future runbook.

E2 writes `restaurer.sh` with mode `0700` and runs `bash -n` on it. During a recovery, invoke the matching script as root. The script validates both archive digests and the snapshot description, reverts DC01, stops DC02, moves its current bind-mount data aside, extracts the exact data archive and starts DC02. It prints post-restore checks for the operator.

## File server and share migration

- E6 checks DC02 replication and probes `10.50.0.30` with host `ping` and `arping` on `virbr-unforest-src`. It creates or resumes the rootful `fichiers` container on `unforest-src` with a 512 MiB limit. It seeds a missing `smb.conf` from `lab/target/fichiers`, saves an existing configuration as `smb.conf.avant-E6`, and sets `winbind expand groups = 1` for the NSS member lookup. `--refaire` leaves the domain when joined and replaces the container with its data mounts retained.
- E7 reads `agents/inventaire/out/inventaire.json`, reads fresh SHA-256 hashes on DC01, and verifies a temporary `mget` copy before changing the target shares. It sets the share ACLs and protected root DACLs, then writes files to the target over SMB so they inherit the root permissions. The final checks compare five files totaling 130 bytes and exercise visibility and access with both lab accounts.
- To roll back E7, restore `/srv/labo/fichiers/etc/smb.conf.avant-E7` over `smb.conf` to remove the five share sections and reload with `sudo -n podman exec fichiers smbcontrol smbd reload-config`. Empty the contents of `/srv/labo/fichiers/partages` on the host. The original DC01 shares remain intact.

### E6 and E7 assumptions to verify on the lab host

1. `net ads join --no-dns-updates -U 'PME\administrator' -S dc02.pme.lan` reads `PASSWD` from the environment. Verify `net ads leave` and the authenticated SMB commands accept it as well. The executor supplies it through `podman exec -e PASSWD` with stdin closed.
2. `smbcacls //SERVER/SHARE '' --sddl` uses an empty filename for the root and emits a single-line SDDL. Verify `--set='D:P(...)'` (`-S`), `--set-security-info=4` and `--propagate-inheritance` preserve the DACL and its `P` flag and propagate inheritable ACEs to existing children.
3. `sharesec SHARE --replace='S-1-5-18:ALLOWED/0/FULL,S-1-5-32-544:ALLOWED/0/FULL,<SID>:ALLOWED/0/CHANGE'` accepts the ACL list. Verify `--view` prints each entry as `ACL:<SID>:ALLOWED/0x0/<RIGHT>` and `wbinfo -n 'PME\Group'` starts its line with a SID followed by a space.
4. `wbinfo -g` lists one group per line, optionally prefixed `PME\`.
5. With `winbind use default domain = no` and expansion enabled, `getent group 'PME\Direction'` returns a `name:password:gid:members` row with a populated member field.
6. `smbclient -g -L //10.50.0.30` exits successfully and lists SMB disk shares in `Disk|Name|Comment` rows. The access checks expect `-c ls` to exit nonzero with `NT_STATUS_ACCESS_DENIED` for `julien.morel` on Compta.
7. Podman exposes the network IP and MAC in `NetworkSettings.Networks[unforest-src]` and `.HostConfig.Memory` in bytes. Host iputils `arping -D` exits zero with no duplicate reply. The active-address probe reads `reply from IP [MAC]` rows.
8. The authenticated `samba-tool dns query ... fichiers A` prints existing values as `A: IP ...`. For a missing record it reports `WERR_DNS_ERROR_NAME_DOES_NOT_EXIST`, `WERR_DNS_ERROR_RECORD_DOES_NOT_EXIST`, or a successful reply with `Records=0`.

## Linux department drives

- E8 follows E7. It reads `PME - Department drive P` from `agents/inventaire/out/inventaire.json`. If the four Drive Maps entries are missing or incomplete, it reads the GPO's `User/Preferences/Drives/Drives.xml` by GUID from the dc02 SYSVOL copied in E4.
- It writes `pam_mount.conf.xml`, `auto.master` and `auto.pme-cifs` under `out/E8/`. PAM maps each group to `~/P`. The production workstation must expose those group names through NSS. The autofs variant exposes `/mnt/pme/<share>` and uses multiuser Kerberos mounts, with access enforced by the SMB server.
- It checks the container's IP and memory limit on the host. It checks DNS resolution and validates the XML with `xmllint --noout` inside `poste-test`. It selects one enabled, ordinary account per department using direct group membership from the inventory. Each account obtains a dedicated Kerberos cache, lists its own share and `Commun`, and must receive `NT_STATUS_ACCESS_DENIED` on a different department's share. E8 destroys each cache after the checks. Test actual CIFS mounts and PAM sessions separately on a Linux workstation.
- `--refaire` regenerates the files and replaces the lab-owned `poste-test` container. To roll back, remove that container and the `agents/executeur/out/E8/` directory. Use `--refaire` to run again after a recorded success.

### E8 checks on the lab host

Run E8 with the lab environment loaded as shown above. Inspect `agents/executeur/out/E8/resultat.json` and `journal.txt` for the four `kinit` calls, twelve `smbclient` results and four `kdestroy` calls. Check that the alternate shares fail at tree connect or listing with `NT_STATUS_ACCESS_DENIED`.

```bash
sudo -n podman exec poste-test dig +short dc02.pme.lan A
sudo -n podman exec poste-test dig +short fichiers.pme.lan A
sudo -n podman exec -i poste-test xmllint --noout - < agents/executeur/out/E8/pam_mount.conf.xml
```

## Privileged accounts and DC02 security

- E9 reviews Domain Admins, Enterprise Admins, Schema Admins and Administrators, including nested groups. It permits the default Domain Admins and Enterprise Admins nesting under Administrators. It reads the state of Administrator, Guest and krbtgt and flags accounts with `adminCount=1` outside the protected groups for review. The table is saved in `out/E9/comptes-privilegies.json`.
- E9 defaults to read-only. After the client approves named administrators, save the approval below on the lab host as `agents/executeur/decisions/admins.json`. Use lowercase logins of 2 to 20 characters, starting with a letter and containing letters, digits, periods or hyphens. Keep the decision file private. Export `LAB_USER_PASSWORD` from the lab environment before provisioning a missing account. The password must satisfy the domain policy. A rerun with `--refaire` creates missing accounts and adds missing memberships.

```json
{
  "approuve_par": "Client representative",
  "comptes": [{"login": "alice.admin", "nom": "Alice Martin"}]
}
```

- To roll back E9 provisioning, use `samba-tool group removemembers 'Domain Admins' LOGIN` in dc02 for memberships added by E9 and `samba-tool user delete LOGIN` for accounts created by E9.
- E10 reads `agents/inventaire/out/inventaire.json` and expects the approved plan's 33 findings across the two default GPOs. It writes `out/E10/correspondance-gpo.md` and `correspondance-gpo.json`. Each finding without an established correspondence remains a gap for review.
- E10 backs up the exact bytes of dc02's `/etc/samba/smb.conf` and records its SHA-256 before applying changes to `[global]`. It preserves explicit NTLM settings for review and accepts the stricter `ntlm auth = disabled`. It validates the candidate and the installed file with `testparm -s` and reloads Samba. Failed validation or reload after installation restores the previous file. E10 checks both SMB signing modes on NETLOGON, the LDAP rejection, the reported password policy and inbound replication from DC01.
- To roll back E10, run `agents/executeur/out/E10/restaurer-smbconf.sh` from the lab directory with the usual passwordless Podman access. It checks the SHA-256 of the neighboring `smb.conf.avant`, installs it in dc02 and runs `smbcontrol all reload-config`. Reruns without edits keep the previous rollback point.

### E9 and E10 assumptions to verify on the lab host

1. Samba 4.22 returns bare SAM names from `samba-tool group listmembers` and LDIF from `samba-tool user show --attributes=userAccountControl,adminCount`. Verify that `samba-tool user create --use-username-as-cn --given-name=NAME` reads its new password from the piped prompt without a TTY.
2. Verify `testparm -sv --section-name=global --parameter-name=NAME /etc/samba/smb.conf` for all five parameters. Verify `testparm -s` on a candidate file and `smbcontrol all reload-config` with DC01 still replicating.
3. Verify that dc02's `smbclient -m SMB3 --use-kerberos=off` reads `PASSWD` and that `--option='client signing=required'` succeeds where `--option='client signing=disabled'` reports a signing rejection. With NTLM disabled, both probes use `--use-kerberos=required` and `dc02.pme.lan`.
4. Verify that the lab host's `ldapsearch -x -H ldap://10.50.0.20 -D administrator@pme.lan -y FILE` reports LDAP result code 8 (`strongAuthRequired`).

## E11 acceptance checks with DC01 online

- E11 uses the four P: mappings from E8. On dc02 it creates one temporary account per service, using the lowercased share name in the login (`test-e11-compta` for the `Comptabilite` group). It adds each account to the department group and to `Tous` for `Commun`. Each run generates separate passwords in memory and passes them through `PASSWD` for account creation and `kinit`.
- From `poste-test`, each account gets a Kerberos ticket with up to four attempts. It lists all five shares individually and must receive `NT_STATUS_ACCESS_DENIED` on each other department's share. Its `smbclient -g -L` listing must show its own share and `Commun`. E11 destroys the Kerberos cache after each account's probes.
- E11 checks all seven FSMO roles on dc02, inbound replication, six inventory GPO GUIDs and their SYSVOL directories, a maximum clock spread under 300 seconds, and `wbinfo -t` from `fichiers`. It compares the normalized record sets on DC01 and dc02 for `pme.lan` and `_msdcs.pme.lan`. It uses dc02 to resolve every recorded owner, type and value from `poste-test`, with plan baselines of 37 and 21 records respectively.
- E11 deletes every account it attempted to create, including after an interrupted probe, and verifies absence with `samba-tool user list` on dc02. Use `--refaire` to remove valid `test-e11-*` logins left by a previous run before creating accounts again. After any failed cleanup, inspect the journal and rerun E11 with `--refaire` once the controllers are healthy.

### Access matrix for the showcase

`out/E11/matrice-acces.md` is the service-by-share table. Each cell shows expected / observed access. The matching `matrice-acces.json` has `version: 1`, ordered column names in `partages` and one object per department in `services`.

- `groupe` is the domain group from the P: mapping. Use it to match residents' group membership. `partage` is the department share and `compte` is the temporary login.
- `kerberos` and `visibilite` are booleans. A `null` value indicates the check was skipped.
- `acces` is keyed by share name. Each entry has `attendu` and `obtenu`. Access states are `réussite` and `refus NT_STATUS_ACCESS_DENIED`. An observed SMB or transport failure is `erreur SMB, Kerberos ou réseau`, and `null` indicates a skipped probe.
- A service row passes when its two booleans are true and every observed value matches its expectation. Domain checks and cleanup are recorded in `resultat.json`. Early failures can leave the matrix empty or partially filled.

### E11 checks on the lab host

Run E11 with DC01 powered on and the lab environment loaded. Inspect `out/E11/resultat.json`, `journal.txt` and both matrix files. Confirm the four ticket acquisitions and destructions, the twenty access results, the four share listings and successful deletion. The following commands can also be run separately.

```bash
sudo -n podman exec dc02 samba-tool fsmo show
sudo -n podman exec dc02 samba-tool drs showrepl
sudo -n podman exec dc02 samba-tool gpo listall
sudo -n podman exec poste-test dig @10.50.0.20 _ldap._tcp.pme.lan. SRV +noall +answer
sudo -n podman exec poste-test dig @10.50.0.20 _msdcs.pme.lan. SOA +noall +answer
sudo -n podman exec dc02 date +%s
sudo -n podman exec poste-test date +%s
sudo -n podman exec fichiers wbinfo -t
sudo -n podman exec dc02 samba-tool user list | awk '/^test-e11-/'
```

## E12 final snapshot

- E12 checks free space, the running state of DC01, dc02 and `fichiers`, and `LAB_ADMIN_PASSWORD`. It takes the live `avant-arret` snapshot while DC01 is online. `--refaire` replaces that snapshot, and older restoration scripts reject the new snapshot description.
- The root-owned `0700` directory `/srv/labo/sauvegardes/E12-<stamp>` contains the dc02 online backup, exact data archives for dc02 and `fichiers`, the DC01 XML and the nftables ruleset. E12 restarts each container after its data archive, checks replication and file server trust, and records the local `fichiers` image tag and ID. The file server archive includes the bind mounts and Samba's `security.NTACL` attributes. `go-nogo.md` is also available in `out/E12/`.
- On the lab host, run `sudo -n bash /srv/labo/sauvegardes/E12-<stamp>/restaurer.sh --verifier` to check the archive hashes, the tar listings and the matching snapshot. E12 runs this check after `bash -n`. For rollback, run the same script without `--verifier`. It reverts and starts DC01, moves both current data directories aside and restores the exact archives before starting their containers. Keep the saved DC01 XML and firewall ruleset as references.
- After reviewing E12, the operator can approve E13 using the decision file below.

## E13 trial shutdown of DC01

Before running E13, save the manager's approval in `lab/agents/executeur/decisions/go-E13.json` on the lab host. Enter `go` exactly, the approver's name, a valid `YYYY-MM-DD` date and an integer observation time from 1 to 1440 minutes.

```json
{"decision": "go", "approuve_par": "Operator name", "date": "2026-12-14", "periode_observation_minutes": 30}
```

- A missing or invalid file or a `no-go` decision stops the run before any lab command. E13 verifies the E12 `avant-arret` snapshot, that DC01 and the three containers are running, that dc02 holds all seven FSMO roles, and that inbound replication is healthy. It then reads `/etc/resolv.conf` and Samba's effective `dns forwarder` on dc02 using `testparm`. If either lists `10.50.0.10`, E13 reports where it found the dependency and stops before shutdown or account creation. It also checks that E11's temporary account names are available. For `--refaire`, start DC01 first. A rejected rerun before shutdown reports failure and preserves a previously completed E13 in `etat.json` for `lab/demarrer-labo.sh`.
- E13 requests a graceful shutdown of `unforest-dc01` through WinRM, with ACPI as a fallback, and polls libvirt every five seconds for up to five minutes. It creates one test account per department on dc02. From `poste-test`, each round asks dc02 for the two host A records and the LDAP and Kerberos SRV records. Each account obtains a new Kerberos ticket, lists its own share and `Commun`, and must receive `NT_STATUS_ACCESS_DENIED` on another department's share. Its authenticated SMB share listing must include its own share and `Commun`. E13 destroys the ticket caches, reads `julien.morel` on dc02 and checks the `fichiers` machine trust with `wbinfo -t`. Remaining DC01 SRV records, failed inbound replication partitions and unreadable replication status are observations. E13 reads `drs showrepl` as JSON first and falls back to text. E16 handles DNS cleanup.
- Rounds start after shutdown and account setup, then repeat every five minutes and at the end of the agreed period. E13 deletes the temporary accounts and verifies their absence. `out/E13/observation.json` and `observation.md` record the rounds, and `compte-rendu-arret.md` summarizes a successful trial. DC01 stays off after success.
- A shutdown timeout or a failed check during the trial triggers `virsh start unforest-dc01`. E13 waits up to 600 seconds for WinRM on `10.50.0.10:5985`, then uses a 120-second window to force replication and check inbound replication on dc02. For each of the five naming contexts (domain, configuration, schema, DomainDnsZones and ForestDnsZones), dc02 pulls from DC01 with authenticated `samba-tool drs replicate`. DC01 pulls from dc02 with `repadmin /replicate /force` in one WinRM script per attempt. E13 retries unsuccessful requests in the same window and reports the outcome for each partition and direction, including WinRM errors. The inbound check on dc02 determines whether replication recovered. The trial reports failure even if recovery succeeds.
- To restart DC01 after a successful trial, run `virsh -c qemu:///system start unforest-dc01` and then `lab/demarrer-labo.sh`. Check inbound replication on dc02 manually, since the startup script skips the DC01 checks when E13 is marked complete. If there is damage, the operator can verify the E12 backups using the matching `restaurer.sh --verifier` and run `restaurer.sh` manually to revert the `avant-arret` snapshot and restore the data from that backup.

## E14 tests with DC01 off and final security review

- Set `LAB_ADMIN_PASSWORD` and leave DC01 off. E14 checks the VM state, the three running containers and dc02's DNS independence before creating accounts.
- E14 repeats E11's FSMO, GPO, SYSVOL, trust, client and full access checks. It resolves both DNS zones through dc02 (at least 37 and 21 records). It skips the DC01 clock and DNS comparisons. Replication status and DNS references to DC01 are observations. E16 handles DNS cleanup.
- References to DC01 in active Samba, Kerberos, resolver, hosts or client mount files fail the review. The historical path in SYSVOL's `Drives.xml` is exempt. E14 checks E10's Samba parameters, required SMB signing and rejection of unsigned LDAP binds without changing settings.
- E14 compares nft rules with the latest E12 backup, ignoring warning lines and packet and byte counts. Differences are observations. A missing or unreadable backup fails the check.
- `out/E14/` contains `matrice-acces.json`, `matrice-acces.md`, `dependances-dc01.json`, `dependances-dc01.md` and `revue-securite.md`. Only changed rules produce `nft-differences.txt`.
- E14 never restarts DC01, even on failure. The operator decides whether to roll back. Only if a user-facing service is broken, run `virsh -c qemu:///system start unforest-dc01` and then `lab/demarrer-labo.sh`.

## E15 snapshot before removing DC01

After E14, save the client's written approval in `lab/agents/executeur/decisions/accord-retrait-E15.json` on the lab host.

```json
{"decision": "go", "approuve_par": "Operator name", "date": "2026-12-15"}
```

- A missing, invalid or refused approval stops E15 before any lab command. Set `LAB_ADMIN_PASSWORD`, leave DC01 off and keep dc02 running. E15 checks for one file-backed disk and enough space on `/srv/donnees` for its size plus 2 GB.
- E15 reads back a fresh dc02 online backup, then creates the atomic cold snapshot `avant-retrait`. It reuses an existing snapshot only if its description starts with `unforest E15`. It checks DC01 is off before and after the sparse copy, compares both SHA-256 digests and checks the snapshot in the copy.
- Each run saves the archive, disk image, VM and snapshot XML and `SHA256SUMS` in `/srv/donnees/unforest-conservation/E15-<UTC stamp>/` (root, mode 0700). From a shell with directory access, verify with `cd <dir> && sudo sha256sum -c SHA256SUMS`.
- `out/E15/conservation.md` records approval, location, sizes and digests. DC01 stays off. E15 leaves the domain unchanged and keeps earlier backups.

## E16 removal of DC01

- Save a separate written approval in `decisions/accord-retrait-E16.json` using the E15 format. Missing, invalid or refused approval stops E16 before any lab command.
- E16 requires a successful E15 result. It checks the archive SHA-256, disk copy size and `avant-retrait` snapshot, then checks `LAB_ADMIN_PASSWORD`, DC01 shutdown, all three running containers and all seven FSMO roles on dc02.
- E16 writes `out/E16/retour-arriere.md` before making changes. It checks the Domain Controllers OU and Sites, skips demotion if both are clear, then cleans DC01 references in `pme.lan` and `_msdcs.pme.lan`. It adds dc02 as an apex NS before removing DC01 there if needed. A SOA citing DC01 requires a manual decision and fails the step.
- E16 checks both directory locations and DNS again, verifies FSMO ownership and requires no failed inbound replication partners. Right after the demotion dc02 still lists failing links from DC01, so a failure triggers `samba-tool drs kcc` and a re-check for up to 2 minutes. The DNS resolution floor drops to 19 and 11 records once DC01's records are gone. It repeats E14 acceptance and security checks under `out/E16/`. Any remaining DNS reference fails E16. See `compte-rendu.md` for operations and failures.
- **Manual rollback only.** Follow `retour-arriere.md` to stop dc02, restore the E15 domain archive into a new directory, keep the current directory aside, swap in the restore and restart dc02. `samba-tool domain backup restore` requires `--newservername` and Samba is expected to refuse a name that already exists in the archive (to verify), so this path recreates the controller under a new name. To get dc02 back exactly, take a cold rollback point right before E16 with `lab/avant-e16.sh` (it stops `fichiers` and dc02 for a few seconds, archives both data directories and writes `restaurer.sh`), check it with `restaurer.sh --verifier`, and run `restaurer.sh` to roll back. Tested on the lab on 16/12: restore, then `executer.py --etape E14 --refaire` gave 69/69. Do not use E12's `restaurer.sh` for this: it reverts DC01 to `avant-arret` and starts it, which undoes E13 as well. Only if DC01 must return, revert to `avant-retrait` and start it. Then run `lab/demarrer-labo.sh`. E16 never restarts DC01 or rolls back automatically.

## E17 manager documentation

- After E16, E17 reads `out/etat.json`, step results and hashes, the E10 GPO comparison, approvals in `decisions/`, available E14–E16 reports and the E12 and E15 backup listings. For legacy `admins.json` without a decision date, it labels the UTC file modification date.
- Read-only probes check container images and states, DC01, FSMO ownership and lab firewall rules. E17 never restores data or starts DC01.
- `out/E17/document-gerant.md` includes missing evidence even when checks fail. Claude can supply a short introduction from a redacted summary. A standard introduction is used on failure. Pandoc adds `document-gerant.html` when installed. Recover a previous document from history.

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
