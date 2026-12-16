import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from xml.etree import ElementTree as ET

HERE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parent / "inventaire")]

from inventaire import extract_inventory  # noqa: E402
import montage  # noqa: E402
from runner import Runner  # noqa: E402
from common import noms

FIXTURE = HERE.parent / "inventaire" / "tests" / "fixtures" / "pme-dupont.txt"
SOURCE_DRIVES = r"""<?xml version="1.0" encoding="utf-8"?>
<Drives>
  <Drive name="P:">
    <Properties action="R" path="\\dc01.pme.lan\Direction" letter="P" useLetter="1" />
    <Filters><FilterGroup name="PME\Direction" bool="AND" not="0" userContext="1" /></Filters>
  </Drive>
  <Drive name="P:">
    <Properties action="R" path="\\DC01.PME.LAN\Compta" letter="P" useLetter="1" />
    <Filters><FilterGroup name="PME\Comptabilite" not="0" /></Filters>
  </Drive>
  <Drive name="P:">
    <Properties action="R" path="\\dc01.pme.lan\Commercial" letter="P" />
    <Filters><FilterGroup name="PME\Commercial" /></Filters>
  </Drive>
  <Drive name="P:">
    <Properties action="R" path="\\dc01.pme.lan\Technique" letter="P" />
    <Filters><FilterGroup name="PME\Technique" /></Filters>
  </Drive>
  <Drive disabled="1"><Properties letter="P" /></Drive>
  <Drive name="Q:"><Properties letter="Q" /></Drive>
</Drives>
"""
USER_SECRET = 'user-fictif $ " &'
ADMIN_SECRET = "admin-fictif-rien"


def result(status=0, stdout="", stderr=""):
    return subprocess.CompletedProcess([], status, stdout, stderr)


