from datetime import datetime, timezone
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(HERE)]
import auditeur  # noqa: E402

NOW = datetime(2026, 12, 16, tzinfo=timezone.utc)
DOM = "S-1-5-21-366570408-3869574673-588985992"

USERS = """# record 1
dn: CN=Lucie Rousseau,OU=Comptabilite,DC=pme,DC=lan
whenCreated: 20261214115503.0Z
userAccountControl: 512
sAMAccountName: lucie.rousseau
objectClass: top
objectClass: person
objectClass: organizationalPerson
objectClass: user

# record 2
dn: CN=Administrator,CN=Users,DC=pme,DC=lan
whenCreated: 20261214114817.0Z
userAccountControl: 512
sAMAccountName: Administrator
lastLogonTimestamp: 134417225992191248
objectClass: user

# record 3
dn: CN=DC02,OU=Domain Controllers,DC=pme,DC=lan
userAccountControl: 532480
sAMAccountName: DC02$
objectClass: user
objectClass: computer

# record 4
dn: CN=Guest,CN=Users,DC=pme,DC=lan
userAccountControl: 66082
sAMAccountName: Guest
objectClass: user

# record 5
dn: CN=svc-sauvegarde,CN=Users,DC=pme,DC=lan
whenCreated: 20261216120000.0Z
userAccountControl: 4194816
sAMAccountName: svc-sauvegarde
servicePrincipalName: HTTP/intranet.pme.lan
objectClass: user

# record 6
dn: CN=c.lambert,CN=Users,DC=pme,DC=lan
whenCreated: 20240101000000.0Z
userAccountControl: 66176
sAMAccountName: c.lambert
objectClass: user

# returned 6 records
# 6 entries
# 0 referrals
"""

GROUPS = """# record 1
dn: CN=Domain Admins,CN=Users,DC=pme,DC=lan
sAMAccountName: Domain Admins
member: CN=Administrator,CN=Users,DC=pme,DC=lan
member: CN=svc-sauvegarde,CN=Users,DC=pme,DC=lan

# record 2
dn: CN=Administrators,CN=Builtin,DC=pme,DC=lan
sAMAccountName: Administrators
member: CN=Domain Admins,CN=Users,DC=pme,DC=lan

# record 3
dn: CN=Backup Operators,CN=Builtin,DC=pme,DC=lan
sAMAccountName: Backup Operators
member: CN=c.lambert,CN=Users,DC=pme,DC=lan
"""

DOMAIN_ADMINS_SDDL = (
    "O:DAG:DAD:PAI(OA;;RP;4c164200-20c0-11d0-a768-00aa006e0529;4828cc14-1437-45bc-9b07-ad6f015e5f28;RU)"
    "(OA;;RPWP;bf967a7f-0de6-11d0-a285-00aa003049e2;;CA)(OA;;RPWP;6db69a1c-9422-11d1-aebd-0000f80367c1;;S-1-5-32-561)"
    "(OA;;CR;ab721a53-1e2f-11d0-9819-00aa0040529b;;WD)(OA;CI;RPWPCR;91e647de-d96f-4b70-9557-d63ff4f3ccd8;;PS)"
    "(A;;CCDCLCSWRPWPLOCRRCWDWO;;;DA)(A;;CCDCLCSWRPWPLOCRRCWDWO;;;EA)(A;;CCDCLCSWRPWPLOCRSDRCWDWO;;;BA)"
    "(A;;LCRPLORC;;;AU)(A;;CCDCLCSWRPWPDTLOCRSDRCWDWO;;;SY)S:AI(AU;SA;WPWDWO;;;WD)")

POLICY = """Password information for domain 'DC=pme,DC=lan'

Password complexity: on
Store plaintext passwords: off
Password history length: 0
Minimum password length: 12
Account lockout threshold (attempts): 5
"""

