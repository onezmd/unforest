# unforest

A team of AI agents that moves a small organisation off Microsoft Active Directory to Samba, end to end, on a lab replica first.

The agents take over a Windows domain the way a consultant would: they survey it, write a migration plan for a human to approve, take snapshots, move identities, policies, files and permissions to Samba, harden the result, test it as real users, and document it. Every step can be rolled back.

## How it works

| Agent | Job |
|---|---|
| Inventory | Reads the Windows domain without changing it: users, groups, GPOs, shares, ACLs. |
| Architect | Maps every Microsoft component to an open-source equivalent and writes a step-by-step plan. A human approves it (the approval is bound to the plan's SHA-256). |
| Rollback | Snapshots the source DC and backs up the target before every risky step. |
| Builder | Builds the target containers and joins them to the domain. |
| Migrator | Joins Samba AD to the Windows domain, transfers the FSMO roles, copies SYSVOL, policies, shares and ACLs. |
| Security | Reviews privileged accounts and hardens Samba against the Windows defaults. |
| Tester | Replays user tasks before and after the switch. |
| Writer | Produces the technical file and the user guide. |

The LLM decides and writes. Every action goes through deterministic tools (`samba-tool`, `smbcacls`, `testparm`, `ldapsearch`, WinRM) and every step ends with deterministic checks: a step is done only when all its checks pass.

## Lab

- Source: Windows Server 2022 evaluation, domain `pme.lan`, a fictional 15-person company with groups, GPOs and shares, built by script (`lab/source`).
- Target: Samba AD DC and a Samba file server in Podman containers (`lab/target`).
- Host: one x86 Linux machine with KVM and about 8 GB of RAM.

See [lab/README.md](lab/README.md) to build it.

## Status

| Steps | State |
|---|---|
| E1–E5: survey, backups, FSMO transfer, SYSVOL, domain policies | Run on the lab |
| E6–E7: file server and shares with ACLs | Written, not yet run |
| E9–E10: privileged accounts, Samba hardening | Written, not yet run |
| E8, E11–E17: Linux drive mapping, tests, DC01 shutdown and removal, documentation | To do |

Mail (Exchange / Microsoft 365) is out of scope for v1.

## License

[AGPL-3.0-or-later](LICENSE)
