# Hidden failles (lab exercise)

Measures the hardening auditor. The script hides known Active Directory misconfigurations in the lab, the auditor runs blind, then the script grades it and puts the lab back. Lab only: every faille lives on a decoy account created for the exercise (never on the employees), or is a setting whose previous value is saved.

```bash
cd unforest/lab
python3 agents/auditeur/auditeur.py && cp agents/auditeur/out/constats.json /tmp/reference.json
python3 target/failles/failles.py semer --graine 2026 --nombre 6
python3 agents/auditeur/auditeur.py
python3 target/failles/failles.py noter --constats agents/auditeur/out/constats.json --reference /tmp/reference.json
python3 target/failles/failles.py retirer
```

- `semer` first takes a cold rollback point with `lab/point-retour.sh failles`, then draws the failles from the seed, applies them, reads each one back, and writes the answer key to `/srv/labo/failles/corrige.json` (root only, outside the repository). If one faille fails, everything already applied is undone in reverse order and no key is written. It refuses to run while a key exists.
- `retirer` undoes the key in reverse order and archives it as `corrige-<stamp>.retire.json`. If an undo fails, it says so and points to the rollback point's `restaurer.sh`.
- `noter` matches findings to the key by control id and object, and lists the extra findings that were not in the reference audit.

| Faille | What is hidden | Expected control |
|---|---|---|
| F1 | decoy without Kerberos pre-authentication | `asrep` |
| F2 | decoy in Domain Admins with an SPN | `spn_privilegie` |
| F3 | decoy with `PASSWD_NOTREQD` | `mdp_non_requis` |
| F4 | decoy with reversible encryption | `chiffrement_reversible` |
| F5 | decoy in Backup Operators whose password never expires | `mdp_sans_expiration_privilegie` |
| F6 | decoy trusted for unconstrained delegation | `delegation_non_contrainte` |
| F7 | `Groups.xml` with a `cpassword` (random bytes, not a real password) in the Default Domain Policy | `gpp_cpassword` |
| F8 | a write ACE for a decoy on Domain Admins | `acl_groupe_privilegie` |
| F9 | minimum password length 7, no lockout | `politique_mdp` |
| F10 | `ntlm auth = ntlmv1-permitted` on dc02 | `smb_conf_dc02` |
| F11 | `allow dns updates = nonsecure` on dc02 | `dns_maj_non_securisees` |
| F12 | Guest enabled | `invite_actif` |
| F13 | Everyone FULL on the `Commun` share | `partage_tout_le_monde` |

Decoy passwords are random, held in memory only and masked in the journals.

## Tests

```bash
python3 -m unittest discover -s lab/target/failles/tests -v
```