SHARESEC = """[Commun]
REVISION:1
CONTROL:SR|DP
ACL:S-1-5-18:ALLOWED/0x0/FULL
ACL:S-1-5-32-544:ALLOWED/0x0/FULL
ACL:S-1-1-0:ALLOWED/0x0/FULL

[Compta]
ACL:S-1-5-11:ALLOWED/0x0/READ
"""


def ids(found):
    return sorted((f["id"], f["objet"]) for f in found)


class LdifTests(unittest.TestCase):
    def test_records_folded_lines_and_base64(self):
        text = "dn: CN=A,DC=x\nsAMAccountName: a\ndescription: long\n  value\nname:: w6l0w6k=\n\n# done\n"
        records = auditeur.parse_ldif(text)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["description"], ["long value"])
        self.assertEqual(records[0]["name"], ["été"])

    def test_real_output(self):
        self.assertEqual(len(auditeur.parse_ldif(USERS)), 6)


class AccountTests(unittest.TestCase):
    def setUp(self):
        self.found = auditeur.account_findings(auditeur.parse_ldif(USERS), auditeur.parse_ldif(GROUPS), NOW)

    def test_seeded_accounts_are_reported(self):
        self.assertEqual(ids(self.found), [
            ("asrep", "svc-sauvegarde"),
            ("chiffrement_reversible", "c.lambert"),
            ("compte_privilegie_inactif", "c.lambert"),
            ("mdp_sans_expiration_privilegie", "c.lambert"),
            ("spn_privilegie", "svc-sauvegarde"),
        ])

    def test_nested_membership(self):
        members = auditeur.privileged_members(auditeur.parse_ldif(GROUPS))
        self.assertEqual(members["cn=svc-sauvegarde,cn=users,dc=pme,dc=lan"], {"Domain Admins", "Administrators"})

    def test_domain_controller_delegation_and_disabled_guest_are_normal(self):
        self.assertNotIn("DC02$", [f["objet"] for f in self.found])
        self.assertNotIn("Guest", [f["objet"] for f in self.found])

    def test_enabled_guest(self):
        users = auditeur.parse_ldif(USERS.replace("userAccountControl: 66082", "userAccountControl: 66080"))
        found = auditeur.account_findings(users, auditeur.parse_ldif(GROUPS), NOW)
        self.assertIn(("invite_actif", "Guest"), ids(found))

    def test_disabled_accounts_are_skipped(self):
        users = auditeur.parse_ldif(USERS.replace("userAccountControl: 4194816", "userAccountControl: 4260514"))
        found = auditeur.account_findings(users, auditeur.parse_ldif(GROUPS), NOW)
        self.assertNotIn("svc-sauvegarde", [f["objet"] for f in found])


class AclTests(unittest.TestCase):
    def test_default_domain_admins_acl_is_clean(self):
        self.assertEqual(auditeur.acl_findings("Domain Admins", DOMAIN_ADMINS_SDDL, DOM, {}), [])

    def test_hidden_write_ace_is_reported_with_name(self):
        sid = DOM + "-1120"
        sddl = DOMAIN_ADMINS_SDDL.replace("S:AI", f"(A;;WP;;;{sid})S:AI")
        found = auditeur.acl_findings("Domain Admins", sddl, DOM, {sid: "m.roux.admin"})
        self.assertEqual(ids(found), [("acl_groupe_privilegie", "m.roux.admin")])

    def test_member_attribute_and_dcsync(self):
        sid = DOM + "-1121"
        member = f"(OA;;WP;bf9679c0-0de6-11d0-a285-00aa003049e2;;{sid})"
        dcsync = f"(OA;;CR;1131f6ad-9c07-11d1-f79f-00c04fc2dcd2;;{sid})"
        self.assertEqual(len(auditeur.acl_findings("x", f"O:DAD:P{member}{dcsync}", DOM, {})), 2)

    def test_read_only_dcs_may_replicate_changes_only(self):
        ok = "O:DAD:P(OA;;CR;1131f6aa-9c07-11d1-f79f-00c04fc2dcd2;;RO)"
        bad = "O:DAD:P(OA;;CR;1131f6ad-9c07-11d1-f79f-00c04fc2dcd2;;RO)"
        self.assertEqual(auditeur.acl_findings("x", ok, DOM, {}), [])
        self.assertEqual(len(auditeur.acl_findings("x", bad, DOM, {})), 1)

    def test_hex_rights_and_allowed_rid(self):
        self.assertEqual(auditeur.right_mask("0x10000000"), auditeur.RIGHT_BITS["GA"])
        self.assertEqual(auditeur.acl_findings("x", f"O:DAD:P(A;;GA;;;{DOM}-512)", DOM, {}), [])