class ModelsTests(unittest.TestCase):
    def test_extracts_p_with_real_share_names_and_group_filters(self):
        mappings = montage.parse_drives_xml(SOURCE_DRIVES.encode("utf-8-sig"))
        self.assertEqual(mappings, [
            {"lettre": "P", "partage": "Direction", "groupe": "Direction"},
            {"lettre": "P", "partage": "Compta", "groupe": "Comptabilite"},
            {"lettre": "P", "partage": "Commercial", "groupe": "Commercial"},
            {"lettre": "P", "partage": "Technique", "groupe": "Technique"},
        ])
        for content in (montage.pam_mount_xml(mappings).decode(), montage.autofs_config(mappings)[1]):
            self.assertIn("fichiers.pme.lan", content)
            self.assertNotIn("dc01.pme.lan", content.lower())

    def test_rejects_non_equivalent_group_filters_or_unc(self):
        for source in (SOURCE_DRIVES.replace('not="0"', 'not="1"', 1),
                       SOURCE_DRIVES.replace(r'PME\Direction', r'AUTRE\Direction', 1),
                       SOURCE_DRIVES.replace("dc01.pme.lan", "unautre.pme.lan", 1),
                       SOURCE_DRIVES.replace("<FilterGroup", "<FilterUser", 1),
                       SOURCE_DRIVES.replace(r"\Direction", r"\Direction\SousDossier", 1)):
            with self.subTest(source=source):
                with self.assertRaises(ValueError):
                    montage.parse_drives_xml(source)

    def test_pam_mount_round_trips_attributes_and_escaping(self):
        mappings = montage.parse_drives_xml(SOURCE_DRIVES)
        mappings[0].update(partage='R&D "Paris" <Cible>', groupe='Équipe & "Direction"')
        data = montage.pam_mount_xml(mappings)
        root = ET.fromstring(data)
        volumes = root.findall("volume")
        self.assertEqual(root.tag, "pam_mount")
        self.assertEqual(len(volumes), len(mappings))
        for entity in (b"&amp;", b"&quot;", b"&lt;"):
            self.assertIn(entity, data)
        for volume, mapping in zip(volumes, mappings):
            self.assertEqual(volume.attrib, {
                "sgrp": mapping["groupe"], "server": "fichiers.pme.lan", "path": mapping["partage"],
                "mountpoint": "~/P", "fstype": "cifs", "options": "sec=krb5,cruid=%(USERUID),vers=3.1.1",
            })

    def test_autofs_master_and_share_map_use_requesting_uid(self):
        mappings = montage.parse_drives_xml(SOURCE_DRIVES)
        master, auto_map = montage.autofs_config(mappings)
        self.assertEqual(master, "/mnt/pme /etc/auto.pme-cifs\n")
        lines = [line.split() for line in auto_map.splitlines()]
        self.assertEqual([line[0] for line in lines], [row["partage"] for row in mappings])
        for share, options, remote in lines:
            self.assertEqual(options, "-fstype=cifs,sec=krb5,cruid=${UID},vers=3.1.1,multiuser")
            self.assertEqual(remote, f"://fichiers.pme.lan/{share}")

    def test_classifies_access_denial_and_transport_errors_separately(self):
        for process, expected in (
            (result(stdout="  README.txt              A       26  Mon Dec 14 12:00:00 2026"), "réussite"),
            (result(1, stderr="tree connect failed: NT_STATUS_ACCESS_DENIED"), "refus NT_STATUS_ACCESS_DENIED"),
            (result(1, stdout="NT_STATUS_ACCESS_DENIED listing \\*"), "refus NT_STATUS_ACCESS_DENIED"),
            (result(1, stderr="Connection to fichiers failed (NT_STATUS_HOST_UNREACHABLE)"),
             "erreur SMB, Kerberos ou réseau"),
            (result(1, stderr="Session setup failed: NT_STATUS_ACCESS_DENIED"), "erreur SMB, Kerberos ou réseau"),
            (result(1, stderr="Connection to fichiers failed (NT_STATUS_ACCESS_DENIED)"),
             "erreur SMB, Kerberos ou réseau"),
            (result(1, stderr="Connection timed out"), "erreur SMB, Kerberos ou réseau"),
            (result(1, stderr="tree connect failed: NT_STATUS_BAD_NETWORK_NAME"), "erreur SMB, Kerberos ou réseau"),
            (result(0, stdout="tree connect failed: NT_STATUS_ACCESS_DENIED"), "erreur SMB, Kerberos ou réseau"),
        ):
            with self.subTest(process=process):
                self.assertEqual(montage.classify_smb(process), expected)


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.inventory = extract_inventory(FIXTURE.read_bytes())
        self.runner = mock.Mock()
        self.runner.run.side_effect = AssertionError("Commande inattendue")
        self.gpo = next(gpo for gpo in self.inventory["gpos"] if gpo["displayName"] == montage.GPO_NAME)

    def test_uses_inventory_mapping_and_selects_enabled_ordinary_members(self):
        mappings, source = montage.load_mappings(self.runner, self.inventory)
        self.assertIn("inventaire", source)
        self.assertEqual(mappings, sorted(montage.parse_drives_xml(SOURCE_DRIVES), key=lambda row: row["groupe"]))
        self.assertEqual(montage.select_users(self.inventory, mappings), {
            "commercial": "camille.petit", "comptabilite": "antoine.dubois",
            "direction": "thomas.leclerc", "technique": "hugo.leroy",
        })
        self.runner.run.assert_not_called()

    def test_incomplete_inventory_reads_only_the_gpos_replicated_drives_xml(self):
        self.gpo["settings"].pop()

        def copy(args, **kwargs):
            self.assertIn('podman exec dc02 cat -- "$1"', args[2])
            self.assertTrue(kwargs["check"])
            Path(args[-1]).write_bytes(SOURCE_DRIVES.encode("utf-8-sig"))
            return result()

        self.runner.run.side_effect = copy
        mappings, source = montage.load_mappings(self.runner, self.inventory)
        self.assertEqual(source, "/var/lib/samba/sysvol/pme.lan/Policies/{22222222-2222-4222-8222-222222222222}"
                         "/User/Preferences/Drives/Drives.xml")
        self.assertEqual(self.runner.run.call_args.args[0][-2], source)
        self.assertEqual(len(mappings), 4)

    def test_rejects_duplicate_target_group(self):
        self.gpo["settings"][0]["value"]["targetingXml"] = r'<Filters><FilterGroup name="PME\Technique"/></Filters>'
        with self.assertRaisesRegex(ValueError, "distincts"):
            montage.load_mappings(self.runner, self.inventory)
        self.runner.run.assert_not_called()


