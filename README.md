# unforest

A team of AI agents that moves a small organisation off Microsoft Active Directory to Samba, end to end, on a lab replica first.

The agents take over a Windows domain the way a consultant would: they survey it, write a migration plan for a human to approve, take snapshots, move identities, policies, files and permissions to Samba, harden the result, test it as real users, and document it. Every step can be rolled back.

![The migration replayed in the showcase: employees, groups, policies and shares cross from the Microsoft forest to the Samba village, then DC01 is shut down and removed](docs/unforest.gif)

*The real lab run, replayed by the showcase in `lab/vitrine` (sped up). Try it: [onezmd.github.io/unforest](https://onezmd.github.io/unforest/).*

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
| Auditor | Audits the result read-only against the ANSSI Active Directory control points and writes the report for the manager. |

The LLM decides and writes. Every action goes through deterministic tools (`samba-tool`, `smbcacls`, `testparm`, `ldapsearch`, WinRM) and every step ends with deterministic checks: a step is done only when all its checks pass.

## Lab

- Source: Windows Server 2022 evaluation, domain `pme.lan`, a fictional 15-person company with groups, GPOs and shares, built by script (`lab/source`).
- Target: Samba AD DC and a Samba file server in Podman containers (`lab/target`).
- Host: one x86 Linux machine with KVM and about 8 GB of RAM.

See [lab/README.md](lab/README.md) to build it.

## Status

All 17 steps of the approved plan ran on the lab, from the survey (E1) to the removal of the Windows DC (E16) and the manager's file (E17). Samba is now the only domain controller of `pme.lan`, every step ended with all its checks passing, and a reboot of the host brings the lab back on its own.

| Steps | What they did on the lab |
|---|---|
| E1–E5 | Survey, backups, FSMO transfer to Samba, SYSVOL and domain policies |
| E6–E8 | File server, shares with their ACLs, Linux drive mapping |
| E9–E10 | Privileged accounts review, Samba hardening against the Windows defaults |
| E11–E14 | User tests with DC01 on, rollback point, trial shutdown, tests without DC01 (69/69) |
| E15–E17 | Archive, removal of DC01 from the domain, document for the manager |

### Is the result secure?

The auditor (`lab/agents/auditeur`) checks the migrated domain read-only: Kerberos pre-authentication, privileged SPNs, unconstrained delegation, hidden write rights on Domain Admins, GPP passwords in SYSVOL, password policy, NTLMv1 and SMB signing, DNS updates, open shares, and more. To measure it, `lab/target/failles` hides known misconfigurations on decoy accounts, keeps the answer key out of the auditor's reach, grades the blind audit, then undoes everything.

On the lab: 0 findings on the migrated domain; 13 of 13 hidden failles found, with no false positive; back to 0 after the exercise. See the [sample report](lab/agents/auditeur/exemple/rapport-audit.md).

Mail (Exchange / Microsoft 365) is out of scope for v1.

## License

[AGPL-3.0-or-later](LICENSE)
