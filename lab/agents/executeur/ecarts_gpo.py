"""Verified verdicts for the default-GPO settings that E10 could not map to a Samba setting.

E10 lists 29 settings from the two default GPOs (27 "écart à traiter" + 2 "sans objet"). The PME never customised
those GPOs. Each one below was checked on the real lab on 16/12/2026 (dc02, Samba AD), either by a test or by
reading Samba's own privilege database (/var/lib/samba/private/privilege.ldb).
"""

# Verdicts, from the reader's point of view.
SANS_OBJET = "sans objet sous Linux"
EQUIVALENT = "équivalent vérifié"
PLUS_STRICT = "Samba plus strict"
DESACTIVE = "désactivé sous Windows aussi"

# Rights that only govern what happens on the Windows machine itself. A Linux controller has no such notion:
# root, sudo and PAM play this part. Samba still records the Windows defaults in privilege.ldb.
_LOCAL = {
    "SeAssignPrimaryTokenPrivilege": "remplacer le jeton d’un processus",
    "SeAuditPrivilege": "écrire dans le journal de sécurité de Windows",
    "SeBatchLogonRight": "ouvrir une session en tâche planifiée sur le contrôleur",
    "SeChangeNotifyPrivilege": "traverser les dossiers de Windows",
    "SeCreatePagefilePrivilege": "créer le fichier d’échange",
    "SeDebugPrivilege": "déboguer les programmes",
    "SeIncreaseBasePriorityPrivilege": "augmenter la priorité des programmes",
    "SeIncreaseQuotaPrivilege": "régler la mémoire des programmes",
    "SeInteractiveLogonRight": "ouvrir une session au clavier du contrôleur",
    "SeLoadDriverPrivilege": "charger des pilotes",
    "SeNetworkLogonRight": "accéder au contrôleur depuis le réseau (accordé à tous par défaut)",
    "SeProfileSingleProcessPrivilege": "mesurer les performances d’un programme",
    "SeShutdownPrivilege": "éteindre le contrôleur depuis son clavier",
    "SeSystemEnvironmentPrivilege": "modifier le micrologiciel",
    "SeSystemProfilePrivilege": "mesurer les performances du système",
    "SeSystemTimePrivilege": "changer l’heure",
    "SeUndockPrivilege": "retirer un portable de sa station d’accueil",
}

VERDICTS = {name: (SANS_OBJET, f"Droit local de Windows ({what}).", "Aucun équivalent sur un contrôleur Linux.")
            for name, what in _LOCAL.items()}

_PRIVILEGE_LDB = "Accordé aux mêmes groupes que sous Windows (privilege.ldb de dc02)"
VERDICTS.update({
    "SeBackupPrivilege": (EQUIVALENT, "Sauvegarder les fichiers.",
                          f"{_PRIVILEGE_LDB} : Administrateurs, Opérateurs de sauvegarde, Opérateurs de serveur."),
    "SeRestorePrivilege": (EQUIVALENT, "Restaurer les fichiers.",
                           f"{_PRIVILEGE_LDB} : Administrateurs, Opérateurs de sauvegarde, Opérateurs de serveur."),
    "SeTakeOwnershipPrivilege": (EQUIVALENT, "Prendre possession des fichiers.", f"{_PRIVILEGE_LDB} : Administrateurs."),
    "SeSecurityPrivilege": (EQUIVALENT, "Gérer l’audit et le journal de sécurité.", f"{_PRIVILEGE_LDB} : Administrateurs."),
    "SeRemoteShutdownPrivilege": (EQUIVALENT, "Éteindre le contrôleur à distance.",
                                  f"{_PRIVILEGE_LDB} : Administrateurs, Opérateurs de serveur."),
    "SeEnableDelegationPrivilege": (
        EQUIVALENT, "Autoriser la délégation Kerberos sur un compte.",
        "Testé : un employé qui a tous les droits sur un ordinateur est refusé (« not permitted without the "
        "SeEnableDelegationPrivilege »), l’administrateur est autorisé."),
    "SeMachineAccountPrivilege": (
        PLUS_STRICT, "Ajouter un ordinateur au domaine.",
        "Testé : sous Windows, tout employé peut ajouter 10 ordinateurs ; sur dc02 un employé est refusé "
        "(« insufficient access rights »). Seul l’administrateur joint les postes."),
    "TicketValidateClient": (
        EQUIVALENT, "Vérifier le compte à chaque demande de ticket Kerberos.",
        "Testé : après désactivation d’un compte, son ticket encore valide ne donne plus accès "
        "(« KDC policy rejects request »)."),
    "LSAAnonymousNameLookup": (EQUIVALENT, "Refuser la traduction de noms sans authentification.",
                               "Testé : la recherche anonyme est refusée (NT_STATUS_ACCESS_DENIED)."),
    "ForceLogoffWhenHourExpire": (DESACTIVE, "Déconnecter à la fin des horaires autorisés.",
                                  "Valeur 0 dans la GPO par défaut : rien à reproduire."),
})


def verdict(setting):
    """Return (verdict, what it means, evidence) for an E10 setting, or None when it was not reviewed."""
    name = setting.get("name", "")
    if name == "SecurityOptions":
        value = setting.get("value", "")
        name = next((key for key in ("LSAAnonymousNameLookup", "ForceLogoffWhenHourExpire") if key in value), name)
    return VERDICTS.get(name)
