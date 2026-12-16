# Hardening auditor

A read-only audit of the migrated Samba domain (`dc02` and `fichiers`), mapped to the ANSSI Active Directory control points. It reads configuration and directory attributes only: no exploitation, no password cracking, nothing is decrypted.

```bash
cd unforest/lab
python3 agents/auditeur/auditeur.py              # constats.json + deterministic report
source ~/.config/unforest/claude.env
python3 agents/auditeur/auditeur.py --rapport    # report for the manager written by Claude
```

Output goes to `agents/auditeur/out/` (`constats.json`, `rapport-audit.md`, `journal.txt`). Each finding has a control id, a severity, the object, a one-line finding, the exact fix and the ANSSI reference. A collection that fails is recorded as a failed check and the audit is marked `incomplet`: a control never passes silently. Claude only writes the report; if its report leaves out a finding, the deterministic report is used instead.

| Id | Reads | Finds |
|---|---|---|
| `asrep` | `userAccountControl` | Kerberos pre-authentication disabled |
| `spn_privilegie`, `spn` | `servicePrincipalName`, nested group members | privileged service accounts exposed by an SPN |
| `mdp_non_requis` | `userAccountControl` | empty password allowed |
| `chiffrement_reversible` | `userAccountControl`, password settings | reversibly stored passwords |
| `mdp_sans_expiration_privilegie` | `userAccountControl` | privileged passwords that never expire |
| `delegation_non_contrainte` | `userAccountControl` | unconstrained delegation outside the DCs |
| `gpp_cpassword` | SYSVOL `*.xml` | Group Policy Preferences passwords |
| `acl_groupe_privilegie` | `samba-tool dsacl get` on the privileged groups and the domain root | hidden write rights, `member` writes, replication rights |
| `politique_mdp` | `samba-tool domain passwordsettings show` | length < 12, no complexity, no lockout |
| `smb_conf_dc02` | `testparm` on dc02 | NTLMv1, LANMAN, signing, schannel, LDAP strong auth, SMB1 |
| `dns_maj_non_securisees` | `testparm` on dc02 | non-secure DNS updates |
| `invite_actif` | `userAccountControl` | Guest enabled |
| `partage_tout_le_monde` | `sharesec --view-all`, `testparm` on fichiers | shares open to Everyone, Anonymous or guests |
| `compte_privilegie_inactif` | `lastLogonTimestamp`, `whenCreated` | privileged accounts unused for 90 days |

The ACL allowlist (`ACL_ALLOWED`) holds the trustees a fresh Samba domain grants by default. On the lab after E16, the audit reports zero findings.

## Measured on the lab

`lab/target/failles` hides known misconfigurations on decoy accounts and keeps the answer key out of the auditor's reach. On 16/12/2026, blind runs found 6/6 hidden failles (seed 2026) and 13/13 (all of them, seed 1), with no false positive; the lab went back to zero findings afterwards and E14 passed 69/69. The first runs also caught a real auditor bug: Samba reads `allow dns updates = nonsecure` back as `nonsecure and secure`. Sample output: [exemple/rapport-audit.md](exemple/rapport-audit.md), [exemple/score.json](exemple/score.json).

## Tests

```bash
python3 -m unittest discover -s lab/agents/auditeur/tests -v
```