class RunbookTests(unittest.TestCase):
    def setUp(self):
        self.work = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (self.work / "E8").mkdir()
        self.journal = io.StringIO()
        self.enterContext(mock.patch.dict(os.environ, {"LAB_USER_PASSWORD": USER_SECRET,
                                                      "LAB_ADMIN_PASSWORD": ADMIN_SECRET}))
        self.runner = Runner(self.journal, self.work, "migrateur")
        self.run = self.enterContext(mock.patch("runner.subprocess.run", side_effect=AssertionError("Commande inattendue")))

    def test_only_kinit_gets_user_secret_and_cache_is_destroyed(self):
        self.run.side_effect = [result(stdout=USER_SECRET), result(),
                                result(1, stderr="tree connect failed: NT_STATUS_ACCESS_DENIED"), result(), result()]
        montage.check_user(self.runner, "julien.morel", "Commercial", "Compta")
        calls = self.run.call_args_list
        self.assertEqual(len(calls), 5)
        for index, call in enumerate(calls):
            argv = call.args[0]
            env = call.kwargs["env"]
            self.assertIn("KRB5CCNAME=FILE:/tmp/krb5cc_julien.morel", argv)
            self.assertNotIn("LAB_USER_PASSWORD", env)
            self.assertNotIn("LAB_ADMIN_PASSWORD", env)
            self.assertEqual(env.get("PASSWD"), USER_SECRET if index == 0 else None)
            for secret in (USER_SECRET, ADMIN_SECRET):
                self.assertFalse(any(secret in argument for argument in argv))
                self.assertNotIn(secret, self.journal.getvalue())
        self.assertIn("--preserve-env=PASSWD", calls[0].args[0])
        self.assertIn("julien.morel@PME.LAN", calls[0].args[0])
        for call, share in zip(calls[1:4], ("Commercial", "Compta", "Commun")):
            self.assertIn("--use-kerberos=required", call.args[0])
            self.assertIn(f"//fichiers.pme.lan/{share}", call.args[0])
        self.assertTrue(any("kdestroy" in arg for arg in calls[-1].args[0]))
        self.assertTrue(all(check["ok"] for check in self.runner.checks))

    def test_failed_kinit_skips_smb_and_cleans_up_cache(self):
        self.run.side_effect = [result(1, stderr="kinit: Password incorrect"), result()]
        montage.check_user(self.runner, "julien.morel", "Commercial", "Compta")
        self.assertEqual(self.run.call_count, 2)
        self.assertFalse(self.runner.checks[0]["ok"])
        self.assertTrue(any("kdestroy" in arg for arg in self.run.call_args.args[0]))

    def test_timeout_remains_a_failed_smb_check_and_cache_is_destroyed(self):
        self.run.side_effect = [result(), result(), subprocess.TimeoutExpired("smbclient", 30), result(), result()]
        montage.check_user(self.runner, "julien.morel", "Commercial", "Compta")
        self.assertEqual([check["ok"] for check in self.runner.checks], [True, True, False, True, True])
        self.assertTrue(any("kdestroy" in arg for arg in self.run.call_args.args[0]))

    def container(self):
        return {
            "State": {"Running": True}, "ImageName": f"localhost/{montage.IMAGE}:latest",
            "Config": {"Hostname": montage.NAME},
            "NetworkSettings": {"Networks": {montage.NETWORK: {
                "IPAddress": montage.IP, "MacAddress": "12:34:56:78:9a:bc",
            }}},
        }

    def inventory_path(self):
        path = self.work / "inventaire.json"
        path.write_text(json.dumps(extract_inventory(FIXTURE.read_bytes())), encoding="utf-8")
        return path

    def test_refaire_recreates_owned_container_and_checks_all_four_departments(self):
        shares = {"camille.petit": "Commercial", "antoine.dubois": "Compta",
                  "thomas.leclerc": "Direction", "hugo.leroy": "Technique"}

        def command(args, **kwargs):
            if "exists" in args or "rm" in args or "run" in args:
                return result()
            if "inspect" in args:
                return result(stdout=str(montage.MEMORY) if "--format" in args else json.dumps([self.container()]))
            if "arping" in args:
                return result(stdout=f"Unicast reply from {montage.IP} [12:34:56:78:9a:bc]\n")
            if any("xmllint --noout -" in arg for arg in args):
                ET.parse(args[-1])
                return result()
            if "dig" in args:
                return result(stdout=montage.FILES_IP + "\n")
            if "smbclient" in args:
                cache = next(arg for arg in args if arg.startswith("KRB5CCNAME="))
                login = cache.split("krb5cc_")[1]
                share = next(arg for arg in args if arg.startswith("//")).rsplit("/", 1)[1]
                if share not in {shares[login], "Commun"}:
                    return result(1, stderr="tree connect failed: NT_STATUS_ACCESS_DENIED")
                return result()
            if any("kinit" in arg or "kdestroy" in arg for arg in args):
                return result()
            raise AssertionError(args)

        self.run.side_effect = command
        with mock.patch.object(montage, "INVENTORY", self.inventory_path()):
            montage.run_e8(self.runner, refaire=True)
        self.assertTrue(all(check["ok"] for check in self.runner.checks), self.runner.checks)
        self.assertEqual(len(self.runner.artefacts), 3)
        args = [call.args[0] for call in self.run.call_args_list]
        self.assertEqual(sum("smbclient" in argv for argv in args), 12)
        self.assertEqual(sum(any("kdestroy" in part for part in argv) for argv in args), 4)
        created = next(argv for argv in args if "run" in argv)
        removed = next(argv for argv in args if "rm" in argv)
        self.assertLess(args.index(removed), args.index(created))
        for option, value in (("--name", "poste-test"), ("--memory", "256m"), ("--dns", "10.50.0.20"),
                              ("--ip", "10.50.0.31"), ("--network", noms.NETWORK)):
            self.assertEqual(created[created.index(option) + 1], value)
        self.assertNotIn("--privileged", created)
        self.assertTrue(any("Montage CIFS réel non testé" in check["detail"] for check in self.runner.checks))

    def test_refaire_does_not_remove_container_with_foreign_mounts(self):
        info = self.container()
        info["Mounts"] = [{"Source": "/foreign", "Destination": "/foreign"}]
        self.run.side_effect = [result(), result(stdout=json.dumps([info]))]
        with mock.patch.object(montage, "INVENTORY", self.inventory_path()):
            montage.run_e8(self.runner, refaire=True)
        self.assertEqual(self.run.call_count, 2)
        self.assertFalse(self.runner.checks[-1]["ok"])


if __name__ == "__main__":
    unittest.main()
