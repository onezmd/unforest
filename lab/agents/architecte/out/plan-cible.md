# Plan cible : migration PME Dupont vers le libre

## Cible
- **dc02 (10.50.0.20)** : Samba AD DC 4.22, DC principal. Il porte les 5 rôles FSMO, le DNS (zones pme.lan et _msdcs.pme.lan), Kerberos et SYSVOL.
- **fichiers (10.50.0.30)** : conteneur Samba (512 Mo) membre du domaine. Il sert les 5 partages (Commercial, Commun, Compta, Direction, Technique) avec ACL par groupe et masquage des dossiers non autorisés.
- **poste-test (10.50.0.31)** : conteneur d'essai jetable (256 Mo).
- **DC01 (10.50.0.10)** : Windows Server 2022, retiré en dernier, après tests et retour arrière prêt.
- RAM des nouveaux services : 768 Mo sur 2048 Mo de budget.

## Schéma réseau (texte)
```
10.50.0.0/24 (isolé, sans Internet)
 .1  hôte Fedora / passerelle
 .10 DC01 (temporaire, retiré à la fin)
 .20 dc02  Samba AD DC (DNS, Kerberos, LDAP, SMB)
 .30 fichiers  Samba (SMB 445)
 .31 poste-test
```
Pare-feu nft : refus par défaut. Clients vers dc02 : DNS, Kerberos, LDAP, SMB, RPC. Clients vers fichiers : 445. DC01 et dc02 s'échangent la réplication tant que DC01 existe.

## Étapes
| Étape | Quoi | Agent | Risque |
|---|---|---|---|
| E1 | État de dc02 et réplication | construction | faible |
| E2 | Instantanés et sauvegardes avant FSMO | retour-arriere | faible |
| E3 | Transfert des 5 rôles FSMO vers dc02 | migrateur | élevé |
| E4 | Copie de SYSVOL (6 GPO) | migrateur | moyen |
| E5 | Mots de passe, verrouillage, Kerberos | migrateur | faible |
| E6 | Conteneur fichiers et jonction au domaine | construction | moyen |
| E7 | Partages, ACL, masquage, données | migrateur | moyen |
| E8 | Modèles de montage Linux (lecteurs P:) | migrateur | faible |
| E9 | Comptes à privilèges | securite | faible |
| E10 | Réglages de sécurité Windows vs Samba | securite | moyen |
| E11 | Tests complets, DC01 allumé | testeur | faible |
| E12 | Instantané final avant arrêt | retour-arriere | faible |
| E13 | Arrêt d'essai de DC01 | migrateur | moyen |
| E14 | Tests, DC01 éteint | testeur | faible |
| E15 | Instantané avant retrait | retour-arriere | faible |
| E16 | Retrait définitif de DC01 | migrateur | élevé |
| E17 | Documentation | redacteur | faible |

Chaque étape a une vérification et un retour arrière concrets, avec des outils déterministes (samba-tool, smbclient, ldbsearch, podman, virsh, nft, rsync, setfacl). Un instantané précède chaque action irréversible (E3, E13 et E16).

## Reporté
- **W6 (bannière)** et **W7 (supports amovibles)** : en attente de la réponse du client, et il n'y a pas de poste Linux à tester.

## Décisions attendues du gérant
1. Rôle et système de dc02 ; nombre et type de postes à migrer.
2. Vérifier si les données de partage sont complètes ou un simple jeu d'essai.
3. Lecteur pour le partage Commun, bannière, blocage des supports amovibles.
4. Comptes administrateurs nominatifs et historique des mots de passe (aujourd'hui 0).
5. Services hors inventaire (DHCP, imprimantes, VPN…), redirecteurs DNS.
6. Besoins Nextcloud (pas planifié en v1).
7. Durée d'observation avec DC01 éteint et accord écrit avant son retrait définitif.
