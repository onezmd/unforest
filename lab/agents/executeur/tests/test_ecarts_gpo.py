import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ecarts_gpo

# The 27 "écart à traiter" settings E10 found in the lab's two default GPOs (16/12/2026).
LAB_RIGHTS = (
    "SeAssignPrimaryTokenPrivilege",
    "SeAuditPrivilege",
    "SeBackupPrivilege",
    "SeBatchLogonRight",
    "SeChangeNotifyPrivilege",
    "SeCreatePagefilePrivilege",
    "SeDebugPrivilege",
    "SeEnableDelegationPrivilege",
    "SeIncreaseBasePriorityPrivilege",
    "SeIncreaseQuotaPrivilege",
    "SeInteractiveLogonRight",
    "SeLoadDriverPrivilege",
    "SeMachineAccountPrivilege",
    "SeNetworkLogonRight",
    "SeProfileSingleProcessPrivilege",
    "SeRemoteShutdownPrivilege",
    "SeRestorePrivilege",
    "SeSecurityPrivilege",
    "SeShutdownPrivilege",
    "SeSystemEnvironmentPrivilege",
    "SeSystemProfilePrivilege",
    "SeSystemTimePrivilege",
    "SeTakeOwnershipPrivilege",
    "SeUndockPrivilege",
    "TicketValidateClient",
)
LAB_OPTIONS = ("LSAAnonymousNameLookup", "ForceLogoffWhenHourExpire")


class EcartsGpoTest(unittest.TestCase):
    def test_every_lab_setting_has_a_verdict(self):
        verdicts = [ecarts_gpo.verdict({"name": name}) for name in LAB_RIGHTS]
        verdicts += [ecarts_gpo.verdict({"name": "SecurityOptions",
                                         "value": f"<q1:SystemAccessPolicyName>{key}</q1:SystemAccessPolicyName>"})
                     for key in LAB_OPTIONS]
        self.assertEqual(len(verdicts), 27)
        self.assertNotIn(None, verdicts)
        counts = {}
        for verdict, meaning, evidence in verdicts:
            self.assertTrue(meaning and evidence)
            counts[verdict] = counts.get(verdict, 0) + 1
        self.assertEqual(counts, {ecarts_gpo.SANS_OBJET: 17, ecarts_gpo.EQUIVALENT: 8,
                                  ecarts_gpo.PLUS_STRICT: 1, ecarts_gpo.DESACTIVE: 1})

    def test_unknown_setting(self):
        self.assertIsNone(ecarts_gpo.verdict({"name": "SeNouveauPrivilege"}))
        self.assertIsNone(ecarts_gpo.verdict({"name": "SecurityOptions", "value": "NoLMHash"}))


if __name__ == "__main__":
    unittest.main()
