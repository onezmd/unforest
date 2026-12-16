# Inventory agent

The inventory reads the source domain **pme.lan** from **DC01** using Windows PowerShell 5.1. It collects the AD topology, password policies, OUs, users, groups, computers, GPO reports, SYSVOL file hashes, SMB and NTFS access rules, AD-integrated DNS and installed server features. The user query selects account metadata only. The agent makes no LLM calls.

The collector uses read operations in AD, DNS, Group Policy, SYSVOL and the local filesystem. The Python runner executes the script in memory over the lab's NTLM-encrypted WinRM connection as PME\administrator. All output files are written on the Linux host.

## Run on the lab host

    cd unforest/lab
    source ~/.config/unforest/labo.env
    .venv/bin/python agents/inventaire/inventaire.py

The lab virtual environment provides pywinrm. Export LAB_ADMIN_PASSWORD in the environment file. LAB_WAIT_SECONDS uses the provisioning runner's timeout, with a default of 3600 seconds.

Replay captured stdout with Python 3.9+ using only the standard library.

    python3 agents/inventaire/inventaire.py --from-file /path/to/raw.txt --out /path/to/output

## Outputs

The default directory is lab/agents/inventaire/out/. Reruns replace the snapshot files and append to the event history.

| File | Contents |
| --- | --- |
| raw.txt | Original stdout with the inventory markers |
| inventaire.json | Schema 1 snapshot, formatted and sorted in UTF-8 |
| findings.json | Deterministic findings with info, warning or blocker severity and source evidence |
| summary.txt | Inventory counts and findings by severity |
| events.jsonl | Timestamped state changes for the UI, including errors |

The collector reports read failures in errors and continues collecting other sections. Child ACL reads cover up to six levels and 2,000 files or directories below each share root. File totals and extension counts cover the readable tree. Reparse points are skipped. The share records indicate when ACL reads are truncated or file statistics are incomplete. DNS keeps up to 500 records per AD-integrated zone and flags larger zones. GPO reports include UTF-8 XML in base64 when smaller than 64 KiB. If a report contains a legacy GPP credential attribute, the settings redact it and omit the raw XML.

The offline fixture follows the 15-person PME Dupont setup and includes test variations for explicit child ACLs, account flags, unrecognised GPO extensions and partial collection.

Logon timestamps use UTC ISO format when recorded. The password-change timestamp preserves the LDAP pwdLastSet integer, including zero when a change is required at next logon. User direct groups come from memberOf, with the primary group identified separately by RID.

## Local tests

    .venv/bin/python -m unittest discover -s tests -v
    .venv/bin/python -m unittest discover -s agents/inventaire/tests -v

On the first DC01 run, compare the account and drive map settings with their Get-GPOReport XML, verify security-filter principals against Get-GPPermission, and compare link order and flags with Group Policy Management. Check the DNS record data for A and SRV records and confirm that the local SYSVOL hashes cover the same DC01 policy contents.

## LLM analysis (`analyse.py`)

The second half reads `out/inventaire.json` and `out/findings.json` and asks Claude (headless `claude -p`) for a report
for the SME owner and a hand-off for the Architect agent.

```bash
cd unforest/lab
source ~/.config/unforest/claude.env      # CLAUDE_CODE_OAUTH_TOKEN (claude setup-token), never committed
python3 agents/inventaire/analyse.py  # N9LA_MODEL=sonnet by default
```

- Claude runs with no tools, no user settings (`--setting-sources ""`), its own system prompt, from an empty directory.
- Bulky fields (raw GPO XML, SYSVOL hashes, DNS records) are dropped before the call (~70k input tokens on PME Dupont).
- Grounding guard: every work item must cite existing finding ids; others go to `rejected_work_items`.
- Outputs: `out/rapport-inventaire.md` (French report) and `out/handoff-architecte.json` (services, work items, questions).
