# Rapport d'audit sécurité : domaine pme.lan

Audit généré le 16 décembre 2026. Verdict : complet.

## En bref

- L'audit a relevé 13 constats : 4 critiques et 9 de gravité haute. Aucun n'est de gravité moyenne ou faible.
- Les 4 failles critiques permettent à un attaquant de prendre le contrôle du domaine : droit d'écriture sur Domain Admins, délégation non contrainte, mot de passe GPP exposé et compte administrateur de service exposé par un SPN.
- Il faut corriger les points critiques en priorité, puis traiter les points de gravité haute (comptes, politique de mots de passe, DNS, NTLM, partage).

## Constats critiques

- **svc-imprimante**
  - Constat : ce compte a un droit d'écriture (WP) sur CN=Domain Admins,CN=Users,DC=pme,DC=lan. Il peut se rendre administrateur.
  - Correctif : `samba-tool dsacl delete --objectdn='CN=Domain Admins,CN=Users,DC=pme,DC=lan' --sddl='(A;;WP;;;S-1-5-21-366570408-3869574673-588985992-2684)'`

- **m.roux.admin**
  - Constat : ce compte peut se faire passer pour n'importe quel utilisateur auprès de tout service (délégation non contrainte).
  - Correctif : retirer TRUSTED_FOR_DELEGATION (0x80000) de m.roux.admin.

- **pme.lan/Policies/{31B2F340-016D-11D2-945F-00C04FB984F9}/MACHINE/Preferences/Groups/Groups.xml**
  - Constat : un mot de passe GPP, chiffré avec une clé publiée par Microsoft, est stocké dans SYSVOL.
  - Correctif : supprimer ce fichier Groups.xml et changer le mot de passe du compte concerné.

- **test.migration**
  - Constat : compte de service privilégié (Administrators, Domain Admins) exposé par un SPN.
  - Correctif : sortir test.migration des groupes privilégiés ou retirer son SPN (`samba-tool spn delete`).

## Constats de gravité haute

- **stagiaire.compta**
  - Constat : la pré-authentification Kerberos est désactivée sur ce compte.
  - Correctif : retirer DONT_REQ_PREAUTH (0x400000) de userAccountControl.

- **j.perrin**
  - Constat : le mot de passe de ce compte est stocké de façon réversible.
  - Correctif : retirer ENCRYPTED_TEXT_PWD_ALLOWED (0x80), puis changer son mot de passe.

- **allow dns updates**
  - Constat : n'importe qui peut modifier les enregistrements DNS du domaine.
  - Correctif : mettre « allow dns updates = secure only » dans [global] de dc02.

- **Guest**
  - Constat : le compte Invité est activé.
  - Correctif : `samba-tool user disable Guest`

- **c.lambert**
  - Constat : ce compte accepte un mot de passe vide.
  - Correctif : retirer PASSWD_NOTREQD (0x20) de userAccountControl.

- **l.faure**
  - Constat : compte privilégié (Backup Operators) dont le mot de passe n'expire jamais.
  - Correctif : `samba-tool user setexpiry l.faure --days=365`

- **Commun**
  - Constat : le partage Commun donne le contrôle total (FULL) à S-1-1-0, c'est-à-dire à tout le monde.
  - Correctif : `sharesec Commun --remove=S-1-1-0:ALLOWED/0/FULL`

- **politique de mots de passe**
  - Constat : la politique est faible. La longueur minimale est de 7 caractères (< 12) et aucun verrouillage n'est prévu après des échecs.
  - Correctif : `samba-tool domain passwordsettings set --min-pwd-length=12 --complexity=on --account-lockout-threshold=5`

- **ntlm auth**
  - Constat : sur dc02, « ntlm auth = ntlmv1-permitted » affaiblit le domaine.
  - Correctif : mettre « ntlm auth = ntlmv2-only » dans [global] de dc02.

## Constats de gravité moyenne

Aucun constat.

## Constats de gravité faible

Aucun constat.

Contrôles effectués : 6, constats : 13.