class ConfigTests(unittest.TestCase):
    def test_policy(self):
        self.assertEqual(auditeur.policy_findings(POLICY), [])
        weak = POLICY.replace("length: 12", "length: 7").replace("(attempts): 5", "(attempts): 0")
        found = auditeur.policy_findings(weak)
        self.assertEqual(ids(found), [("politique_mdp", "politique de mots de passe")])
        self.assertIn("aucun verrouillage", found[0]["constat"])
        with self.assertRaises(ValueError):
            auditeur.policy_findings("nothing")

    def test_smb_values(self):
        good = {"lanman auth": "no", "ntlm auth": "ntlmv2-only", "server signing": "required",
                "server schannel": "yes", "ldap server require strong auth": "yes",
                "server min protocol": "smb2_02", "allow dns updates": "secure only"}
        self.assertEqual(auditeur.smb_findings(good), [])
        bad = dict(good, **{"ntlm auth": "yes", "allow dns updates": "nonsecure and secure",
                            "server min protocol": "nt1"})
        self.assertEqual(ids(auditeur.smb_findings(bad)), [
            ("dns_maj_non_securisees", "allow dns updates"), ("smb_conf_dc02", "ntlm auth"),
            ("smb_conf_dc02", "server min protocol")])

    def test_shares(self):
        testparm = "[global]\n\tguest ok = yes\n[Public]\n\tpath = /p\n\tguest ok = Yes\n"
        self.assertEqual(ids(auditeur.share_findings(SHARESEC, testparm)), [
            ("partage_tout_le_monde", "Commun"), ("partage_tout_le_monde", "Public")])

    def test_cpassword(self):
        found = auditeur.cpassword_findings(["pme.lan/Policies/{X}/MACHINE/Preferences/Groups/Groups.xml"])
        self.assertEqual(found[0]["gravite"], "critique")


class ReportTests(unittest.TestCase):
    def result(self):
        found = auditeur.policy_findings(POLICY.replace("length: 12", "length: 7"))
        return {"verdict": "complet", "controles": [{"ok": True}] * 6, "constats": found}

    def test_render(self):
        text = auditeur.render(self.result())
        self.assertIn("Contrôles effectués : 6, constats : 1.", text)
        self.assertTrue(auditeur.report_is_complete(text, self.result()["constats"]))

    def test_model_report_missing_a_finding_falls_back(self):
        runner = unittest.mock.MagicMock()
        runner.redact.side_effect = lambda text: text
        with patch.object(auditeur.llm, "ask_claude", return_value=("# Rapport\nTout va bien.", {})), \
                patch.object(auditeur, "write_artifact") as write:
            auditeur.write_report(runner, Path("/tmp"), self.result())
        self.assertIn(b"politique de mots de passe", write.call_args[0][2])

    def test_failed_collection_marks_audit_incomplete(self):
        runner = unittest.mock.MagicMock()
        runner.run.side_effect = RuntimeError("podman indisponible")
        checks = []
        runner.record.side_effect = lambda name, ok, detail: checks.append(ok)
        auditeur.audit(runner, NOW)
        self.assertEqual(len(checks), 6)
        self.assertFalse(any(checks))


if __name__ == "__main__":
    unittest.main()
