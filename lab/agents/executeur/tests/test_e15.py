from hashlib import sha256
import json
from pathlib import Path
import subprocess
from unittest.mock import patch

import executer
import conservation as e15
from test_executeur import OfflineTest, SECRET
from common import noms

SOURCE = "/srv/labo/other disk.qcow2"
GO = {"decision": "go", "approuve_par": "Élodie Martin", "date": "2026-12-15"}


class E15Test(OfflineTest):
    def setUp(self):
        super().setUp()
        self.report = self.root / "E15" / "conservation.md"
        self.report.parent.mkdir()
        self.decision = self.root / e15.DECISION.name
        self.decision.write_text(json.dumps(GO))
        self.enterContext(patch.object(e15, "DECISION", self.decision))
        self.enterContext(patch("runner.subprocess.run", side_effect=self.command))
        self.commands, self.files = [], {}
        self.state = "shut off"
        self.available = 13_000_000_000
        self.disks = f"file disk vda {SOURCE}\nfile cdrom sda -\n"
        self.description = None
        self.matches = self.embedded = self.running = True

    def command(self, args, **kwargs):
        self.commands.append(args)
        self.assertNotIn(SECRET, " ".join(args))
        self.assertFalse({"snapshot-delete", "snapshot-revert", "destroy", "undefine", "start"}.intersection(args))
        for arg in args:
            if arg.startswith("/srv/labo"):
                self.assertEqual(arg, SOURCE)
                self.assertTrue(args[2] in ("stat", "sha256sum") or (args[2] == "cp" and args[-2] == SOURCE))
        output = ""
        if args[:3] == e15.VIRSH:
            action = args[3]
            if action == "domstate":
                output = self.state
            elif action == "domblklist":
                output = self.disks
            elif action == "snapshot-list":
                output = "avant-arret\n" + ("avant-retrait\n" if self.description is not None else "")
            elif action == "snapshot-create-as":
                self.assertIsNone(self.description)
                self.description = args[6]
            elif action == "snapshot-dumpxml":
                output = f"<domainsnapshot><description>{self.description}</description></domainsnapshot>"
            elif action == "dumpxml":
                output = "<domain/>"
            else:
                self.fail(args)
        elif args[0] == "df":
            self.assertEqual(args, ["df", "-B1", "--output=avail", "/srv/donnees"])
            output = f"Avail\n{self.available}\n"
        elif "inspect" in args:
            output = json.dumps([{"State": {"Running": self.running}}])
        elif "backup" in args:
            self.assertEqual(kwargs["env"]["PASSWD"], SECRET)
        elif "find" in args:
            output = "backup.tar.bz2\n"
        elif args[2] == "stat":
            output = "11000000000" if args[-1] == SOURCE else "42"
        elif args[2] == "sha256sum":
            name = Path(args[-1]).name
            if args[-1] == SOURCE or name == f"{noms.VM}.qcow2":
                self.assertEqual(kwargs["timeout"], 3600)
                if self.matches:
                    name = "disk"
            output = f"{sha256(name.encode()).hexdigest()}  {args[-1]}\n"
        elif args[2:4] == ["tar", "-tjf"]:
            output = "sam.ldb\n"
        elif args[2] == "cp":
            self.assertEqual(kwargs["timeout"], 3600)
        elif args[2] == "qemu-img":
            self.assertEqual(args[3:6], ["info", "-U", "--output=json"])
            output = json.dumps({"snapshots": [{"name": "avant-retrait"}] if self.embedded else []})
        elif args[2] == "install":
            self.assertEqual(args[3:5], ["-m", "600"])
            self.files[Path(args[-1])] = Path(args[-2]).read_text(encoding="utf-8")
        elif args[2] not in ("mkdir", "podman"):
            self.fail(args)
        return subprocess.CompletedProcess(args, 0, output, "")

    def test_approval_before_commands(self):
        self.decision.unlink()
        for data in (None, "{", {"decision": "no-go"}, {"decision": "GO"}, {"date": "2026-02-29"},
                     {"approuve_par": "A\nB"}):
            with self.subTest(data=data):
                if data is not None:
                    self.decision.write_text(data if isinstance(data, str) else json.dumps(GO | data))
                self.runner.checks.clear()
                e15.run_e15(self.runner, refaire=False)
                self.assertEqual([(c["nom"], c["ok"]) for c in self.runner.checks],
                                 [("Accord écrit pour le retrait de DC01", False)])
                self.assertFalse(self.commands)

    def failed(self):
        e15.run_e15(self.runner, refaire=False)
        self.assertFalse(self.runner.checks[-1]["ok"])
        self.assertFalse(self.report.exists())

    def test_running_dc01(self):
        self.state = "running"
        self.failed()
        self.assertEqual(len(self.commands), 1)

    def test_password_missing(self):
        self.runner.password = None
        self.failed()
        self.assertFalse(self.commands)

    def test_stopped_container(self):
        self.running = False
        self.failed()
        self.assertIn("inspect", self.commands[-1])

    def test_multiple_disks(self):
        self.disks += "file disk vdb /second\n"
        self.failed()
        self.assertIn("domblklist", self.commands[-1])

    def test_space(self):
        self.available -= 1
        self.failed()
        self.assertEqual(self.commands[-1][0], "df")

    def test_foreign_snapshot(self):
        self.description = "other"
        self.failed()
        self.assertIn("snapshot-dumpxml", self.commands[-1])

    def test_hash_mismatch(self):
        self.matches = False
        self.failed()
        self.assertIn("diffèrent", self.runner.checks[-1]["detail"])

    def test_missing_internal_snapshot(self):
        self.embedded = False
        self.failed()
        self.assertIn("qemu-img", self.commands[-1])

    def test_reuse(self):
        self.description = "unforest E15 earlier"
        self.decision.write_text(json.dumps(GO | {"periode_observation_minutes": "ignored"}))
        e15.run_e15(self.runner, refaire=True)
        self.assertTrue(self.report.exists())
        self.assertFalse(any("snapshot-create-as" in cmd for cmd in self.commands))

    def test_registered_cold_copy_and_manifest(self):
        self.assertIs(executer.RUNBOOKS["E15"], e15.run_e15)
        e15.run_e15(self.runner, refaire=False)
        self.assertTrue(all(c["ok"] for c in self.runner.checks), self.runner.checks)
        directory = Path(self.runner.artefacts[0]["chemin"]).parent
        self.assertEqual(directory.parent, Path("/srv/donnees/unforest-conservation"))
        self.assertRegex(directory.name, r"^E15-\d{8}T\d{6}\.\d+Z$")
        self.assertIn(["sudo", "-n", "mkdir", "-m", "700", "--", str(directory)], self.commands)
        create = next(cmd for cmd in self.commands if "snapshot-create-as" in cmd)
        self.assertEqual(create[4:], [f"{noms.VM}", "avant-retrait", self.description, "--atomic"])
        self.assertTrue(self.description.startswith("unforest E15"))
        index = self.commands.index(["sudo", "-n", "cp", "--sparse=always", "--", SOURCE,
                                     str(directory / f"{noms.VM}.qcow2")])
        self.assertLess(self.commands.index(create), index)
        for offset in (-1, 1):
            self.assertIn("domstate", self.commands[index + offset])
        names = ["dc02-online.tar.bz2", f"{noms.VM}.qcow2", "dc01.xml", "avant-retrait.xml"]
        expected = "".join(f"{sha256(key.encode()).hexdigest()}  {name}\n"
                           for key, name in zip([names[0], "disk", *names[2:]], names))
        self.assertEqual(self.files[directory / "SHA256SUMS"], expected)
        self.assertEqual(self.files[directory / "dc01.xml"], "<domain/>")
        self.assertIn(self.description, self.files[directory / "avant-retrait.xml"])
        report = self.report.read_text(encoding="utf-8")
        for value in [*names, "SHA256SUMS", str(directory), GO["approuve_par"], GO["date"], "42 octets"]:
            self.assertIn(value, report)
        self.assertNotIn(SECRET, self.journal.getvalue() + report)
