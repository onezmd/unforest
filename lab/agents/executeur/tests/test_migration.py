from pathlib import Path
import sys
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(HERE), str(HERE.parent)]
import migration  # noqa: E402

ALL = {role: "dc02" for role in migration.FSMO_ROLES}


class FakeRunner:
    def __init__(self):
        self.checks = []

    def record(self, name, ok, detail):
        self.checks.append((name, bool(ok), detail))

    def inspect(self, name, probe):
        ok, detail = probe()
        self.record(name, ok, detail)
        return ok

    def log(self, text):
        pass

    def output(self, *args):
        pass


class E3Tests(unittest.TestCase):
    def patch(self, **values):
        for name, value in values.items():
            patcher = mock.patch.object(migration, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_no_transfer_without_rollback_point(self):
        tool = mock.Mock()
        self.patch(snapshot_ready=lambda r: (False, "ABSENT"), inbound_dc02=lambda r: (True, "ok"),
                   inbound_dc01=lambda r: (True, "ok"), samba_tool=tool)
        runner = FakeRunner()
        migration.run_e3(runner, refaire=False)
        tool.assert_not_called()
        self.assertIn(("Transfert FSMO", False, "Non lancé : une condition préalable a échoué."), runner.checks)

    def test_no_transfer_when_replication_is_broken(self):
        tool = mock.Mock()
        self.patch(snapshot_ready=lambda r: (True, "ok"), inbound_dc02=lambda r: (False, "2 échecs"),
                   inbound_dc01=lambda r: (True, "ok"), samba_tool=tool)
        migration.run_e3(FakeRunner(), refaire=False)
        tool.assert_not_called()

    def test_roles_already_on_dc02_are_not_transferred_twice(self):
        tool = mock.Mock()
        ok = lambda *a, **k: (True, "ok")  # noqa: E731
        self.patch(snapshot_ready=ok, inbound_dc02=ok, inbound_dc01=ok, samba_tool=tool,
                   holders=lambda r: dict(ALL), dc01_view=ok, smb_logon=ok, fsmo=ok)
        runner = FakeRunner()
        migration.run_e3(runner, refaire=False)
        tool.assert_not_called()
        self.assertTrue(all(ok for _, ok, _ in runner.checks))

    def test_dns_roles_are_given_by_dc01_not_transferred_by_samba(self):
        before = dict(ALL, DomainDnsZonesMasterRole="dc01", ForestDnsZonesMasterRole="dc01")
        states = iter([before, dict(ALL)])
        tool, give = mock.Mock(), mock.Mock(return_value=(True, "ok"))
        ok = lambda *a, **k: (True, "ok")  # noqa: E731
        self.patch(snapshot_ready=ok, inbound_dc02=ok, inbound_dc01=ok, samba_tool=tool, give_dns_role=give,
                   holders=lambda r: next(states), dc01_view=ok, smb_logon=ok, fsmo=ok)
        runner = FakeRunner()
        migration.run_e3(runner, refaire=False)
        tool.assert_not_called()
        self.assertEqual(sorted(call.args[1] for call in give.call_args_list), ["DomainDnsZones", "ForestDnsZones"])
        self.assertTrue(all(ok for _, ok, _ in runner.checks))

    def test_holders_parses_real_fsmo_output(self):
        line = "{}Role owner: CN=NTDS Settings,CN=DC02,CN=Servers,CN=Default-First-Site-Name,CN=Sites,CN=Configuration,DC=pme,DC=lan"
        output = "\n".join(line.format(role.removesuffix("Role")) for role in sorted(migration.FSMO_ROLES))
        self.patch(samba_tool=lambda *a, **k: mock.Mock(stdout=output))
        self.assertTrue(migration.all_on(migration.holders(None), "dc02"))


if __name__ == "__main__":
    unittest.main()
