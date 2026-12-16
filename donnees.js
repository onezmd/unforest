window.UNFOREST = {
  "genere_le": "2026-12-16T12:22:00+00:00",
  "source": "Sorties des agents du labo unforest",
  "demo": false,
  "domaine": {
    "nom": "pme.lan",
    "niveaux": {
      "domainFunctionalLevel": "Windows2012R2Domain",
      "forestFunctionalLevel": "Windows2012R2Forest"
    }
  },
  "objets": [
    {
      "id": "ou:1",
      "type": "ou",
      "nom": "Commercial",
      "attributs": {},
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "ou:2",
      "type": "ou",
      "nom": "Comptabilite",
      "attributs": {},
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "ou:3",
      "type": "ou",
      "nom": "Direction",
      "attributs": {},
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "ou:4",
      "type": "ou",
      "nom": "Domain Controllers",
      "attributs": {},
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "ou:5",
      "type": "ou",
      "nom": "Groupes",
      "attributs": {},
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "ou:6",
      "type": "ou",
      "nom": "Ordinateurs",
      "attributs": {},
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "ou:7",
      "type": "ou",
      "nom": "Technique",
      "attributs": {},
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "groupe:1",
      "type": "groupe",
      "nom": "Access Control Assistance Operators",
      "attributs": {
        "sam": "Access Control Assistance Operators"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "groupe:2",
      "type": "groupe",
      "nom": "Account Operators",
      "attributs": {
        "sam": "Account Operators"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "groupe:3",
      "type": "groupe",
      "nom": "Administrators",
      "attributs": {
        "sam": "Administrators"
      },
      "liens": [
        "partage:1",
        "partage:2",
        "partage:3",
        "partage:4",
        "partage:5"
      ],
      "etape": "E1"
    },
    {
      "id": "groupe:4",
      "type": "groupe",
      "nom": "Allowed RODC Password Replication Group",
      "attributs": {
        "sam": "Allowed RODC Password Replication Group"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "groupe:5",
      "type": "groupe",
      "nom": "Backup Operators",
      "attributs": {
        "sam": "Backup Operators"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "groupe:6",
      "type": "groupe",
      "nom": "Cert Publishers",
      "attributs": {
        "sam": "Cert Publishers",
        "groupes": [
          "Denied RODC Password Replication Group"
        ]
      },
      "liens": [
        "groupe:12"
      ],
      "etape": "E1"
    },
    {
      "id": "groupe:7",
      "type": "groupe",
      "nom": "Certificate Service DCOM Access",
      "attributs": {
        "sam": "Certificate Service DCOM Access"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "groupe:8",
      "type": "groupe",
      "nom": "Cloneable Domain Controllers",
      "attributs": {
        "sam": "Cloneable Domain Controllers"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "groupe:9",
      "type": "groupe",
      "nom": "Commercial",
      "attributs": {
        "sam": "Commercial"
      },
      "liens": [
        "partage:1"
      ],
      "etape": "E1"
    },
    {
      "id": "groupe:10",
      "type": "groupe",
      "nom": "Comptabilite",
      "attributs": {
        "sam": "Comptabilite"
      },
      "liens": [
        "partage:3"
      ],
      "etape": "E1"
    },
    {
      "id": "groupe:11",
      "type": "groupe",
      "nom": "Cryptographic Operators",
      "attributs": {
        "sam": "Cryptographic Operators"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "groupe:12",
      "type": "groupe",
      "nom": "Denied RODC Password Replication Group",
      "attributs": {
        "sam": "Denied RODC Password Replication Group"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "groupe:13",
      "type": "groupe",
      "nom": "Direction",
      "attributs": {
        "sam": "Direction"
      },
      "liens": [
        "partage:4"
      ],
      "etape": "E1"
    },
    {
      "id": "groupe:14",
      "type": "groupe",
      "nom": "Distributed COM Users",
      "attributs": {
        "sam": "Distributed COM Users"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "groupe:15",
      "type": "groupe",
      "nom": "DnsAdmins",
      "attributs": {
        "sam": "DnsAdmins"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "groupe:16",
      "type": "groupe",
      "nom": "DnsUpdateProxy",
      "attributs": {
        "sam": "DnsUpdateProxy"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "groupe:17",
      "type": "groupe",
      "nom": "Domain Admins",
      "attributs": {
        "sam": "Domain Admins",
        "groupes": [
          "Administrators",
          "Denied RODC Password Replication Group"
        ]
      },
      "liens": [
        "groupe:3",
        "groupe:12"
      ],
      "etape": "E1"
    },
    {
      "id": "groupe:18",
      "type": "groupe",
      "nom": "Domain Computers",
      "attributs": {
        "sam": "Domain Computers"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "groupe:19",
      "type": "groupe",
      "nom": "Domain Controllers",
      "attributs": {
        "sam": "Domain Controllers",
        "groupes": [
          "Denied RODC Password Replication Group"
        ]
      },
      "liens": [
        "groupe:12"
      ],
      "etape": "E1"
    },
    {
      "id": "groupe:20",
      "type": "groupe",
      "nom": "Domain Guests",
      "attributs": {
        "sam": "Domain Guests",
        "groupes": [
          "Guests"
        ]
      },
      "liens": [
        "groupe:27"
      ],
      "etape": "E1"
    },
    {
      "id": "groupe:21",
      "type": "groupe",
      "nom": "Domain Users",
      "attributs": {
        "sam": "Domain Users",
        "groupes": [
          "Users"
        ]
      },
      "liens": [
        "groupe:52"
      ],
      "etape": "E1"
    },
    {
      "id": "groupe:22",
      "type": "groupe",
      "nom": "Enterprise Admins",
      "attributs": {
        "sam": "Enterprise Admins",
        "groupes": [
          "Administrators",
          "Denied RODC Password Replication Group"
        ]
      },
      "liens": [
        "groupe:3",
        "groupe:12"
      ],
      "etape": "E1"
    },
    {
      "id": "groupe:23",
      "type": "groupe",
      "nom": "Enterprise Key Admins",
      "attributs": {
        "sam": "Enterprise Key Admins"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "groupe:24",
      "type": "groupe",
      "nom": "Enterprise Read-only Domain Controllers",
      "attributs": {
        "sam": "Enterprise Read-only Domain Controllers"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "groupe:25",
      "type": "groupe",
      "nom": "Event Log Readers",
      "attributs": {
        "sam": "Event Log Readers"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "groupe:26",
      "type": "groupe",
      "nom": "Group Policy Creator Owners",
      "attributs": {
        "sam": "Group Policy Creator Owners",
        "groupes": [
          "Denied RODC Password Replication Group"
        ]
      },
      "liens": [
        "groupe:12"
      ],
      "etape": "E1"
    },
    {
      "id": "groupe:27",
      "type": "groupe",
      "nom": "Guests",
      "attributs": {
        "sam": "Guests"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "groupe:28",
      "type": "groupe",
      "nom": "Hyper-V Administrators",
      "attributs": {
        "sam": "Hyper-V Administrators"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "groupe:29",
      "type": "groupe",
      "nom": "IIS_IUSRS",
      "attributs": {
        "sam": "IIS_IUSRS"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "groupe:30",
      "type": "groupe",
      "nom": "Incoming Forest Trust Builders",
      "attributs": {
        "sam": "Incoming Forest Trust Builders"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "groupe:31",
      "type": "groupe",
      "nom": "Key Admins",
      "attributs": {
        "sam": "Key Admins"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "groupe:32",
      "type": "groupe",
      "nom": "Network Configuration Operators",
      "attributs": {
        "sam": "Network Configuration Operators"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "groupe:33",
      "type": "groupe",
      "nom": "Performance Log Users",
      "attributs": {
        "sam": "Performance Log Users"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "groupe:34",
      "type": "groupe",
      "nom": "Performance Monitor Users",
      "attributs": {
        "sam": "Performance Monitor Users"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "groupe:35",
      "type": "groupe",
      "nom": "Pre-Windows 2000 Compatible Access",
      "attributs": {
        "sam": "Pre-Windows 2000 Compatible Access"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "groupe:36",
      "type": "groupe",
      "nom": "Print Operators",
      "attributs": {
        "sam": "Print Operators"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "groupe:37",
      "type": "groupe",
      "nom": "Protected Users",
      "attributs": {
        "sam": "Protected Users"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "groupe:38",
      "type": "groupe",
      "nom": "RAS and IAS Servers",
      "attributs": {
        "sam": "RAS and IAS Servers"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "groupe:39",
      "type": "groupe",
      "nom": "RDS Endpoint Servers",
      "attributs": {
        "sam": "RDS Endpoint Servers"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "groupe:40",
      "type": "groupe",
      "nom": "RDS Management Servers",
      "attributs": {
        "sam": "RDS Management Servers"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "groupe:41",
      "type": "groupe",
      "nom": "RDS Remote Access Servers",
      "attributs": {
        "sam": "RDS Remote Access Servers"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "groupe:42",
      "type": "groupe",
      "nom": "Read-only Domain Controllers",
      "attributs": {
        "sam": "Read-only Domain Controllers",
        "groupes": [
          "Denied RODC Password Replication Group"
        ]
      },
      "liens": [
        "groupe:12"
      ],
      "etape": "E1"
    },
    {
      "id": "groupe:43",
      "type": "groupe",
      "nom": "Remote Desktop Users",
      "attributs": {
        "sam": "Remote Desktop Users"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "groupe:44",
      "type": "groupe",
      "nom": "Remote Management Users",
      "attributs": {
        "sam": "Remote Management Users"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "groupe:45",
      "type": "groupe",
      "nom": "Replicator",
      "attributs": {
        "sam": "Replicator"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "groupe:46",
      "type": "groupe",
      "nom": "Schema Admins",
      "attributs": {
        "sam": "Schema Admins",
        "groupes": [
          "Denied RODC Password Replication Group"
        ]
      },
      "liens": [
        "groupe:12"
      ],
      "etape": "E1"
    },
    {
      "id": "groupe:47",
      "type": "groupe",
      "nom": "Server Operators",
      "attributs": {
        "sam": "Server Operators"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "groupe:48",
      "type": "groupe",
      "nom": "Storage Replica Administrators",
      "attributs": {
        "sam": "Storage Replica Administrators"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "groupe:49",
      "type": "groupe",
      "nom": "Technique",
      "attributs": {
        "sam": "Technique"
      },
      "liens": [
        "partage:5"
      ],
      "etape": "E1"
    },
    {
      "id": "groupe:50",
      "type": "groupe",
      "nom": "Terminal Server License Servers",
      "attributs": {
        "sam": "Terminal Server License Servers"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "groupe:51",
      "type": "groupe",
      "nom": "Tous",
      "attributs": {
        "sam": "Tous"
      },
      "liens": [
        "partage:2"
      ],
      "etape": "E1"
    },
    {
      "id": "groupe:52",
      "type": "groupe",
      "nom": "Users",
      "attributs": {
        "sam": "Users"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "groupe:53",
      "type": "groupe",
      "nom": "Windows Authorization Access Group",
      "attributs": {
        "sam": "Windows Authorization Access Group"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "utilisateur:1",
      "type": "utilisateur",
      "nom": "Administrator",
      "attributs": {
        "sam": "Administrator",
        "enabled": true,
        "adminCount": 1,
        "groupes": [
          "Administrators",
          "Domain Admins",
          "Enterprise Admins",
          "Group Policy Creator Owners",
          "Schema Admins"
        ]
      },
      "liens": [
        "groupe:3",
        "groupe:17",
        "groupe:22",
        "groupe:26",
        "groupe:46"
      ],
      "etape": "E1"
    },
    {
      "id": "utilisateur:2",
      "type": "utilisateur",
      "nom": "Antoine Dubois",
      "attributs": {
        "sam": "antoine.dubois",
        "displayName": "Antoine Dubois",
        "department": "Comptabilite",
        "enabled": true,
        "ou": "Comptabilite",
        "groupes": [
          "Comptabilite",
          "Tous"
        ]
      },
      "liens": [
        "groupe:10",
        "groupe:51"
      ],
      "etape": "E1"
    },
    {
      "id": "utilisateur:3",
      "type": "utilisateur",
      "nom": "Camille Petit",
      "attributs": {
        "sam": "camille.petit",
        "displayName": "Camille Petit",
        "department": "Commercial",
        "enabled": true,
        "ou": "Commercial",
        "groupes": [
          "Commercial",
          "Tous"
        ]
      },
      "liens": [
        "groupe:9",
        "groupe:51"
      ],
      "etape": "E1"
    },
    {
      "id": "utilisateur:4",
      "type": "utilisateur",
      "nom": "Claire Martin",
      "attributs": {
        "sam": "claire.martin",
        "displayName": "Claire Martin",
        "department": "Direction",
        "enabled": true,
        "ou": "Direction",
        "groupes": [
          "Direction",
          "Tous"
        ]
      },
      "liens": [
        "groupe:13",
        "groupe:51"
      ],
      "etape": "E1"
    },
    {
      "id": "utilisateur:5",
      "type": "utilisateur",
      "nom": "Guest",
      "attributs": {
        "sam": "Guest",
        "enabled": false,
        "groupes": [
          "Guests"
        ]
      },
      "liens": [
        "groupe:27"
      ],
      "etape": "E1"
    },
    {
      "id": "utilisateur:6",
      "type": "utilisateur",
      "nom": "Hugo Leroy",
      "attributs": {
        "sam": "hugo.leroy",
        "displayName": "Hugo Leroy",
        "department": "Technique",
        "enabled": true,
        "ou": "Technique",
        "groupes": [
          "Technique",
          "Tous"
        ]
      },
      "liens": [
        "groupe:49",
        "groupe:51"
      ],
      "etape": "E1"
    },
    {
      "id": "utilisateur:7",
      "type": "utilisateur",
      "nom": "Inès Mercier",
      "attributs": {
        "sam": "ines.mercier",
        "displayName": "Inès Mercier",
        "department": "Technique",
        "enabled": true,
        "ou": "Technique",
        "groupes": [
          "Technique",
          "Tous"
        ]
      },
      "liens": [
        "groupe:49",
        "groupe:51"
      ],
      "etape": "E1"
    },
    {
      "id": "utilisateur:8",
      "type": "utilisateur",
      "nom": "Julien Morel",
      "attributs": {
        "sam": "julien.morel",
        "displayName": "Julien Morel",
        "department": "Commercial",
        "enabled": true,
        "ou": "Commercial",
        "groupes": [
          "Commercial",
          "Tous"
        ]
      },
      "liens": [
        "groupe:9",
        "groupe:51"
      ],
      "etape": "E1"
    },
    {
      "id": "utilisateur:9",
      "type": "utilisateur",
      "nom": "krbtgt",
      "attributs": {
        "sam": "krbtgt",
        "enabled": false,
        "adminCount": 1,
        "groupes": [
          "Denied RODC Password Replication Group"
        ]
      },
      "liens": [
        "groupe:12"
      ],
      "etape": "E1"
    },
    {
      "id": "utilisateur:10",
      "type": "utilisateur",
      "nom": "Léa Garnier",
      "attributs": {
        "sam": "lea.garnier",
        "displayName": "Léa Garnier",
        "department": "Commercial",
        "enabled": true,
        "ou": "Commercial",
        "groupes": [
          "Commercial",
          "Tous"
        ]
      },
      "liens": [
        "groupe:9",
        "groupe:51"
      ],
      "etape": "E1"
    },
    {
      "id": "utilisateur:11",
      "type": "utilisateur",
      "nom": "Lucie Rousseau",
      "attributs": {
        "sam": "lucie.rousseau",
        "displayName": "Lucie Rousseau",
        "department": "Comptabilite",
        "enabled": true,
        "ou": "Comptabilite",
        "groupes": [
          "Comptabilite",
          "Tous"
        ]
      },
      "liens": [
        "groupe:10",
        "groupe:51"
      ],
      "etape": "E1"
    },
    {
      "id": "utilisateur:12",
      "type": "utilisateur",
      "nom": "Marie Dupont",
      "attributs": {
        "sam": "marie.dupont",
        "displayName": "Marie Dupont",
        "department": "Direction",
        "enabled": true,
        "ou": "Direction",
        "groupes": [
          "Direction",
          "Tous"
        ]
      },
      "liens": [
        "groupe:13",
        "groupe:51"
      ],
      "etape": "E1"
    },
    {
      "id": "utilisateur:13",
      "type": "utilisateur",
      "nom": "Mathieu Lambert",
      "attributs": {
        "sam": "mathieu.lambert",
        "displayName": "Mathieu Lambert",
        "department": "Technique",
        "enabled": true,
        "ou": "Technique",
        "groupes": [
          "Technique",
          "Tous"
        ]
      },
      "liens": [
        "groupe:49",
        "groupe:51"
      ],
      "etape": "E1"
    },
    {
      "id": "utilisateur:14",
      "type": "utilisateur",
      "nom": "Mehdi Benali",
      "attributs": {
        "sam": "mehdi.benali",
        "displayName": "Mehdi Benali",
        "department": "Commercial",
        "enabled": true,
        "ou": "Commercial",
        "groupes": [
          "Commercial",
          "Tous"
        ]
      },
      "liens": [
        "groupe:9",
        "groupe:51"
      ],
      "etape": "E1"
    },
    {
      "id": "utilisateur:15",
      "type": "utilisateur",
      "nom": "Nicolas Fontaine",
      "attributs": {
        "sam": "nicolas.fontaine",
        "displayName": "Nicolas Fontaine",
        "department": "Comptabilite",
        "enabled": true,
        "ou": "Comptabilite",
        "groupes": [
          "Comptabilite",
          "Tous"
        ]
      },
      "liens": [
        "groupe:10",
        "groupe:51"
      ],
      "etape": "E1"
    },
    {
      "id": "utilisateur:16",
      "type": "utilisateur",
      "nom": "Sarah Fournier",
      "attributs": {
        "sam": "sarah.fournier",
        "displayName": "Sarah Fournier",
        "department": "Technique",
        "enabled": true,
        "ou": "Technique",
        "groupes": [
          "Technique",
          "Tous"
        ]
      },
      "liens": [
        "groupe:49",
        "groupe:51"
      ],
      "etape": "E1"
    },
    {
      "id": "utilisateur:17",
      "type": "utilisateur",
      "nom": "Sophie Bernard",
      "attributs": {
        "sam": "sophie.bernard",
        "displayName": "Sophie Bernard",
        "department": "Comptabilite",
        "enabled": true,
        "ou": "Comptabilite",
        "groupes": [
          "Comptabilite",
          "Tous"
        ]
      },
      "liens": [
        "groupe:10",
        "groupe:51"
      ],
      "etape": "E1"
    },
    {
      "id": "utilisateur:18",
      "type": "utilisateur",
      "nom": "Thomas Leclerc",
      "attributs": {
        "sam": "thomas.leclerc",
        "displayName": "Thomas Leclerc",
        "department": "Direction",
        "enabled": true,
        "ou": "Direction",
        "groupes": [
          "Direction",
          "Tous"
        ]
      },
      "liens": [
        "groupe:13",
        "groupe:51"
      ],
      "etape": "E1"
    },
    {
      "id": "zone-dns:1",
      "type": "zone-dns",
      "nom": "_msdcs.pme.lan",
      "attributs": {},
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:1",
      "type": "dns",
      "nom": "@",
      "attributs": {
        "zone": "_msdcs.pme.lan",
        "type": "NS",
        "cible": "dc01.pme.lan."
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:2",
      "type": "dns",
      "nom": "@",
      "attributs": {
        "zone": "_msdcs.pme.lan",
        "type": "SOA"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:3",
      "type": "dns",
      "nom": "_kerberos._tcp.dc",
      "attributs": {
        "zone": "_msdcs.pme.lan",
        "type": "SRV",
        "cible": "dc01.pme.lan.",
        "port": 88
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:4",
      "type": "dns",
      "nom": "_kerberos._tcp.dc",
      "attributs": {
        "zone": "_msdcs.pme.lan",
        "type": "SRV",
        "cible": "dc02.pme.lan.",
        "port": 88
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:5",
      "type": "dns",
      "nom": "_kerberos._tcp.Default-First-Site-Name._sites.dc",
      "attributs": {
        "zone": "_msdcs.pme.lan",
        "type": "SRV",
        "cible": "dc01.pme.lan.",
        "port": 88
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:6",
      "type": "dns",
      "nom": "_kerberos._tcp.Default-First-Site-Name._sites.dc",
      "attributs": {
        "zone": "_msdcs.pme.lan",
        "type": "SRV",
        "cible": "dc02.pme.lan.",
        "port": 88
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:7",
      "type": "dns",
      "nom": "_ldap._tcp.dc",
      "attributs": {
        "zone": "_msdcs.pme.lan",
        "type": "SRV",
        "cible": "dc02.pme.lan.",
        "port": 389
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:8",
      "type": "dns",
      "nom": "_ldap._tcp.dc",
      "attributs": {
        "zone": "_msdcs.pme.lan",
        "type": "SRV",
        "cible": "dc01.pme.lan.",
        "port": 389
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:9",
      "type": "dns",
      "nom": "_ldap._tcp.Default-First-Site-Name._sites.dc",
      "attributs": {
        "zone": "_msdcs.pme.lan",
        "type": "SRV",
        "cible": "dc01.pme.lan.",
        "port": 389
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:10",
      "type": "dns",
      "nom": "_ldap._tcp.Default-First-Site-Name._sites.dc",
      "attributs": {
        "zone": "_msdcs.pme.lan",
        "type": "SRV",
        "cible": "dc02.pme.lan.",
        "port": 389
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:11",
      "type": "dns",
      "nom": "_ldap._tcp.Default-First-Site-Name._sites.gc",
      "attributs": {
        "zone": "_msdcs.pme.lan",
        "type": "SRV",
        "cible": "dc01.pme.lan.",
        "port": 3268
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:12",
      "type": "dns",
      "nom": "_ldap._tcp.Default-First-Site-Name._sites.gc",
      "attributs": {
        "zone": "_msdcs.pme.lan",
        "type": "SRV",
        "cible": "dc02.pme.lan.",
        "port": 3268
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:13",
      "type": "dns",
      "nom": "_ldap._tcp.e4a0bb68-b2de-4cff-9998-b64aa24296ba.domains",
      "attributs": {
        "zone": "_msdcs.pme.lan",
        "type": "SRV",
        "cible": "dc01.pme.lan.",
        "port": 389
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:14",
      "type": "dns",
      "nom": "_ldap._tcp.e4a0bb68-b2de-4cff-9998-b64aa24296ba.domains",
      "attributs": {
        "zone": "_msdcs.pme.lan",
        "type": "SRV",
        "cible": "dc02.pme.lan.",
        "port": 389
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:15",
      "type": "dns",
      "nom": "_ldap._tcp.gc",
      "attributs": {
        "zone": "_msdcs.pme.lan",
        "type": "SRV",
        "cible": "dc02.pme.lan.",
        "port": 3268
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:16",
      "type": "dns",
      "nom": "_ldap._tcp.gc",
      "attributs": {
        "zone": "_msdcs.pme.lan",
        "type": "SRV",
        "cible": "dc01.pme.lan.",
        "port": 3268
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:17",
      "type": "dns",
      "nom": "_ldap._tcp.pdc",
      "attributs": {
        "zone": "_msdcs.pme.lan",
        "type": "SRV",
        "cible": "dc01.pme.lan.",
        "port": 389
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:18",
      "type": "dns",
      "nom": "86cba3e0-7541-48ec-9cee-373d5180654e",
      "attributs": {
        "zone": "_msdcs.pme.lan",
        "type": "CNAME",
        "cible": "DC02.pme.lan."
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:19",
      "type": "dns",
      "nom": "9d644a97-66cc-4563-bea8-aa7119268e8a",
      "attributs": {
        "zone": "_msdcs.pme.lan",
        "type": "CNAME",
        "cible": "dc01.pme.lan."
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:20",
      "type": "dns",
      "nom": "gc",
      "attributs": {
        "zone": "_msdcs.pme.lan",
        "type": "A",
        "cible": "10.50.0.20"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:21",
      "type": "dns",
      "nom": "gc",
      "attributs": {
        "zone": "_msdcs.pme.lan",
        "type": "A",
        "cible": "10.50.0.10"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "zone-dns:2",
      "type": "zone-dns",
      "nom": "pme.lan",
      "attributs": {},
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:22",
      "type": "dns",
      "nom": "@",
      "attributs": {
        "zone": "pme.lan",
        "type": "A",
        "cible": "10.50.0.10"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:23",
      "type": "dns",
      "nom": "@",
      "attributs": {
        "zone": "pme.lan",
        "type": "A",
        "cible": "10.50.0.20"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:24",
      "type": "dns",
      "nom": "@",
      "attributs": {
        "zone": "pme.lan",
        "type": "NS",
        "cible": "dc01.pme.lan."
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:25",
      "type": "dns",
      "nom": "@",
      "attributs": {
        "zone": "pme.lan",
        "type": "SOA"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:26",
      "type": "dns",
      "nom": "_gc._tcp",
      "attributs": {
        "zone": "pme.lan",
        "type": "SRV",
        "cible": "dc01.pme.lan.",
        "port": 3268
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:27",
      "type": "dns",
      "nom": "_gc._tcp",
      "attributs": {
        "zone": "pme.lan",
        "type": "SRV",
        "cible": "dc02.pme.lan.",
        "port": 3268
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:28",
      "type": "dns",
      "nom": "_gc._tcp.Default-First-Site-Name._sites",
      "attributs": {
        "zone": "pme.lan",
        "type": "SRV",
        "cible": "dc02.pme.lan.",
        "port": 3268
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:29",
      "type": "dns",
      "nom": "_gc._tcp.Default-First-Site-Name._sites",
      "attributs": {
        "zone": "pme.lan",
        "type": "SRV",
        "cible": "dc01.pme.lan.",
        "port": 3268
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:30",
      "type": "dns",
      "nom": "_kerberos._tcp",
      "attributs": {
        "zone": "pme.lan",
        "type": "SRV",
        "cible": "dc01.pme.lan.",
        "port": 88
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:31",
      "type": "dns",
      "nom": "_kerberos._tcp",
      "attributs": {
        "zone": "pme.lan",
        "type": "SRV",
        "cible": "dc02.pme.lan.",
        "port": 88
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:32",
      "type": "dns",
      "nom": "_kerberos._tcp.Default-First-Site-Name._sites",
      "attributs": {
        "zone": "pme.lan",
        "type": "SRV",
        "cible": "dc01.pme.lan.",
        "port": 88
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:33",
      "type": "dns",
      "nom": "_kerberos._tcp.Default-First-Site-Name._sites",
      "attributs": {
        "zone": "pme.lan",
        "type": "SRV",
        "cible": "dc02.pme.lan.",
        "port": 88
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:34",
      "type": "dns",
      "nom": "_kerberos._udp",
      "attributs": {
        "zone": "pme.lan",
        "type": "SRV",
        "cible": "dc02.pme.lan.",
        "port": 88
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:35",
      "type": "dns",
      "nom": "_kerberos._udp",
      "attributs": {
        "zone": "pme.lan",
        "type": "SRV",
        "cible": "dc01.pme.lan.",
        "port": 88
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:36",
      "type": "dns",
      "nom": "_kpasswd._tcp",
      "attributs": {
        "zone": "pme.lan",
        "type": "SRV",
        "cible": "dc01.pme.lan.",
        "port": 464
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:37",
      "type": "dns",
      "nom": "_kpasswd._tcp",
      "attributs": {
        "zone": "pme.lan",
        "type": "SRV",
        "cible": "dc02.pme.lan.",
        "port": 464
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:38",
      "type": "dns",
      "nom": "_kpasswd._udp",
      "attributs": {
        "zone": "pme.lan",
        "type": "SRV",
        "cible": "dc02.pme.lan.",
        "port": 464
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:39",
      "type": "dns",
      "nom": "_kpasswd._udp",
      "attributs": {
        "zone": "pme.lan",
        "type": "SRV",
        "cible": "dc01.pme.lan.",
        "port": 464
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:40",
      "type": "dns",
      "nom": "_ldap._tcp",
      "attributs": {
        "zone": "pme.lan",
        "type": "SRV",
        "cible": "dc01.pme.lan.",
        "port": 389
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:41",
      "type": "dns",
      "nom": "_ldap._tcp",
      "attributs": {
        "zone": "pme.lan",
        "type": "SRV",
        "cible": "dc02.pme.lan.",
        "port": 389
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:42",
      "type": "dns",
      "nom": "_ldap._tcp.Default-First-Site-Name._sites",
      "attributs": {
        "zone": "pme.lan",
        "type": "SRV",
        "cible": "dc01.pme.lan.",
        "port": 389
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:43",
      "type": "dns",
      "nom": "_ldap._tcp.Default-First-Site-Name._sites",
      "attributs": {
        "zone": "pme.lan",
        "type": "SRV",
        "cible": "dc02.pme.lan.",
        "port": 389
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:44",
      "type": "dns",
      "nom": "_ldap._tcp.Default-First-Site-Name._sites.DomainDnsZones",
      "attributs": {
        "zone": "pme.lan",
        "type": "SRV",
        "cible": "dc02.pme.lan.",
        "port": 389
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:45",
      "type": "dns",
      "nom": "_ldap._tcp.Default-First-Site-Name._sites.DomainDnsZones",
      "attributs": {
        "zone": "pme.lan",
        "type": "SRV",
        "cible": "dc01.pme.lan.",
        "port": 389
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:46",
      "type": "dns",
      "nom": "_ldap._tcp.Default-First-Site-Name._sites.ForestDnsZones",
      "attributs": {
        "zone": "pme.lan",
        "type": "SRV",
        "cible": "dc02.pme.lan.",
        "port": 389
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:47",
      "type": "dns",
      "nom": "_ldap._tcp.Default-First-Site-Name._sites.ForestDnsZones",
      "attributs": {
        "zone": "pme.lan",
        "type": "SRV",
        "cible": "dc01.pme.lan.",
        "port": 389
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:48",
      "type": "dns",
      "nom": "_ldap._tcp.DomainDnsZones",
      "attributs": {
        "zone": "pme.lan",
        "type": "SRV",
        "cible": "dc02.pme.lan.",
        "port": 389
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:49",
      "type": "dns",
      "nom": "_ldap._tcp.DomainDnsZones",
      "attributs": {
        "zone": "pme.lan",
        "type": "SRV",
        "cible": "dc01.pme.lan.",
        "port": 389
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:50",
      "type": "dns",
      "nom": "_ldap._tcp.ForestDnsZones",
      "attributs": {
        "zone": "pme.lan",
        "type": "SRV",
        "cible": "dc02.pme.lan.",
        "port": 389
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:51",
      "type": "dns",
      "nom": "_ldap._tcp.ForestDnsZones",
      "attributs": {
        "zone": "pme.lan",
        "type": "SRV",
        "cible": "dc01.pme.lan.",
        "port": 389
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:52",
      "type": "dns",
      "nom": "_msdcs",
      "attributs": {
        "zone": "pme.lan",
        "type": "NS",
        "cible": "dc01.pme.lan."
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:53",
      "type": "dns",
      "nom": "dc01",
      "attributs": {
        "zone": "pme.lan",
        "type": "A",
        "cible": "10.50.0.10"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:54",
      "type": "dns",
      "nom": "DC02",
      "attributs": {
        "zone": "pme.lan",
        "type": "A",
        "cible": "10.50.0.20"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:55",
      "type": "dns",
      "nom": "DomainDnsZones",
      "attributs": {
        "zone": "pme.lan",
        "type": "A",
        "cible": "10.50.0.20"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:56",
      "type": "dns",
      "nom": "DomainDnsZones",
      "attributs": {
        "zone": "pme.lan",
        "type": "A",
        "cible": "10.50.0.10"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:57",
      "type": "dns",
      "nom": "ForestDnsZones",
      "attributs": {
        "zone": "pme.lan",
        "type": "A",
        "cible": "10.50.0.10"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "dns:58",
      "type": "dns",
      "nom": "ForestDnsZones",
      "attributs": {
        "zone": "pme.lan",
        "type": "A",
        "cible": "10.50.0.20"
      },
      "liens": [],
      "etape": "E1"
    },
    {
      "id": "fsmo:1",
      "type": "fsmo",
      "nom": "domainNamingMaster",
      "attributs": {
        "detenteurSource": "DC01.pme.lan"
      },
      "liens": [],
      "etape": "E3"
    },
    {
      "id": "fsmo:2",
      "type": "fsmo",
      "nom": "infrastructureMaster",
      "attributs": {
        "detenteurSource": "DC01.pme.lan"
      },
      "liens": [],
      "etape": "E3"
    },
    {
      "id": "fsmo:3",
      "type": "fsmo",
      "nom": "pdcEmulator",
      "attributs": {
        "detenteurSource": "DC01.pme.lan"
      },
      "liens": [],
      "etape": "E3"
    },
    {
      "id": "fsmo:4",
      "type": "fsmo",
      "nom": "ridMaster",
      "attributs": {
        "detenteurSource": "DC01.pme.lan"
      },
      "liens": [],
      "etape": "E3"
    },
    {
      "id": "fsmo:5",
      "type": "fsmo",
      "nom": "schemaMaster",
      "attributs": {
        "detenteurSource": "DC01.pme.lan"
      },
      "liens": [],
      "etape": "E3"
    },
    {
      "id": "gpo:1",
      "type": "gpo",
      "nom": "PME - Deny removable storage in accounting",
      "attributs": {
        "nom": "PME - Deny removable storage in accounting",
        "reglages": 2
      },
      "liens": [],
      "etape": "E4"
    },
    {
      "id": "gpo:2",
      "type": "gpo",
      "nom": "Default Domain Policy",
      "attributs": {
        "nom": "Default Domain Policy",
        "reglages": 18
      },
      "liens": [],
      "etape": "E4"
    },
    {
      "id": "gpo:3",
      "type": "gpo",
      "nom": "Default Domain Controllers Policy",
      "attributs": {
        "nom": "Default Domain Controllers Policy",
        "reglages": 29
      },
      "liens": [],
      "etape": "E4"
    },
    {
      "id": "gpo:4",
      "type": "gpo",
      "nom": "PME - Department drive P",
      "attributs": {
        "nom": "PME - Department drive P",
        "reglages": 4
      },
      "liens": [],
      "etape": "E4"
    },
    {
      "id": "gpo:5",
      "type": "gpo",
      "nom": "PME - Logon notice",
      "attributs": {
        "nom": "PME - Logon notice",
        "reglages": 3
      },
      "liens": [],
      "etape": "E4"
    },
    {
      "id": "gpo:6",
      "type": "gpo",
      "nom": "PME - Password and lockout",
      "attributs": {
        "nom": "PME - Password and lockout",
        "reglages": 5
      },
      "liens": [],
      "etape": "E4"
    },
    {
      "id": "politique:1",
      "type": "politique",
      "nom": "Mots de passe",
      "attributs": {
        "minPasswordLength": 12,
        "complexityEnabled": true,
        "passwordHistoryCount": 0,
        "minPasswordAge": "00:00:00",
        "maxPasswordAge": "42.00:00:00"
      },
      "liens": [],
      "etape": "E5"
    },
    {
      "id": "politique:2",
      "type": "politique",
      "nom": "Verrouillage",
      "attributs": {
        "lockoutThreshold": 5,
        "lockoutDuration": "00:15:00",
        "lockoutObservationWindow": "00:15:00"
      },
      "liens": [],
      "etape": "E5"
    },
    {
      "id": "politique:3",
      "type": "politique",
      "nom": "Kerberos",
      "attributs": {
        "maxclockskew": "5",
        "maxrenewage": "7",
        "maxserviceage": "600",
        "maxticketage": "10",
        "ticketvalidateclient": "true"
      },
      "liens": [],
      "etape": "E5"
    },
    {
      "id": "partage:1",
      "type": "partage",
      "nom": "Commercial",
      "attributs": {
        "nom": "Commercial",
        "fileCount": 1,
        "groupesAcl": {
          "partage": [
            "Administrators",
            "Commercial"
          ],
          "racine": [
            "Administrators",
            "Commercial"
          ],
          "refus": []
        }
      },
      "liens": [],
      "etape": "E7"
    },
    {
      "id": "partage:2",
      "type": "partage",
      "nom": "Commun",
      "attributs": {
        "nom": "Commun",
        "fileCount": 1,
        "groupesAcl": {
          "partage": [
            "Administrators",
            "Tous"
          ],
          "racine": [
            "Administrators",
            "Tous"
          ],
          "refus": []
        }
      },
      "liens": [],
      "etape": "E7"
    },
    {
      "id": "partage:3",
      "type": "partage",
      "nom": "Compta",
      "attributs": {
        "nom": "Compta",
        "fileCount": 1,
        "groupesAcl": {
          "partage": [
            "Administrators",
            "Comptabilite"
          ],
          "racine": [
            "Administrators",
            "Comptabilite"
          ],
          "refus": []
        }
      },
      "liens": [],
      "etape": "E7"
    },
    {
      "id": "partage:4",
      "type": "partage",
      "nom": "Direction",
      "attributs": {
        "nom": "Direction",
        "fileCount": 1,
        "groupesAcl": {
          "partage": [
            "Administrators",
            "Direction"
          ],
          "racine": [
            "Administrators",
            "Direction"
          ],
          "refus": []
        }
      },
      "liens": [],
      "etape": "E7"
    },
    {
      "id": "partage:5",
      "type": "partage",
      "nom": "Technique",
      "attributs": {
        "nom": "Technique",
        "fileCount": 1,
        "groupesAcl": {
          "partage": [
            "Administrators",
            "Technique"
          ],
          "racine": [
            "Administrators",
            "Technique"
          ],
          "refus": []
        }
      },
      "liens": [],
      "etape": "E7"
    }
  ],
  "etapes": [
    {
      "id": "E1",
      "titre": "État des lieux de dc02 et contrôle de la réplication avant migration",
      "agent": "construction",
      "etat": "fait",
      "controles": [
        {
          "nom": "OS de dc02",
          "ok": true
        },
        {
          "nom": "Version Samba",
          "ok": true
        },
        {
          "nom": "Réplication entrante DC02 depuis DC01",
          "ok": true
        },
        {
          "nom": "Réplication entrante DC01 depuis DC02",
          "ok": true
        },
        {
          "nom": "Intégrité de la base Samba",
          "ok": true
        },
        {
          "nom": "Niveaux fonctionnels",
          "ok": true
        },
        {
          "nom": "Détenteurs FSMO",
          "ok": true
        },
        {
          "nom": "DNS pme.lan",
          "ok": true
        },
        {
          "nom": "DNS _msdcs.pme.lan",
          "ok": true
        }
      ]
    },
    {
      "id": "E2",
      "titre": "Instantanés et sauvegardes avant le transfert FSMO",
      "agent": "retour-arriere",
      "etat": "fait",
      "controles": [
        {
          "nom": "Espace libre sur le volume du labo",
          "ok": true
        },
        {
          "nom": "DC01 en cours d’exécution",
          "ok": true
        },
        {
          "nom": "Instantané avant-fsmo",
          "ok": true
        },
        {
          "nom": "Nettoyage de la sauvegarde temporaire",
          "ok": true
        },
        {
          "nom": "Archive Samba en ligne",
          "ok": true
        },
        {
          "nom": "Réplication dc02 après redémarrage",
          "ok": true
        },
        {
          "nom": "Archive exacte dc02",
          "ok": true
        },
        {
          "nom": "Script de restauration",
          "ok": true
        }
      ]
    },
    {
      "id": "E3",
      "titre": "Transfert des 5 rôles FSMO de DC01 vers dc02",
      "agent": "migrateur",
      "etat": "fait",
      "controles": [
        {
          "nom": "Point de retour avant-fsmo",
          "ok": true
        },
        {
          "nom": "Réplication DC02 avant transfert",
          "ok": true
        },
        {
          "nom": "Réplication DC01 avant transfert",
          "ok": true
        },
        {
          "nom": "Transfert DomainDnsZonesMasterRole",
          "ok": true
        },
        {
          "nom": "Transfert ForestDnsZonesMasterRole",
          "ok": true
        },
        {
          "nom": "Rôles vus par dc02",
          "ok": true
        },
        {
          "nom": "Rôles vus par DC01",
          "ok": true
        },
        {
          "nom": "Réplication DC02 après transfert",
          "ok": true
        },
        {
          "nom": "Réplication DC01 après transfert",
          "ok": true
        },
        {
          "nom": "Ouverture de session NTLM sur dc02",
          "ok": true
        },
        {
          "nom": "Ouverture de session Kerberos sur dc02",
          "ok": true
        },
        {
          "nom": "Détail FSMO (samba-tool fsmo show)",
          "ok": true
        }
      ]
    },
    {
      "id": "E4",
      "titre": "Copie des fichiers SYSVOL des 6 GPO vers dc02 et contrôle",
      "agent": "migrateur",
      "etat": "fait",
      "controles": [
        {
          "nom": "Empreintes SYSVOL relues sur DC01",
          "ok": true
        },
        {
          "nom": "Copie du SYSVOL de DC01 (lecture seule)",
          "ok": true
        },
        {
          "nom": "Empreintes copie = DC01 (avant installation)",
          "ok": true
        },
        {
          "nom": "Installation dans le SYSVOL de dc02",
          "ok": true
        },
        {
          "nom": "Empreintes SYSVOL dc02 = DC01",
          "ok": true
        },
        {
          "nom": "Droits SYSVOL (ntacl sysvolreset)",
          "ok": true
        },
        {
          "nom": "Contrôle des droits (ntacl sysvolcheck)",
          "ok": true
        },
        {
          "nom": "samba-tool gpo listall",
          "ok": true
        }
      ]
    },
    {
      "id": "E5",
      "titre": "Politique de mots de passe, de verrouillage et Kerberos dans Samba",
      "agent": "migrateur",
      "etat": "fait",
      "controles": [
        {
          "nom": "Réglage des mots de passe",
          "ok": true
        },
        {
          "nom": "Mots de passe et verrouillage = inventaire",
          "ok": true
        },
        {
          "nom": "Durées Kerberos écrites dans smb.conf",
          "ok": true
        },
        {
          "nom": "Durées Kerberos (ticket 10 h, service 10 h, renouvellement 7 j)",
          "ok": true
        },
        {
          "nom": "Réplication après E5",
          "ok": true
        },
        {
          "nom": "Extensions GPO non bloquées (Blocked = false)",
          "ok": true
        }
      ]
    },
    {
      "id": "E6",
      "titre": "Créer le conteneur fichiers et le joindre au domaine",
      "agent": "construction",
      "etat": "fait",
      "controles": [
        {
          "nom": "Réplication DC02",
          "ok": true
        },
        {
          "nom": "Conteneur fichiers",
          "ok": true
        },
        {
          "nom": "Disponibilité de l’IP",
          "ok": true
        },
        {
          "nom": "IP de fichiers avant la jonction",
          "ok": true
        },
        {
          "nom": "Enregistrement DNS",
          "ok": true
        },
        {
          "nom": "Résolution DNS",
          "ok": true
        },
        {
          "nom": "Compte machine FICHIERS",
          "ok": true
        },
        {
          "nom": "Relation d’approbation",
          "ok": true
        },
        {
          "nom": "Groupes du domaine",
          "ok": true
        },
        {
          "nom": "Membres de Direction",
          "ok": true
        },
        {
          "nom": "IP unique de fichiers",
          "ok": true
        },
        {
          "nom": "Plafond mémoire de fichiers",
          "ok": true
        }
      ]
    },
    {
      "id": "E7",
      "titre": "Recréer les 5 partages avec ACL par groupe et masquage des dossiers, et copier les données",
      "agent": "migrateur",
      "etat": "fait",
      "controles": [
        {
          "nom": "Conteneur E6 en service",
          "ok": true
        },
        {
          "nom": "Relation d’approbation",
          "ok": true
        },
        {
          "nom": "IP unique de fichiers",
          "ok": true
        },
        {
          "nom": "SHA-256 de la copie de DC01",
          "ok": true
        },
        {
          "nom": "ACL de partage Commercial",
          "ok": true
        },
        {
          "nom": "ACL de partage Commun",
          "ok": true
        },
        {
          "nom": "ACL de partage Compta",
          "ok": true
        },
        {
          "nom": "ACL de partage Direction",
          "ok": true
        },
        {
          "nom": "ACL de partage Technique",
          "ok": true
        },
        {
          "nom": "DACL NTFS Commercial = DC01",
          "ok": true
        },
        {
          "nom": "DACL NTFS Commun = DC01",
          "ok": true
        },
        {
          "nom": "DACL NTFS Compta = DC01",
          "ok": true
        },
        {
          "nom": "DACL NTFS Direction = DC01",
          "ok": true
        },
        {
          "nom": "DACL NTFS Technique = DC01",
          "ok": true
        },
        {
          "nom": "SHA-256 sur fichiers",
          "ok": true
        },
        {
          "nom": "Partages visibles pour administrator",
          "ok": true
        },
        {
          "nom": "Partages visibles pour julien.morel",
          "ok": true
        },
        {
          "nom": "Commercial accessible à julien.morel",
          "ok": true
        },
        {
          "nom": "Compta interdit à julien.morel",
          "ok": true
        }
      ]
    },
    {
      "id": "E8",
      "titre": "Modèles de montage automatique Linux pour les lecteurs P:",
      "agent": "migrateur",
      "etat": "fait",
      "controles": [
        {
          "nom": "Lecteurs P: et filtres de groupe",
          "ok": true
        },
        {
          "nom": "Conteneur poste-test",
          "ok": true
        },
        {
          "nom": "Disponibilité de l’IP",
          "ok": true
        },
        {
          "nom": "IP unique de poste-test",
          "ok": true
        },
        {
          "nom": "Plafond mémoire de poste-test",
          "ok": true
        },
        {
          "nom": "Syntaxe de pam_mount.conf.xml",
          "ok": true
        },
        {
          "nom": "Résolution DNS de fichiers depuis poste-test",
          "ok": true
        },
        {
          "nom": "Ticket Kerberos de camille.petit",
          "ok": true
        },
        {
          "nom": "camille.petit → Commercial",
          "ok": true
        },
        {
          "nom": "camille.petit → Compta",
          "ok": true
        },
        {
          "nom": "camille.petit → Commun",
          "ok": true
        },
        {
          "nom": "Destruction du cache Kerberos de camille.petit",
          "ok": true
        },
        {
          "nom": "Ticket Kerberos de antoine.dubois",
          "ok": true
        },
        {
          "nom": "antoine.dubois → Compta",
          "ok": true
        },
        {
          "nom": "antoine.dubois → Direction",
          "ok": true
        },
        {
          "nom": "antoine.dubois → Commun",
          "ok": true
        },
        {
          "nom": "Destruction du cache Kerberos de antoine.dubois",
          "ok": true
        },
        {
          "nom": "Ticket Kerberos de claire.martin",
          "ok": true
        },
        {
          "nom": "claire.martin → Direction",
          "ok": true
        },
        {
          "nom": "claire.martin → Technique",
          "ok": true
        },
        {
          "nom": "claire.martin → Commun",
          "ok": true
        },
        {
          "nom": "Destruction du cache Kerberos de claire.martin",
          "ok": true
        },
        {
          "nom": "Ticket Kerberos de hugo.leroy",
          "ok": true
        },
        {
          "nom": "hugo.leroy → Technique",
          "ok": true
        },
        {
          "nom": "hugo.leroy → Commercial",
          "ok": true
        },
        {
          "nom": "hugo.leroy → Commun",
          "ok": true
        },
        {
          "nom": "Destruction du cache Kerberos de hugo.leroy",
          "ok": true
        }
      ]
    },
    {
      "id": "E9",
      "titre": "Revue des comptes à privilèges et des comptes spéciaux",
      "agent": "securite",
      "etat": "fait",
      "controles": [
        {
          "nom": "Comptes nominatifs",
          "ok": true
        },
        {
          "nom": "Membres autorisés des groupes d’administration",
          "ok": true
        },
        {
          "nom": "État de Administrator",
          "ok": true
        },
        {
          "nom": "État de Guest",
          "ok": true
        },
        {
          "nom": "État de krbtgt",
          "ok": true
        },
        {
          "nom": "Revue adminCount = 1",
          "ok": true
        }
      ]
    },
    {
      "id": "E10",
      "titre": "Comparer les protections Windows par défaut avec la configuration Samba",
      "agent": "securite",
      "etat": "fait",
      "controles": [
        {
          "nom": "Correspondance des GPO par défaut",
          "ok": true
        },
        {
          "nom": "Configuration Samba",
          "ok": true
        },
        {
          "nom": "Paramètre lanman auth",
          "ok": true
        },
        {
          "nom": "Paramètre ntlm auth",
          "ok": true
        },
        {
          "nom": "Paramètre server signing",
          "ok": true
        },
        {
          "nom": "Paramètre server schannel",
          "ok": true
        },
        {
          "nom": "Paramètre ldap server require strong auth",
          "ok": true
        },
        {
          "nom": "Signature SMB exigée sur NETLOGON",
          "ok": true
        },
        {
          "nom": "Liaison LDAP simple sans TLS refusée",
          "ok": true
        },
        {
          "nom": "Politique de mots de passe du domaine",
          "ok": true
        },
        {
          "nom": "Réplication depuis DC01 après E10",
          "ok": true
        }
      ]
    },
    {
      "id": "E11",
      "titre": "Tests complets avec DC01 encore allumé",
      "agent": "testeur",
      "etat": "fait",
      "controles": [
        {
          "nom": "Lecteurs P: et filtres de groupe",
          "ok": true
        },
        {
          "nom": "Rôles FSMO sur dc02",
          "ok": true
        },
        {
          "nom": "Réplication entrante sur dc02",
          "ok": true
        },
        {
          "nom": "GPO de l’inventaire et dossiers SYSVOL",
          "ok": true
        },
        {
          "nom": "Confiance du compte machine fichiers",
          "ok": true
        },
        {
          "nom": "Conteneur poste-test",
          "ok": true
        },
        {
          "nom": "Contrôle 7",
          "ok": true
        },
        {
          "nom": "Inventaire DNS dc02 pme.lan",
          "ok": true
        },
        {
          "nom": "Résolution DNS depuis poste-test pme.lan",
          "ok": true
        },
        {
          "nom": "DNS DC01 = dc02 pme.lan",
          "ok": true
        },
        {
          "nom": "Inventaire DNS dc02 _msdcs.pme.lan",
          "ok": true
        },
        {
          "nom": "Résolution DNS depuis poste-test _msdcs.pme.lan",
          "ok": true
        },
        {
          "nom": "DNS DC01 = dc02 _msdcs.pme.lan",
          "ok": true
        },
        {
          "nom": "Création de test-e11-commercial",
          "ok": true
        },
        {
          "nom": "Ticket Kerberos de test-e11-commercial",
          "ok": true
        },
        {
          "nom": "test-e11-commercial → Commercial",
          "ok": true
        },
        {
          "nom": "test-e11-commercial → Compta",
          "ok": true
        },
        {
          "nom": "test-e11-commercial → Direction",
          "ok": true
        },
        {
          "nom": "test-e11-commercial → Technique",
          "ok": true
        },
        {
          "nom": "test-e11-commercial → Commun",
          "ok": true
        },
        {
          "nom": "Partages visibles pour test-e11-commercial",
          "ok": true
        },
        {
          "nom": "Destruction du cache Kerberos de test-e11-commercial",
          "ok": true
        },
        {
          "nom": "Création de test-e11-compta",
          "ok": true
        },
        {
          "nom": "Ticket Kerberos de test-e11-compta",
          "ok": true
        },
        {
          "nom": "test-e11-compta → Commercial",
          "ok": true
        },
        {
          "nom": "test-e11-compta → Compta",
          "ok": true
        },
        {
          "nom": "test-e11-compta → Direction",
          "ok": true
        },
        {
          "nom": "test-e11-compta → Technique",
          "ok": true
        },
        {
          "nom": "test-e11-compta → Commun",
          "ok": true
        },
        {
          "nom": "Partages visibles pour test-e11-compta",
          "ok": true
        },
        {
          "nom": "Destruction du cache Kerberos de test-e11-compta",
          "ok": true
        },
        {
          "nom": "Création de test-e11-direction",
          "ok": true
        },
        {
          "nom": "Ticket Kerberos de test-e11-direction",
          "ok": true
        },
        {
          "nom": "test-e11-direction → Commercial",
          "ok": true
        },
        {
          "nom": "test-e11-direction → Compta",
          "ok": true
        },
        {
          "nom": "test-e11-direction → Direction",
          "ok": true
        },
        {
          "nom": "test-e11-direction → Technique",
          "ok": true
        },
        {
          "nom": "test-e11-direction → Commun",
          "ok": true
        },
        {
          "nom": "Partages visibles pour test-e11-direction",
          "ok": true
        },
        {
          "nom": "Destruction du cache Kerberos de test-e11-direction",
          "ok": true
        },
        {
          "nom": "Création de test-e11-technique",
          "ok": true
        },
        {
          "nom": "Ticket Kerberos de test-e11-technique",
          "ok": true
        },
        {
          "nom": "test-e11-technique → Commercial",
          "ok": true
        },
        {
          "nom": "test-e11-technique → Compta",
          "ok": true
        },
        {
          "nom": "test-e11-technique → Direction",
          "ok": true
        },
        {
          "nom": "test-e11-technique → Technique",
          "ok": true
        },
        {
          "nom": "test-e11-technique → Commun",
          "ok": true
        },
        {
          "nom": "Partages visibles pour test-e11-technique",
          "ok": true
        },
        {
          "nom": "Destruction du cache Kerberos de test-e11-technique",
          "ok": true
        },
        {
          "nom": "Suppression de test-e11-commercial",
          "ok": true
        },
        {
          "nom": "Suppression de test-e11-compta",
          "ok": true
        },
        {
          "nom": "Suppression de test-e11-direction",
          "ok": true
        },
        {
          "nom": "Suppression de test-e11-technique",
          "ok": true
        },
        {
          "nom": "Absence des comptes de test supprimés",
          "ok": true
        }
      ]
    },
    {
      "id": "E12",
      "titre": "Instantané final avant l'arrêt puis le retrait de DC01",
      "agent": "retour-arriere",
      "etat": "fait",
      "controles": [
        {
          "nom": "Espace libre sur le volume du labo",
          "ok": true
        },
        {
          "nom": "DC01 en cours d’exécution",
          "ok": true
        },
        {
          "nom": "Conteneur dc02 en service",
          "ok": true
        },
        {
          "nom": "Conteneur fichiers en service",
          "ok": true
        },
        {
          "nom": "Identifiants Samba",
          "ok": true
        },
        {
          "nom": "Disponibilité du nom d’instantané",
          "ok": true
        },
        {
          "nom": "Instantané avant-arret",
          "ok": true
        },
        {
          "nom": "Nettoyage de la sauvegarde temporaire",
          "ok": true
        },
        {
          "nom": "Archive Samba en ligne",
          "ok": true
        },
        {
          "nom": "Réplication dc02 après redémarrage",
          "ok": true
        },
        {
          "nom": "Archive exacte dc02",
          "ok": true
        },
        {
          "nom": "Redémarrage de fichiers",
          "ok": true
        },
        {
          "nom": "Archive exacte fichiers",
          "ok": true
        },
        {
          "nom": "Relation d’approbation fichiers",
          "ok": true
        },
        {
          "nom": "Image fichiers consignée",
          "ok": true
        },
        {
          "nom": "Restauration testée à sec",
          "ok": true
        }
      ]
    },
    {
      "id": "E13",
      "titre": "Arrêt d'essai de DC01",
      "agent": "migrateur",
      "etat": "fait",
      "controles": [
        {
          "nom": "Feu vert signé pour E13",
          "ok": true
        },
        {
          "nom": "Instantané avant-arret",
          "ok": true
        },
        {
          "nom": "DC01 en cours d’exécution",
          "ok": true
        },
        {
          "nom": "Conteneur dc02 en service",
          "ok": true
        },
        {
          "nom": "Conteneur fichiers en service",
          "ok": true
        },
        {
          "nom": "Conteneur poste-test en service",
          "ok": true
        },
        {
          "nom": "Rôles FSMO sur dc02",
          "ok": true
        },
        {
          "nom": "Réplication entrante sur dc02",
          "ok": true
        },
        {
          "nom": "dc02 indépendant du DNS de DC01",
          "ok": true
        },
        {
          "nom": "Comptes temporaires disponibles",
          "ok": true
        },
        {
          "nom": "Arrêt progressif de DC01",
          "ok": true
        },
        {
          "nom": "Création de test-e11-commercial",
          "ok": true
        },
        {
          "nom": "Création de test-e11-compta",
          "ok": true
        },
        {
          "nom": "Création de test-e11-direction",
          "ok": true
        },
        {
          "nom": "Création de test-e11-technique",
          "ok": true
        },
        {
          "nom": "Tour 1 DC01 éteint",
          "ok": true
        },
        {
          "nom": "Tour 1 DNS dc02.pme.lan A",
          "ok": true
        },
        {
          "nom": "Tour 1 DNS fichiers.pme.lan A",
          "ok": true
        },
        {
          "nom": "Tour 1 DNS _ldap._tcp.pme.lan SRV",
          "ok": true
        },
        {
          "nom": "Tour 1 DNS _kerberos._tcp.pme.lan SRV",
          "ok": true
        },
        {
          "nom": "Tour 1 LDAP sur dc02",
          "ok": true
        },
        {
          "nom": "Tour 1 Confiance du compte machine fichiers",
          "ok": true
        },
        {
          "nom": "Tour 1 État de la réplication (observation)",
          "ok": true
        },
        {
          "nom": "Tour 1 Ticket Kerberos de test-e11-commercial",
          "ok": true
        },
        {
          "nom": "Tour 1 test-e11-commercial → Commercial",
          "ok": true
        },
        {
          "nom": "Tour 1 test-e11-commercial → Commun",
          "ok": true
        },
        {
          "nom": "Tour 1 test-e11-commercial → Compta",
          "ok": true
        },
        {
          "nom": "Tour 1 Partages visibles pour test-e11-commercial",
          "ok": true
        },
        {
          "nom": "Tour 1 Destruction du cache Kerberos de test-e11-commercial",
          "ok": true
        },
        {
          "nom": "Tour 1 Ticket Kerberos de test-e11-compta",
          "ok": true
        },
        {
          "nom": "Tour 1 test-e11-compta → Compta",
          "ok": true
        },
        {
          "nom": "Tour 1 test-e11-compta → Commun",
          "ok": true
        },
        {
          "nom": "Tour 1 test-e11-compta → Direction",
          "ok": true
        },
        {
          "nom": "Tour 1 Partages visibles pour test-e11-compta",
          "ok": true
        },
        {
          "nom": "Tour 1 Destruction du cache Kerberos de test-e11-compta",
          "ok": true
        },
        {
          "nom": "Tour 1 Ticket Kerberos de test-e11-direction",
          "ok": true
        },
        {
          "nom": "Tour 1 test-e11-direction → Direction",
          "ok": true
        },
        {
          "nom": "Tour 1 test-e11-direction → Commun",
          "ok": true
        },
        {
          "nom": "Tour 1 test-e11-direction → Technique",
          "ok": true
        },
        {
          "nom": "Tour 1 Partages visibles pour test-e11-direction",
          "ok": true
        },
        {
          "nom": "Tour 1 Destruction du cache Kerberos de test-e11-direction",
          "ok": true
        },
        {
          "nom": "Tour 1 Ticket Kerberos de test-e11-technique",
          "ok": true
        },
        {
          "nom": "Tour 1 test-e11-technique → Technique",
          "ok": true
        },
        {
          "nom": "Tour 1 test-e11-technique → Commun",
          "ok": true
        },
        {
          "nom": "Tour 1 test-e11-technique → Commercial",
          "ok": true
        },
        {
          "nom": "Tour 1 Partages visibles pour test-e11-technique",
          "ok": true
        },
        {
          "nom": "Tour 1 Destruction du cache Kerberos de test-e11-technique",
          "ok": true
        },
        {
          "nom": "Tour 2 DC01 éteint",
          "ok": true
        },
        {
          "nom": "Tour 2 DNS dc02.pme.lan A",
          "ok": true
        },
        {
          "nom": "Tour 2 DNS fichiers.pme.lan A",
          "ok": true
        },
        {
          "nom": "Tour 2 DNS _ldap._tcp.pme.lan SRV",
          "ok": true
        },
        {
          "nom": "Tour 2 DNS _kerberos._tcp.pme.lan SRV",
          "ok": true
        },
        {
          "nom": "Tour 2 LDAP sur dc02",
          "ok": true
        },
        {
          "nom": "Tour 2 Confiance du compte machine fichiers",
          "ok": true
        },
        {
          "nom": "Tour 2 État de la réplication (observation)",
          "ok": true
        },
        {
          "nom": "Tour 2 Ticket Kerberos de test-e11-commercial",
          "ok": true
        },
        {
          "nom": "Tour 2 test-e11-commercial → Commercial",
          "ok": true
        },
        {
          "nom": "Tour 2 test-e11-commercial → Commun",
          "ok": true
        },
        {
          "nom": "Tour 2 test-e11-commercial → Compta",
          "ok": true
        },
        {
          "nom": "Tour 2 Partages visibles pour test-e11-commercial",
          "ok": true
        },
        {
          "nom": "Tour 2 Destruction du cache Kerberos de test-e11-commercial",
          "ok": true
        },
        {
          "nom": "Tour 2 Ticket Kerberos de test-e11-compta",
          "ok": true
        },
        {
          "nom": "Tour 2 test-e11-compta → Compta",
          "ok": true
        },
        {
          "nom": "Tour 2 test-e11-compta → Commun",
          "ok": true
        },
        {
          "nom": "Tour 2 test-e11-compta → Direction",
          "ok": true
        },
        {
          "nom": "Tour 2 Partages visibles pour test-e11-compta",
          "ok": true
        },
        {
          "nom": "Tour 2 Destruction du cache Kerberos de test-e11-compta",
          "ok": true
        },
        {
          "nom": "Tour 2 Ticket Kerberos de test-e11-direction",
          "ok": true
        },
        {
          "nom": "Tour 2 test-e11-direction → Direction",
          "ok": true
        },
        {
          "nom": "Tour 2 test-e11-direction → Commun",
          "ok": true
        },
        {
          "nom": "Tour 2 test-e11-direction → Technique",
          "ok": true
        },
        {
          "nom": "Tour 2 Partages visibles pour test-e11-direction",
          "ok": true
        },
        {
          "nom": "Tour 2 Destruction du cache Kerberos de test-e11-direction",
          "ok": true
        },
        {
          "nom": "Tour 2 Ticket Kerberos de test-e11-technique",
          "ok": true
        },
        {
          "nom": "Tour 2 test-e11-technique → Technique",
          "ok": true
        },
        {
          "nom": "Tour 2 test-e11-technique → Commun",
          "ok": true
        },
        {
          "nom": "Tour 2 test-e11-technique → Commercial",
          "ok": true
        },
        {
          "nom": "Tour 2 Partages visibles pour test-e11-technique",
          "ok": true
        },
        {
          "nom": "Tour 2 Destruction du cache Kerberos de test-e11-technique",
          "ok": true
        },
        {
          "nom": "Tour 3 DC01 éteint",
          "ok": true
        },
        {
          "nom": "Tour 3 DNS dc02.pme.lan A",
          "ok": true
        },
        {
          "nom": "Tour 3 DNS fichiers.pme.lan A",
          "ok": true
        },
        {
          "nom": "Tour 3 DNS _ldap._tcp.pme.lan SRV",
          "ok": true
        },
        {
          "nom": "Tour 3 DNS _kerberos._tcp.pme.lan SRV",
          "ok": true
        },
        {
          "nom": "Tour 3 LDAP sur dc02",
          "ok": true
        },
        {
          "nom": "Tour 3 Confiance du compte machine fichiers",
          "ok": true
        },
        {
          "nom": "Tour 3 État de la réplication (observation)",
          "ok": true
        },
        {
          "nom": "Tour 3 Ticket Kerberos de test-e11-commercial",
          "ok": true
        },
        {
          "nom": "Tour 3 test-e11-commercial → Commercial",
          "ok": true
        },
        {
          "nom": "Tour 3 test-e11-commercial → Commun",
          "ok": true
        },
        {
          "nom": "Tour 3 test-e11-commercial → Compta",
          "ok": true
        },
        {
          "nom": "Tour 3 Partages visibles pour test-e11-commercial",
          "ok": true
        },
        {
          "nom": "Tour 3 Destruction du cache Kerberos de test-e11-commercial",
          "ok": true
        },
        {
          "nom": "Tour 3 Ticket Kerberos de test-e11-compta",
          "ok": true
        },
        {
          "nom": "Tour 3 test-e11-compta → Compta",
          "ok": true
        },
        {
          "nom": "Tour 3 test-e11-compta → Commun",
          "ok": true
        },
        {
          "nom": "Tour 3 test-e11-compta → Direction",
          "ok": true
        },
        {
          "nom": "Tour 3 Partages visibles pour test-e11-compta",
          "ok": true
        },
        {
          "nom": "Tour 3 Destruction du cache Kerberos de test-e11-compta",
          "ok": true
        },
        {
          "nom": "Tour 3 Ticket Kerberos de test-e11-direction",
          "ok": true
        },
        {
          "nom": "Tour 3 test-e11-direction → Direction",
          "ok": true
        },
        {
          "nom": "Tour 3 test-e11-direction → Commun",
          "ok": true
        },
        {
          "nom": "Tour 3 test-e11-direction → Technique",
          "ok": true
        },
        {
          "nom": "Tour 3 Partages visibles pour test-e11-direction",
          "ok": true
        },
        {
          "nom": "Tour 3 Destruction du cache Kerberos de test-e11-direction",
          "ok": true
        },
        {
          "nom": "Tour 3 Ticket Kerberos de test-e11-technique",
          "ok": true
        },
        {
          "nom": "Tour 3 test-e11-technique → Technique",
          "ok": true
        },
        {
          "nom": "Tour 3 test-e11-technique → Commun",
          "ok": true
        },
        {
          "nom": "Tour 3 test-e11-technique → Commercial",
          "ok": true
        },
        {
          "nom": "Tour 3 Partages visibles pour test-e11-technique",
          "ok": true
        },
        {
          "nom": "Tour 3 Destruction du cache Kerberos de test-e11-technique",
          "ok": true
        },
        {
          "nom": "Tour 4 DC01 éteint",
          "ok": true
        },
        {
          "nom": "Tour 4 DNS dc02.pme.lan A",
          "ok": true
        },
        {
          "nom": "Tour 4 DNS fichiers.pme.lan A",
          "ok": true
        },
        {
          "nom": "Tour 4 DNS _ldap._tcp.pme.lan SRV",
          "ok": true
        },
        {
          "nom": "Tour 4 DNS _kerberos._tcp.pme.lan SRV",
          "ok": true
        },
        {
          "nom": "Tour 4 LDAP sur dc02",
          "ok": true
        },
        {
          "nom": "Tour 4 Confiance du compte machine fichiers",
          "ok": true
        },
        {
          "nom": "Tour 4 État de la réplication (observation)",
          "ok": true
        },
        {
          "nom": "Tour 4 Ticket Kerberos de test-e11-commercial",
          "ok": true
        },
        {
          "nom": "Tour 4 test-e11-commercial → Commercial",
          "ok": true
        },
        {
          "nom": "Tour 4 test-e11-commercial → Commun",
          "ok": true
        },
        {
          "nom": "Tour 4 test-e11-commercial → Compta",
          "ok": true
        },
        {
          "nom": "Tour 4 Partages visibles pour test-e11-commercial",
          "ok": true
        },
        {
          "nom": "Tour 4 Destruction du cache Kerberos de test-e11-commercial",
          "ok": true
        },
        {
          "nom": "Tour 4 Ticket Kerberos de test-e11-compta",
          "ok": true
        },
        {
          "nom": "Tour 4 test-e11-compta → Compta",
          "ok": true
        },
        {
          "nom": "Tour 4 test-e11-compta → Commun",
          "ok": true
        },
        {
          "nom": "Tour 4 test-e11-compta → Direction",
          "ok": true
        },
        {
          "nom": "Tour 4 Partages visibles pour test-e11-compta",
          "ok": true
        },
        {
          "nom": "Tour 4 Destruction du cache Kerberos de test-e11-compta",
          "ok": true
        },
        {
          "nom": "Tour 4 Ticket Kerberos de test-e11-direction",
          "ok": true
        },
        {
          "nom": "Tour 4 test-e11-direction → Direction",
          "ok": true
        },
        {
          "nom": "Tour 4 test-e11-direction → Commun",
          "ok": true
        },
        {
          "nom": "Tour 4 test-e11-direction → Technique",
          "ok": true
        },
        {
          "nom": "Tour 4 Partages visibles pour test-e11-direction",
          "ok": true
        },
        {
          "nom": "Tour 4 Destruction du cache Kerberos de test-e11-direction",
          "ok": true
        },
        {
          "nom": "Tour 4 Ticket Kerberos de test-e11-technique",
          "ok": true
        },
        {
          "nom": "Tour 4 test-e11-technique → Technique",
          "ok": true
        },
        {
          "nom": "Tour 4 test-e11-technique → Commun",
          "ok": true
        },
        {
          "nom": "Tour 4 test-e11-technique → Commercial",
          "ok": true
        },
        {
          "nom": "Tour 4 Partages visibles pour test-e11-technique",
          "ok": true
        },
        {
          "nom": "Tour 4 Destruction du cache Kerberos de test-e11-technique",
          "ok": true
        },
        {
          "nom": "Tour 5 DC01 éteint",
          "ok": true
        },
        {
          "nom": "Tour 5 DNS dc02.pme.lan A",
          "ok": true
        },
        {
          "nom": "Tour 5 DNS fichiers.pme.lan A",
          "ok": true
        },
        {
          "nom": "Tour 5 DNS _ldap._tcp.pme.lan SRV",
          "ok": true
        },
        {
          "nom": "Tour 5 DNS _kerberos._tcp.pme.lan SRV",
          "ok": true
        },
        {
          "nom": "Tour 5 LDAP sur dc02",
          "ok": true
        },
        {
          "nom": "Tour 5 Confiance du compte machine fichiers",
          "ok": true
        },
        {
          "nom": "Tour 5 État de la réplication (observation)",
          "ok": true
        },
        {
          "nom": "Tour 5 Ticket Kerberos de test-e11-commercial",
          "ok": true
        },
        {
          "nom": "Tour 5 test-e11-commercial → Commercial",
          "ok": true
        },
        {
          "nom": "Tour 5 test-e11-commercial → Commun",
          "ok": true
        },
        {
          "nom": "Tour 5 test-e11-commercial → Compta",
          "ok": true
        },
        {
          "nom": "Tour 5 Partages visibles pour test-e11-commercial",
          "ok": true
        },
        {
          "nom": "Tour 5 Destruction du cache Kerberos de test-e11-commercial",
          "ok": true
        },
        {
          "nom": "Tour 5 Ticket Kerberos de test-e11-compta",
          "ok": true
        },
        {
          "nom": "Tour 5 test-e11-compta → Compta",
          "ok": true
        },
        {
          "nom": "Tour 5 test-e11-compta → Commun",
          "ok": true
        },
        {
          "nom": "Tour 5 test-e11-compta → Direction",
          "ok": true
        },
        {
          "nom": "Tour 5 Partages visibles pour test-e11-compta",
          "ok": true
        },
        {
          "nom": "Tour 5 Destruction du cache Kerberos de test-e11-compta",
          "ok": true
        },
        {
          "nom": "Tour 5 Ticket Kerberos de test-e11-direction",
          "ok": true
        },
        {
          "nom": "Tour 5 test-e11-direction → Direction",
          "ok": true
        },
        {
          "nom": "Tour 5 test-e11-direction → Commun",
          "ok": true
        },
        {
          "nom": "Tour 5 test-e11-direction → Technique",
          "ok": true
        },
        {
          "nom": "Tour 5 Partages visibles pour test-e11-direction",
          "ok": true
        },
        {
          "nom": "Tour 5 Destruction du cache Kerberos de test-e11-direction",
          "ok": true
        },
        {
          "nom": "Tour 5 Ticket Kerberos de test-e11-technique",
          "ok": true
        },
        {
          "nom": "Tour 5 test-e11-technique → Technique",
          "ok": true
        },
        {
          "nom": "Tour 5 test-e11-technique → Commun",
          "ok": true
        },
        {
          "nom": "Tour 5 test-e11-technique → Commercial",
          "ok": true
        },
        {
          "nom": "Tour 5 Partages visibles pour test-e11-technique",
          "ok": true
        },
        {
          "nom": "Tour 5 Destruction du cache Kerberos de test-e11-technique",
          "ok": true
        },
        {
          "nom": "Tour 6 DC01 éteint",
          "ok": true
        },
        {
          "nom": "Tour 6 DNS dc02.pme.lan A",
          "ok": true
        },
        {
          "nom": "Tour 6 DNS fichiers.pme.lan A",
          "ok": true
        },
        {
          "nom": "Tour 6 DNS _ldap._tcp.pme.lan SRV",
          "ok": true
        },
        {
          "nom": "Tour 6 DNS _kerberos._tcp.pme.lan SRV",
          "ok": true
        },
        {
          "nom": "Tour 6 LDAP sur dc02",
          "ok": true
        },
        {
          "nom": "Tour 6 Confiance du compte machine fichiers",
          "ok": true
        },
        {
          "nom": "Tour 6 État de la réplication (observation)",
          "ok": true
        },
        {
          "nom": "Tour 6 Ticket Kerberos de test-e11-commercial",
          "ok": true
        },
        {
          "nom": "Tour 6 test-e11-commercial → Commercial",
          "ok": true
        },
        {
          "nom": "Tour 6 test-e11-commercial → Commun",
          "ok": true
        },
        {
          "nom": "Tour 6 test-e11-commercial → Compta",
          "ok": true
        },
        {
          "nom": "Tour 6 Partages visibles pour test-e11-commercial",
          "ok": true
        },
        {
          "nom": "Tour 6 Destruction du cache Kerberos de test-e11-commercial",
          "ok": true
        },
        {
          "nom": "Tour 6 Ticket Kerberos de test-e11-compta",
          "ok": true
        },
        {
          "nom": "Tour 6 test-e11-compta → Compta",
          "ok": true
        },
        {
          "nom": "Tour 6 test-e11-compta → Commun",
          "ok": true
        },
        {
          "nom": "Tour 6 test-e11-compta → Direction",
          "ok": true
        },
        {
          "nom": "Tour 6 Partages visibles pour test-e11-compta",
          "ok": true
        },
        {
          "nom": "Tour 6 Destruction du cache Kerberos de test-e11-compta",
          "ok": true
        },
        {
          "nom": "Tour 6 Ticket Kerberos de test-e11-direction",
          "ok": true
        },
        {
          "nom": "Tour 6 test-e11-direction → Direction",
          "ok": true
        },
        {
          "nom": "Tour 6 test-e11-direction → Commun",
          "ok": true
        },
        {
          "nom": "Tour 6 test-e11-direction → Technique",
          "ok": true
        },
        {
          "nom": "Tour 6 Partages visibles pour test-e11-direction",
          "ok": true
        },
        {
          "nom": "Tour 6 Destruction du cache Kerberos de test-e11-direction",
          "ok": true
        },
        {
          "nom": "Tour 6 Ticket Kerberos de test-e11-technique",
          "ok": true
        },
        {
          "nom": "Tour 6 test-e11-technique → Technique",
          "ok": true
        },
        {
          "nom": "Tour 6 test-e11-technique → Commun",
          "ok": true
        },
        {
          "nom": "Tour 6 test-e11-technique → Commercial",
          "ok": true
        },
        {
          "nom": "Tour 6 Partages visibles pour test-e11-technique",
          "ok": true
        },
        {
          "nom": "Tour 6 Destruction du cache Kerberos de test-e11-technique",
          "ok": true
        },
        {
          "nom": "Tour 7 DC01 éteint",
          "ok": true
        },
        {
          "nom": "Tour 7 DNS dc02.pme.lan A",
          "ok": true
        },
        {
          "nom": "Tour 7 DNS fichiers.pme.lan A",
          "ok": true
        },
        {
          "nom": "Tour 7 DNS _ldap._tcp.pme.lan SRV",
          "ok": true
        },
        {
          "nom": "Tour 7 DNS _kerberos._tcp.pme.lan SRV",
          "ok": true
        },
        {
          "nom": "Tour 7 LDAP sur dc02",
          "ok": true
        },
        {
          "nom": "Tour 7 Confiance du compte machine fichiers",
          "ok": true
        },
        {
          "nom": "Tour 7 État de la réplication (observation)",
          "ok": true
        },
        {
          "nom": "Tour 7 Ticket Kerberos de test-e11-commercial",
          "ok": true
        },
        {
          "nom": "Tour 7 test-e11-commercial → Commercial",
          "ok": true
        },
        {
          "nom": "Tour 7 test-e11-commercial → Commun",
          "ok": true
        },
        {
          "nom": "Tour 7 test-e11-commercial → Compta",
          "ok": true
        },
        {
          "nom": "Tour 7 Partages visibles pour test-e11-commercial",
          "ok": true
        },
        {
          "nom": "Tour 7 Destruction du cache Kerberos de test-e11-commercial",
          "ok": true
        },
        {
          "nom": "Tour 7 Ticket Kerberos de test-e11-compta",
          "ok": true
        },
        {
          "nom": "Tour 7 test-e11-compta → Compta",
          "ok": true
        },
        {
          "nom": "Tour 7 test-e11-compta → Commun",
          "ok": true
        },
        {
          "nom": "Tour 7 test-e11-compta → Direction",
          "ok": true
        },
        {
          "nom": "Tour 7 Partages visibles pour test-e11-compta",
          "ok": true
        },
        {
          "nom": "Tour 7 Destruction du cache Kerberos de test-e11-compta",
          "ok": true
        },
        {
          "nom": "Tour 7 Ticket Kerberos de test-e11-direction",
          "ok": true
        },
        {
          "nom": "Tour 7 test-e11-direction → Direction",
          "ok": true
        },
        {
          "nom": "Tour 7 test-e11-direction → Commun",
          "ok": true
        },
        {
          "nom": "Tour 7 test-e11-direction → Technique",
          "ok": true
        },
        {
          "nom": "Tour 7 Partages visibles pour test-e11-direction",
          "ok": true
        },
        {
          "nom": "Tour 7 Destruction du cache Kerberos de test-e11-direction",
          "ok": true
        },
        {
          "nom": "Tour 7 Ticket Kerberos de test-e11-technique",
          "ok": true
        },
        {
          "nom": "Tour 7 test-e11-technique → Technique",
          "ok": true
        },
        {
          "nom": "Tour 7 test-e11-technique → Commun",
          "ok": true
        },
        {
          "nom": "Tour 7 test-e11-technique → Commercial",
          "ok": true
        },
        {
          "nom": "Tour 7 Partages visibles pour test-e11-technique",
          "ok": true
        },
        {
          "nom": "Tour 7 Destruction du cache Kerberos de test-e11-technique",
          "ok": true
        },
        {
          "nom": "Suppression de test-e11-commercial",
          "ok": true
        },
        {
          "nom": "Suppression de test-e11-compta",
          "ok": true
        },
        {
          "nom": "Suppression de test-e11-direction",
          "ok": true
        },
        {
          "nom": "Suppression de test-e11-technique",
          "ok": true
        },
        {
          "nom": "Absence des comptes de test supprimés",
          "ok": true
        },
        {
          "nom": "DC01 éteint",
          "ok": true
        }
      ]
    },
    {
      "id": "E14",
      "titre": "Tests avec DC01 éteint et revue sécurité finale",
      "agent": "testeur",
      "etat": "fait",
      "controles": [
        {
          "nom": "LAB_ADMIN_PASSWORD défini",
          "ok": true
        },
        {
          "nom": "DC01 doit être éteint pour E14",
          "ok": true
        },
        {
          "nom": "Conteneur dc02 en service",
          "ok": true
        },
        {
          "nom": "Conteneur fichiers en service",
          "ok": true
        },
        {
          "nom": "Conteneur poste-test en service",
          "ok": true
        },
        {
          "nom": "dc02 indépendant du DNS de DC01",
          "ok": true
        },
        {
          "nom": "Lecteurs P: et filtres de groupe",
          "ok": true
        },
        {
          "nom": "Rôles FSMO sur dc02",
          "ok": true
        },
        {
          "nom": "État de la réplication (observation)",
          "ok": true
        },
        {
          "nom": "GPO de l’inventaire et dossiers SYSVOL",
          "ok": true
        },
        {
          "nom": "Confiance du compte machine fichiers",
          "ok": true
        },
        {
          "nom": "Conteneur poste-test",
          "ok": true
        },
        {
          "nom": "Inventaire DNS dc02 pme.lan",
          "ok": true
        },
        {
          "nom": "Résolution DNS depuis poste-test pme.lan",
          "ok": true
        },
        {
          "nom": "Inventaire DNS dc02 _msdcs.pme.lan",
          "ok": true
        },
        {
          "nom": "Résolution DNS depuis poste-test _msdcs.pme.lan",
          "ok": true
        },
        {
          "nom": "Création de test-e11-commercial",
          "ok": true
        },
        {
          "nom": "Ticket Kerberos de test-e11-commercial",
          "ok": true
        },
        {
          "nom": "test-e11-commercial → Commercial",
          "ok": true
        },
        {
          "nom": "test-e11-commercial → Compta",
          "ok": true
        },
        {
          "nom": "test-e11-commercial → Direction",
          "ok": true
        },
        {
          "nom": "test-e11-commercial → Technique",
          "ok": true
        },
        {
          "nom": "test-e11-commercial → Commun",
          "ok": true
        },
        {
          "nom": "Partages visibles pour test-e11-commercial",
          "ok": true
        },
        {
          "nom": "Destruction du cache Kerberos de test-e11-commercial",
          "ok": true
        },
        {
          "nom": "Création de test-e11-compta",
          "ok": true
        },
        {
          "nom": "Ticket Kerberos de test-e11-compta",
          "ok": true
        },
        {
          "nom": "test-e11-compta → Commercial",
          "ok": true
        },
        {
          "nom": "test-e11-compta → Compta",
          "ok": true
        },
        {
          "nom": "test-e11-compta → Direction",
          "ok": true
        },
        {
          "nom": "test-e11-compta → Technique",
          "ok": true
        },
        {
          "nom": "test-e11-compta → Commun",
          "ok": true
        },
        {
          "nom": "Partages visibles pour test-e11-compta",
          "ok": true
        },
        {
          "nom": "Destruction du cache Kerberos de test-e11-compta",
          "ok": true
        },
        {
          "nom": "Création de test-e11-direction",
          "ok": true
        },
        {
          "nom": "Ticket Kerberos de test-e11-direction",
          "ok": true
        },
        {
          "nom": "test-e11-direction → Commercial",
          "ok": true
        },
        {
          "nom": "test-e11-direction → Compta",
          "ok": true
        },
        {
          "nom": "test-e11-direction → Direction",
          "ok": true
        },
        {
          "nom": "test-e11-direction → Technique",
          "ok": true
        },
        {
          "nom": "test-e11-direction → Commun",
          "ok": true
        },
        {
          "nom": "Partages visibles pour test-e11-direction",
          "ok": true
        },
        {
          "nom": "Destruction du cache Kerberos de test-e11-direction",
          "ok": true
        },
        {
          "nom": "Création de test-e11-technique",
          "ok": true
        },
        {
          "nom": "Ticket Kerberos de test-e11-technique",
          "ok": true
        },
        {
          "nom": "test-e11-technique → Commercial",
          "ok": true
        },
        {
          "nom": "test-e11-technique → Compta",
          "ok": true
        },
        {
          "nom": "test-e11-technique → Direction",
          "ok": true
        },
        {
          "nom": "test-e11-technique → Technique",
          "ok": true
        },
        {
          "nom": "test-e11-technique → Commun",
          "ok": true
        },
        {
          "nom": "Partages visibles pour test-e11-technique",
          "ok": true
        },
        {
          "nom": "Destruction du cache Kerberos de test-e11-technique",
          "ok": true
        },
        {
          "nom": "Suppression de test-e11-commercial",
          "ok": true
        },
        {
          "nom": "Suppression de test-e11-compta",
          "ok": true
        },
        {
          "nom": "Suppression de test-e11-direction",
          "ok": true
        },
        {
          "nom": "Suppression de test-e11-technique",
          "ok": true
        },
        {
          "nom": "Absence des comptes de test supprimés",
          "ok": true
        },
        {
          "nom": "Enregistrements DNS citant DC01 (à nettoyer en E16)",
          "ok": true
        },
        {
          "nom": "Configuration de dc02 sans DC01",
          "ok": true
        },
        {
          "nom": "Configuration de fichiers sans DC01",
          "ok": true
        },
        {
          "nom": "Configuration de poste-test sans DC01",
          "ok": true
        },
        {
          "nom": "Paramètre lanman auth",
          "ok": true
        },
        {
          "nom": "Paramètre ntlm auth",
          "ok": true
        },
        {
          "nom": "Paramètre server signing",
          "ok": true
        },
        {
          "nom": "Paramètre server schannel",
          "ok": true
        },
        {
          "nom": "Paramètre ldap server require strong auth",
          "ok": true
        },
        {
          "nom": "Signature SMB exigée sur NETLOGON",
          "ok": true
        },
        {
          "nom": "Liaison LDAP simple sans TLS refusée",
          "ok": true
        },
        {
          "nom": "Règles nft = sauvegarde E12",
          "ok": true
        }
      ]
    },
    {
      "id": "E15",
      "titre": "Instantané avant le retrait définitif de DC01",
      "agent": "retour-arriere",
      "etat": "fait",
      "controles": [
        {
          "nom": "Accord écrit pour le retrait de DC01",
          "ok": true
        },
        {
          "nom": "DC01 éteint",
          "ok": true
        },
        {
          "nom": "Conteneur dc02 en service",
          "ok": true
        },
        {
          "nom": "Disque unique de DC01",
          "ok": true
        },
        {
          "nom": "Contrôle 5",
          "ok": true
        },
        {
          "nom": "Nettoyage de la sauvegarde temporaire",
          "ok": true
        },
        {
          "nom": "Archive Samba en ligne",
          "ok": true
        },
        {
          "nom": "DC01 éteint avant l’instantané",
          "ok": true
        },
        {
          "nom": "Instantané avant-retrait",
          "ok": true
        },
        {
          "nom": "Origine de l’instantané",
          "ok": true
        },
        {
          "nom": "DC01 éteint avant la copie",
          "ok": true
        },
        {
          "nom": "DC01 éteint après la copie",
          "ok": true
        },
        {
          "nom": "Copie du disque de DC01",
          "ok": true
        }
      ]
    },
    {
      "id": "E16",
      "titre": "Retrait de DC01 : nettoyage des métadonnées AD et du DNS",
      "agent": "migrateur",
      "etat": "fait",
      "controles": [
        {
          "nom": "Accord écrit pour le retrait de DC01",
          "ok": true
        },
        {
          "nom": "Conservation E15",
          "ok": true
        },
        {
          "nom": "Instantané E15",
          "ok": true
        },
        {
          "nom": "DC01 éteint",
          "ok": true
        },
        {
          "nom": "Conteneur dc02 en service",
          "ok": true
        },
        {
          "nom": "Conteneur fichiers en service",
          "ok": true
        },
        {
          "nom": "Conteneur poste-test en service",
          "ok": true
        },
        {
          "nom": "Rôles FSMO sur dc02",
          "ok": true
        },
        {
          "nom": "Retrait de DC01",
          "ok": true
        },
        {
          "nom": "Absence de DC01 dans OU Domain Controllers",
          "ok": true
        },
        {
          "nom": "Absence de DC01 dans Sites",
          "ok": true
        },
        {
          "nom": "Nettoyage DNS",
          "ok": true
        },
        {
          "nom": "Rôles FSMO après retrait",
          "ok": true
        },
        {
          "nom": "Réplication entrante sans échec",
          "ok": true
        },
        {
          "nom": "Lecteurs P: et filtres de groupe",
          "ok": true
        },
        {
          "nom": "Rôles FSMO sur dc02",
          "ok": true
        },
        {
          "nom": "État de la réplication (observation)",
          "ok": true
        },
        {
          "nom": "GPO de l’inventaire et dossiers SYSVOL",
          "ok": true
        },
        {
          "nom": "Confiance du compte machine fichiers",
          "ok": true
        },
        {
          "nom": "Conteneur poste-test",
          "ok": true
        },
        {
          "nom": "Inventaire DNS dc02 pme.lan",
          "ok": true
        },
        {
          "nom": "Résolution DNS depuis poste-test pme.lan",
          "ok": true
        },
        {
          "nom": "Inventaire DNS dc02 _msdcs.pme.lan",
          "ok": true
        },
        {
          "nom": "Résolution DNS depuis poste-test _msdcs.pme.lan",
          "ok": true
        },
        {
          "nom": "Création de test-e11-commercial",
          "ok": true
        },
        {
          "nom": "Ticket Kerberos de test-e11-commercial",
          "ok": true
        },
        {
          "nom": "test-e11-commercial → Commercial",
          "ok": true
        },
        {
          "nom": "test-e11-commercial → Compta",
          "ok": true
        },
        {
          "nom": "test-e11-commercial → Direction",
          "ok": true
        },
        {
          "nom": "test-e11-commercial → Technique",
          "ok": true
        },
        {
          "nom": "test-e11-commercial → Commun",
          "ok": true
        },
        {
          "nom": "Partages visibles pour test-e11-commercial",
          "ok": true
        },
        {
          "nom": "Destruction du cache Kerberos de test-e11-commercial",
          "ok": true
        },
        {
          "nom": "Création de test-e11-compta",
          "ok": true
        },
        {
          "nom": "Ticket Kerberos de test-e11-compta",
          "ok": true
        },
        {
          "nom": "test-e11-compta → Commercial",
          "ok": true
        },
        {
          "nom": "test-e11-compta → Compta",
          "ok": true
        },
        {
          "nom": "test-e11-compta → Direction",
          "ok": true
        },
        {
          "nom": "test-e11-compta → Technique",
          "ok": true
        },
        {
          "nom": "test-e11-compta → Commun",
          "ok": true
        },
        {
          "nom": "Partages visibles pour test-e11-compta",
          "ok": true
        },
        {
          "nom": "Destruction du cache Kerberos de test-e11-compta",
          "ok": true
        },
        {
          "nom": "Création de test-e11-direction",
          "ok": true
        },
        {
          "nom": "Ticket Kerberos de test-e11-direction",
          "ok": true
        },
        {
          "nom": "test-e11-direction → Commercial",
          "ok": true
        },
        {
          "nom": "test-e11-direction → Compta",
          "ok": true
        },
        {
          "nom": "test-e11-direction → Direction",
          "ok": true
        },
        {
          "nom": "test-e11-direction → Technique",
          "ok": true
        },
        {
          "nom": "test-e11-direction → Commun",
          "ok": true
        },
        {
          "nom": "Partages visibles pour test-e11-direction",
          "ok": true
        },
        {
          "nom": "Destruction du cache Kerberos de test-e11-direction",
          "ok": true
        },
        {
          "nom": "Création de test-e11-technique",
          "ok": true
        },
        {
          "nom": "Ticket Kerberos de test-e11-technique",
          "ok": true
        },
        {
          "nom": "test-e11-technique → Commercial",
          "ok": true
        },
        {
          "nom": "test-e11-technique → Compta",
          "ok": true
        },
        {
          "nom": "test-e11-technique → Direction",
          "ok": true
        },
        {
          "nom": "test-e11-technique → Technique",
          "ok": true
        },
        {
          "nom": "test-e11-technique → Commun",
          "ok": true
        },
        {
          "nom": "Partages visibles pour test-e11-technique",
          "ok": true
        },
        {
          "nom": "Destruction du cache Kerberos de test-e11-technique",
          "ok": true
        },
        {
          "nom": "Suppression de test-e11-commercial",
          "ok": true
        },
        {
          "nom": "Suppression de test-e11-compta",
          "ok": true
        },
        {
          "nom": "Suppression de test-e11-direction",
          "ok": true
        },
        {
          "nom": "Suppression de test-e11-technique",
          "ok": true
        },
        {
          "nom": "Absence des comptes de test supprimés",
          "ok": true
        },
        {
          "nom": "Aucun enregistrement DNS citant DC01",
          "ok": true
        },
        {
          "nom": "Configuration de dc02 sans DC01",
          "ok": true
        },
        {
          "nom": "Configuration de fichiers sans DC01",
          "ok": true
        },
        {
          "nom": "Configuration de poste-test sans DC01",
          "ok": true
        },
        {
          "nom": "Paramètre lanman auth",
          "ok": true
        },
        {
          "nom": "Paramètre ntlm auth",
          "ok": true
        },
        {
          "nom": "Paramètre server signing",
          "ok": true
        },
        {
          "nom": "Paramètre server schannel",
          "ok": true
        },
        {
          "nom": "Paramètre ldap server require strong auth",
          "ok": true
        },
        {
          "nom": "Signature SMB exigée sur NETLOGON",
          "ok": true
        },
        {
          "nom": "Liaison LDAP simple sans TLS refusée",
          "ok": true
        },
        {
          "nom": "Règles nft = sauvegarde E12",
          "ok": true
        }
      ]
    },
    {
      "id": "E17",
      "titre": "Documentation de la cible et du plan de reprise",
      "agent": "redacteur",
      "etat": "fait",
      "controles": [
        {
          "nom": "etat.json",
          "ok": true
        },
        {
          "nom": "Contrôle 2",
          "ok": true
        },
        {
          "nom": "Contrôle 3",
          "ok": true
        },
        {
          "nom": "Contrôle 4",
          "ok": true
        },
        {
          "nom": "Contrôle 5",
          "ok": true
        },
        {
          "nom": "Contrôle 6",
          "ok": true
        },
        {
          "nom": "Contrôle 7",
          "ok": true
        },
        {
          "nom": "Contrôle 8",
          "ok": true
        },
        {
          "nom": "Contrôle 9",
          "ok": true
        },
        {
          "nom": "Contrôle 10",
          "ok": true
        },
        {
          "nom": "Contrôle 11",
          "ok": true
        },
        {
          "nom": "Contrôle 12",
          "ok": true
        },
        {
          "nom": "Contrôle 13",
          "ok": true
        },
        {
          "nom": "Contrôle 14",
          "ok": true
        },
        {
          "nom": "Contrôle 15",
          "ok": true
        },
        {
          "nom": "Contrôle 16",
          "ok": true
        },
        {
          "nom": "Contrôle 17",
          "ok": true
        },
        {
          "nom": "Décision go-E13.json",
          "ok": true
        },
        {
          "nom": "Décision accord-retrait-E15.json",
          "ok": true
        },
        {
          "nom": "Décision accord-retrait-E16.json",
          "ok": true
        },
        {
          "nom": "Contrôle 21",
          "ok": true
        },
        {
          "nom": "Contrôle 22",
          "ok": true
        },
        {
          "nom": "Contrôle 23",
          "ok": true
        },
        {
          "nom": "Contrôle 24",
          "ok": true
        },
        {
          "nom": "Contrôle 25",
          "ok": true
        },
        {
          "nom": "Liste des conteneurs",
          "ok": true
        },
        {
          "nom": "État de DC01",
          "ok": true
        },
        {
          "nom": "Sept rôles FSMO sur dc02",
          "ok": true
        },
        {
          "nom": "Lecture du pare-feu",
          "ok": true
        },
        {
          "nom": "Dossier de sauvegarde avant-E16",
          "ok": true
        },
        {
          "nom": "Dossier de sauvegarde E12",
          "ok": true
        },
        {
          "nom": "Dossier de sauvegarde E15",
          "ok": true
        },
        {
          "nom": "Introduction du bilan",
          "ok": true
        },
        {
          "nom": "État et image de dc02",
          "ok": true
        },
        {
          "nom": "État et image de fichiers",
          "ok": true
        },
        {
          "nom": "État et image de poste-test",
          "ok": true
        },
        {
          "nom": "Décision datée dans le bilan — go-E13.json",
          "ok": true
        },
        {
          "nom": "Décision datée dans le bilan — accord-retrait-E15.json",
          "ok": true
        },
        {
          "nom": "Décision datée dans le bilan — accord-retrait-E16.json",
          "ok": true
        },
        {
          "nom": "Bilan du gérant enregistré",
          "ok": true
        }
      ]
    }
  ],
  "evenements": [
    {
      "ts": "2026-12-14T12:34:30.155+00:00",
      "agent": "inventaire",
      "state": "start",
      "message": "Inventory started."
    },
    {
      "ts": "2026-12-14T12:34:30.155+00:00",
      "agent": "inventaire",
      "state": "collecting",
      "message": "Reading DC01 over WinRM."
    },
    {
      "ts": "2026-12-14T12:35:21.465+00:00",
      "agent": "inventaire",
      "state": "analysing",
      "message": "Validating the inventory and evaluating migration rules."
    },
    {
      "ts": "2026-12-14T12:35:21.475+00:00",
      "agent": "inventaire",
      "state": "done",
      "message": "Inventory written with 20 findings."
    },
    {
      "ts": "2026-12-14T12:35:42.049+00:00",
      "agent": "inventaire",
      "state": "start",
      "message": "Inventory started."
    },
    {
      "ts": "2026-12-14T12:35:42.049+00:00",
      "agent": "inventaire",
      "state": "collecting",
      "message": "Reading DC01 over WinRM."
    },
    {
      "ts": "2026-12-14T12:36:10.557+00:00",
      "agent": "inventaire",
      "state": "analysing",
      "message": "Validating the inventory and evaluating migration rules."
    },
    {
      "ts": "2026-12-14T12:36:10.577+00:00",
      "agent": "inventaire",
      "state": "done",
      "message": "Inventory written with 80 findings."
    },
    {
      "ts": "2026-12-14T12:36:49.141+00:00",
      "agent": "inventaire",
      "state": "start",
      "message": "Inventory started."
    },
    {
      "ts": "2026-12-14T12:36:49.141+00:00",
      "agent": "inventaire",
      "state": "collecting",
      "message": "Reading saved collector stdout."
    },
    {
      "ts": "2026-12-14T12:36:49.141+00:00",
      "agent": "inventaire",
      "state": "analysing",
      "message": "Validating the inventory and evaluating migration rules."
    },
    {
      "ts": "2026-12-14T12:36:49.151+00:00",
      "agent": "inventaire",
      "state": "done",
      "message": "Inventory written with 80 findings."
    },
    {
      "ts": "2026-12-14T12:37:50.000+00:00",
      "agent": "inventaire",
      "state": "analysing",
      "message": "Claude lit l'inventaire (80 constats)"
    },
    {
      "ts": "2026-12-14T12:39:05.000+00:00",
      "agent": "inventaire",
      "state": "done",
      "message": "Rapport écrit : 9 tâches pour l'architecte, 0 rejetées"
    },
    {
      "ts": "2026-12-14T12:42:30.000+00:00",
      "agent": "architecte",
      "state": "start",
      "message": "Conception du plan cible (9 tâches à couvrir)"
    },
    {
      "ts": "2026-12-14T12:44:19.000+00:00",
      "agent": "architecte",
      "state": "done",
      "message": "Plan prêt : 17 étapes, en attente de validation humaine"
    },
    {
      "ts": "2026-12-14T13:04:53.000+00:00",
      "agent": "architecte",
      "state": "done",
      "message": "Terminé"
    },
    {
      "ts": "2026-12-14T13:23:19.000+00:00",
      "agent": "construction",
      "state": "start",
      "message": "E1 — Démarrage",
      "etape": "E1"
    },
    {
      "ts": "2026-12-14T13:23:54.000+00:00",
      "agent": "construction",
      "state": "done",
      "message": "E1 — Terminé",
      "etape": "E1"
    },
    {
      "ts": "2026-12-14T13:24:35.000+00:00",
      "agent": "construction",
      "state": "start",
      "message": "E1 — Démarrage",
      "etape": "E1"
    },
    {
      "ts": "2026-12-14T13:25:10.000+00:00",
      "agent": "construction",
      "state": "done",
      "message": "E1 — Terminé",
      "etape": "E1"
    },
    {
      "ts": "2026-12-14T13:25:23.000+00:00",
      "agent": "retour-arriere",
      "state": "start",
      "message": "E2 — Démarrage",
      "etape": "E2"
    },
    {
      "ts": "2026-12-14T13:26:04.000+00:00",
      "agent": "retour-arriere",
      "state": "done",
      "message": "E2 — Terminé",
      "etape": "E2"
    },
    {
      "ts": "2026-12-14T13:28:11.000+00:00",
      "agent": "migrateur",
      "state": "start",
      "message": "E3 — Démarrage",
      "etape": "E3"
    },
    {
      "ts": "2026-12-14T13:28:14.000+00:00",
      "agent": "migrateur",
      "state": "error",
      "message": "E3 — Échec",
      "etape": "E3"
    },
    {
      "ts": "2026-12-14T13:29:05.000+00:00",
      "agent": "migrateur",
      "state": "start",
      "message": "E3 — Démarrage",
      "etape": "E3"
    },
    {
      "ts": "2026-12-14T13:29:16.000+00:00",
      "agent": "migrateur",
      "state": "error",
      "message": "E3 — Échec",
      "etape": "E3"
    },
    {
      "ts": "2026-12-14T13:29:57.000+00:00",
      "agent": "migrateur",
      "state": "start",
      "message": "E3 — Démarrage",
      "etape": "E3"
    },
    {
      "ts": "2026-12-14T13:30:10.000+00:00",
      "agent": "migrateur",
      "state": "done",
      "message": "E3 — Terminé",
      "etape": "E3"
    },
    {
      "ts": "2026-12-14T13:37:15.000+00:00",
      "agent": "migrateur",
      "state": "start",
      "message": "E4 — Démarrage",
      "etape": "E4"
    },
    {
      "ts": "2026-12-14T13:37:20.000+00:00",
      "agent": "migrateur",
      "state": "done",
      "message": "E4 — Terminé",
      "etape": "E4"
    },
    {
      "ts": "2026-12-14T13:37:30.000+00:00",
      "agent": "migrateur",
      "state": "start",
      "message": "E5 — Démarrage",
      "etape": "E5"
    },
    {
      "ts": "2026-12-14T13:37:39.000+00:00",
      "agent": "migrateur",
      "state": "done",
      "message": "E5 — Terminé",
      "etape": "E5"
    },
    {
      "ts": "2026-12-14T22:04:52.000+00:00",
      "agent": "construction",
      "state": "start",
      "message": "E6 — Démarrage",
      "etape": "E6"
    },
    {
      "ts": "2026-12-14T22:04:58.000+00:00",
      "agent": "construction",
      "state": "error",
      "message": "E6 — Échec",
      "etape": "E6"
    },
    {
      "ts": "2026-12-14T22:06:07.000+00:00",
      "agent": "construction",
      "state": "start",
      "message": "E6 — Démarrage",
      "etape": "E6"
    },
    {
      "ts": "2026-12-14T22:06:28.000+00:00",
      "agent": "construction",
      "state": "error",
      "message": "E6 — Échec",
      "etape": "E6"
    },
    {
      "ts": "2026-12-14T22:06:54.000+00:00",
      "agent": "construction",
      "state": "start",
      "message": "E6 — Démarrage",
      "etape": "E6"
    },
    {
      "ts": "2026-12-14T22:07:01.000+00:00",
      "agent": "construction",
      "state": "done",
      "message": "E6 — Terminé",
      "etape": "E6"
    },
    {
      "ts": "2026-12-14T22:07:06.000+00:00",
      "agent": "migrateur",
      "state": "start",
      "message": "E7 — Démarrage",
      "etape": "E7"
    },
    {
      "ts": "2026-12-14T22:07:21.000+00:00",
      "agent": "migrateur",
      "state": "error",
      "message": "E7 — Échec",
      "etape": "E7"
    },
    {
      "ts": "2026-12-14T22:08:02.000+00:00",
      "agent": "migrateur",
      "state": "start",
      "message": "E7 — Démarrage",
      "etape": "E7"
    },
    {
      "ts": "2026-12-14T22:08:17.000+00:00",
      "agent": "migrateur",
      "state": "error",
      "message": "E7 — Échec",
      "etape": "E7"
    },
    {
      "ts": "2026-12-14T22:08:31.000+00:00",
      "agent": "migrateur",
      "state": "start",
      "message": "E7 — Démarrage",
      "etape": "E7"
    },
    {
      "ts": "2026-12-14T22:08:53.000+00:00",
      "agent": "migrateur",
      "state": "done",
      "message": "E7 — Terminé",
      "etape": "E7"
    },
    {
      "ts": "2026-12-14T22:09:08.000+00:00",
      "agent": "migrateur",
      "state": "start",
      "message": "E8 — Démarrage",
      "etape": "E8"
    },
    {
      "ts": "2026-12-14T22:09:52.000+00:00",
      "agent": "migrateur",
      "state": "done",
      "message": "E8 — Terminé",
      "etape": "E8"
    },
    {
      "ts": "2026-12-14T22:10:09.000+00:00",
      "agent": "securite",
      "state": "start",
      "message": "E9 — Démarrage",
      "etape": "E9"
    },
    {
      "ts": "2026-12-14T22:10:28.000+00:00",
      "agent": "securite",
      "state": "done",
      "message": "E9 — Terminé",
      "etape": "E9"
    },
    {
      "ts": "2026-12-14T22:19:35.000+00:00",
      "agent": "securite",
      "state": "start",
      "message": "E10 — Démarrage",
      "etape": "E10"
    },
    {
      "ts": "2026-12-14T22:19:35.000+00:00",
      "agent": "securite",
      "state": "error",
      "message": "E10 — Échec",
      "etape": "E10"
    },
    {
      "ts": "2026-12-14T22:20:31.000+00:00",
      "agent": "securite",
      "state": "start",
      "message": "E10 — Démarrage",
      "etape": "E10"
    },
    {
      "ts": "2026-12-14T22:20:37.000+00:00",
      "agent": "securite",
      "state": "error",
      "message": "E10 — Échec",
      "etape": "E10"
    },
    {
      "ts": "2026-12-14T22:21:41.000+00:00",
      "agent": "securite",
      "state": "start",
      "message": "E10 — Démarrage",
      "etape": "E10"
    },
    {
      "ts": "2026-12-14T22:21:46.000+00:00",
      "agent": "securite",
      "state": "done",
      "message": "E10 — Terminé",
      "etape": "E10"
    },
    {
      "ts": "2026-12-14T22:21:52.000+00:00",
      "agent": "testeur",
      "state": "start",
      "message": "E11 — Démarrage",
      "etape": "E11"
    },
    {
      "ts": "2026-12-14T22:22:52.000+00:00",
      "agent": "testeur",
      "state": "error",
      "message": "E11 — Échec",
      "etape": "E11"
    },
    {
      "ts": "2026-12-14T22:23:24.000+00:00",
      "agent": "testeur",
      "state": "start",
      "message": "E11 — Démarrage",
      "etape": "E11"
    },
    {
      "ts": "2026-12-14T22:24:23.000+00:00",
      "agent": "testeur",
      "state": "done",
      "message": "E11 — Terminé",
      "etape": "E11"
    },
    {
      "ts": "2026-12-14T22:34:09.000+00:00",
      "agent": "retour-arriere",
      "state": "start",
      "message": "E12 — Démarrage",
      "etape": "E12"
    },
    {
      "ts": "2026-12-14T22:34:58.000+00:00",
      "agent": "retour-arriere",
      "state": "done",
      "message": "E12 — Terminé",
      "etape": "E12"
    },
    {
      "ts": "2026-12-14T22:48:36.000+00:00",
      "agent": "migrateur",
      "state": "start",
      "message": "E13 — Démarrage",
      "etape": "E13"
    },
    {
      "ts": "2026-12-14T22:53:39.000+00:00",
      "agent": "migrateur",
      "state": "error",
      "message": "E13 — Échec",
      "etape": "E13"
    },
    {
      "ts": "2026-12-14T22:54:28.000+00:00",
      "agent": "migrateur",
      "state": "start",
      "message": "E13 — Démarrage",
      "etape": "E13"
    },
    {
      "ts": "2026-12-14T22:57:59.000+00:00",
      "agent": "migrateur",
      "state": "error",
      "message": "E13 — Échec",
      "etape": "E13"
    },
    {
      "ts": "2026-12-14T23:08:23.000+00:00",
      "agent": "testeur",
      "state": "start",
      "message": "E11 — Démarrage",
      "etape": "E11"
    },
    {
      "ts": "2026-12-14T23:09:23.000+00:00",
      "agent": "testeur",
      "state": "error",
      "message": "E11 — Échec",
      "etape": "E11"
    },
    {
      "ts": "2026-12-14T23:11:06.000+00:00",
      "agent": "testeur",
      "state": "start",
      "message": "E11 — Démarrage",
      "etape": "E11"
    },
    {
      "ts": "2026-12-14T23:12:07.000+00:00",
      "agent": "testeur",
      "state": "done",
      "message": "E11 — Terminé",
      "etape": "E11"
    },
    {
      "ts": "2026-12-14T23:12:22.000+00:00",
      "agent": "migrateur",
      "state": "start",
      "message": "E13 — Démarrage",
      "etape": "E13"
    },
    {
      "ts": "2026-12-14T23:44:08.000+00:00",
      "agent": "migrateur",
      "state": "done",
      "message": "E13 — Terminé",
      "etape": "E13"
    },
    {
      "ts": "2026-12-15T00:55:26.000+00:00",
      "agent": "testeur",
      "state": "start",
      "message": "E14 — Démarrage",
      "etape": "E14"
    },
    {
      "ts": "2026-12-15T00:56:21.000+00:00",
      "agent": "testeur",
      "state": "done",
      "message": "E14 — Terminé",
      "etape": "E14"
    },
    {
      "ts": "2026-12-15T23:37:56.000+00:00",
      "agent": "retour-arriere",
      "state": "start",
      "message": "E15 — Démarrage",
      "etape": "E15"
    },
    {
      "ts": "2026-12-15T23:43:44.000+00:00",
      "agent": "retour-arriere",
      "state": "done",
      "message": "E15 — Terminé",
      "etape": "E15"
    },
    {
      "ts": "2026-12-15T23:46:34.000+00:00",
      "agent": "testeur",
      "state": "start",
      "message": "E14 — Démarrage",
      "etape": "E14"
    },
    {
      "ts": "2026-12-15T23:47:34.000+00:00",
      "agent": "testeur",
      "state": "done",
      "message": "E14 — Terminé",
      "etape": "E14"
    },
    {
      "ts": "2026-12-15T23:52:47.000+00:00",
      "agent": "migrateur",
      "state": "start",
      "message": "E16 — Démarrage",
      "etape": "E16"
    },
    {
      "ts": "2026-12-15T23:54:08.000+00:00",
      "agent": "migrateur",
      "state": "error",
      "message": "E16 — Échec",
      "etape": "E16"
    },
    {
      "ts": "2026-12-15T23:57:31.000+00:00",
      "agent": "migrateur",
      "state": "start",
      "message": "E16 — Démarrage",
      "etape": "E16"
    },
    {
      "ts": "2026-12-15T23:58:49.000+00:00",
      "agent": "migrateur",
      "state": "done",
      "message": "E16 — Terminé",
      "etape": "E16"
    },
    {
      "ts": "2026-12-15T23:59:42.000+00:00",
      "agent": "redacteur",
      "state": "start",
      "message": "E17 — Démarrage",
      "etape": "E17"
    },
    {
      "ts": "2026-12-15T23:59:43.000+00:00",
      "agent": "redacteur",
      "state": "done",
      "message": "E17 — Terminé",
      "etape": "E17"
    },
    {
      "ts": "2026-12-16T00:10:44.000+00:00",
      "agent": "redacteur",
      "state": "start",
      "message": "E17 — Démarrage",
      "etape": "E17"
    },
    {
      "ts": "2026-12-16T00:10:45.000+00:00",
      "agent": "redacteur",
      "state": "done",
      "message": "E17 — Terminé",
      "etape": "E17"
    },
    {
      "ts": "2026-12-16T00:11:06.000+00:00",
      "agent": "redacteur",
      "state": "start",
      "message": "E17 — Démarrage",
      "etape": "E17"
    },
    {
      "ts": "2026-12-16T00:11:12.000+00:00",
      "agent": "redacteur",
      "state": "done",
      "message": "E17 — Terminé",
      "etape": "E17"
    },
    {
      "ts": "2026-12-16T00:18:17.000+00:00",
      "agent": "testeur",
      "state": "start",
      "message": "E14 — Démarrage",
      "etape": "E14"
    },
    {
      "ts": "2026-12-16T00:19:09.000+00:00",
      "agent": "testeur",
      "state": "error",
      "message": "E14 — Échec",
      "etape": "E14"
    },
    {
      "ts": "2026-12-16T00:19:45.000+00:00",
      "agent": "testeur",
      "state": "start",
      "message": "E14 — Démarrage",
      "etape": "E14"
    },
    {
      "ts": "2026-12-16T00:20:36.000+00:00",
      "agent": "testeur",
      "state": "done",
      "message": "E14 — Terminé",
      "etape": "E14"
    },
    {
      "ts": "2026-12-16T12:06:36.000+00:00",
      "agent": "auditeur",
      "state": "start",
      "message": "Audit de durcissement"
    },
    {
      "ts": "2026-12-16T12:06:46.000+00:00",
      "agent": "auditeur",
      "state": "done",
      "message": "Audit complet : 1 constat(s)"
    },
    {
      "ts": "2026-12-16T12:07:41.000+00:00",
      "agent": "auditeur",
      "state": "start",
      "message": "Audit de durcissement"
    },
    {
      "ts": "2026-12-16T12:07:50.000+00:00",
      "agent": "auditeur",
      "state": "done",
      "message": "Audit complet : 0 constat(s)"
    },
    {
      "ts": "2026-12-16T12:15:22.000+00:00",
      "agent": "auditeur",
      "state": "start",
      "message": "Audit de durcissement"
    },
    {
      "ts": "2026-12-16T12:15:32.000+00:00",
      "agent": "auditeur",
      "state": "done",
      "message": "Audit complet : 0 constat(s)"
    },
    {
      "ts": "2026-12-16T12:15:59.000+00:00",
      "agent": "auditeur",
      "state": "start",
      "message": "Audit de durcissement"
    },
    {
      "ts": "2026-12-16T12:16:08.000+00:00",
      "agent": "auditeur",
      "state": "done",
      "message": "Audit complet : 6 constat(s)"
    },
    {
      "ts": "2026-12-16T12:16:20.000+00:00",
      "agent": "auditeur",
      "state": "start",
      "message": "Audit de durcissement"
    },
    {
      "ts": "2026-12-16T12:16:29.000+00:00",
      "agent": "auditeur",
      "state": "done",
      "message": "Audit complet : 0 constat(s)"
    },
    {
      "ts": "2026-12-16T12:17:09.000+00:00",
      "agent": "auditeur",
      "state": "start",
      "message": "Audit de durcissement"
    },
    {
      "ts": "2026-12-16T12:17:24.000+00:00",
      "agent": "auditeur",
      "state": "done",
      "message": "Audit complet : 0 constat(s)"
    },
    {
      "ts": "2026-12-16T12:17:42.000+00:00",
      "agent": "auditeur",
      "state": "start",
      "message": "Audit de durcissement"
    },
    {
      "ts": "2026-12-16T12:17:52.000+00:00",
      "agent": "auditeur",
      "state": "done",
      "message": "Audit complet : 0 constat(s)"
    },
    {
      "ts": "2026-12-16T12:18:25.000+00:00",
      "agent": "auditeur",
      "state": "start",
      "message": "Audit de durcissement"
    },
    {
      "ts": "2026-12-16T12:18:47.000+00:00",
      "agent": "auditeur",
      "state": "done",
      "message": "Audit complet : 13 constat(s)"
    },
    {
      "ts": "2026-12-16T12:19:07.000+00:00",
      "agent": "auditeur",
      "state": "start",
      "message": "Audit de durcissement"
    },
    {
      "ts": "2026-12-16T12:19:16.000+00:00",
      "agent": "auditeur",
      "state": "done",
      "message": "Audit complet : 0 constat(s)"
    },
    {
      "ts": "2026-12-16T12:19:23.000+00:00",
      "agent": "testeur",
      "state": "start",
      "message": "E14 — Démarrage",
      "etape": "E14"
    },
    {
      "ts": "2026-12-16T12:20:13.000+00:00",
      "agent": "testeur",
      "state": "done",
      "message": "E14 — Terminé",
      "etape": "E14"
    }
  ],
  "audit": {
    "verdict": "complet",
    "genere_le": "2026-12-16T12:19:16+00:00",
    "controles": 6,
    "constats": [],
    "exercice": {
      "cachees": 13,
      "trouvees": 13,
      "en_trop": 0,
      "detail": [
        {
          "controle": "asrep",
          "trouvee": true
        },
        {
          "controle": "spn_privilegie",
          "trouvee": true
        },
        {
          "controle": "mdp_non_requis",
          "trouvee": true
        },
        {
          "controle": "chiffrement_reversible",
          "trouvee": true
        },
        {
          "controle": "mdp_sans_expiration_privilegie",
          "trouvee": true
        },
        {
          "controle": "delegation_non_contrainte",
          "trouvee": true
        },
        {
          "controle": "gpp_cpassword",
          "trouvee": true
        },
        {
          "controle": "acl_groupe_privilegie",
          "trouvee": true
        },
        {
          "controle": "politique_mdp",
          "trouvee": true
        },
        {
          "controle": "smb_conf_dc02",
          "trouvee": true
        },
        {
          "controle": "dns_maj_non_securisees",
          "trouvee": true
        },
        {
          "controle": "invite_actif",
          "trouvee": true
        },
        {
          "controle": "partage_tout_le_monde",
          "trouvee": true
        }
      ]
    }
  }
};
