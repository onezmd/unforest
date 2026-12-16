from hashlib import sha256
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import patch

import executer
import retour_arriere as rollback
from test_executeur import OfflineTest, REPL_TEXT, SECRET
from common import noms


IMAGE_ID = "b" * 64
DIGEST = "a" * 64


class E12Test(OfflineTest):
    def setUp(self):
        super().setUp()
        self.runner.out.joinpath("E12").mkdir()
        self.commands = []
        self.installed = {}
        self.snapshot = False
        self.dc01_state = "running"
        self.stopped_container = None
        self.fail_files_tar = False
        self.fail_verifier = False
        self.enterContext(patch("runner.subprocess.run", side_effect=self.command))

    def command(self, args, **kwargs):
        self.commands.append(args)
        output, code = "", 0
        if args[0] == "df":
            output = f"Avail\n{rollback.MIN_FREE}\n"
        elif args[:3] == rollback.VIRSH:
            action = args[3]
            if action == "domstate":
                output = self.dc01_state + "\n"
            elif action == "snapshot-list":
                output = "source-propre\navant-fsmo\n" + ("avant-arret\n" if self.snapshot else "")
            elif action == "snapshot-create-as":
                self.assertFalse(self.snapshot)
                self.snapshot = True
            elif action == "snapshot-delete":
                self.assertTrue(self.snapshot)
                self.snapshot = False
            elif action == "dumpxml":
                output = f"<domain><name>{noms.VM}</name></domain>\n"
        elif args[:5] == [*rollback.PODMAN, "container", "inspect"]:
            output = json.dumps([{"State": {"Running": args[-1] != self.stopped_container}}])
        elif "backup" in args:
            self.assertEqual(kwargs["env"]["PASSWD"], SECRET)
            self.assertNotIn(SECRET, " ".join(args))
        elif "find" in args:
            output = "samba-backup-2026.tar.bz2\n"
        elif "showrepl" in args:
            output = REPL_TEXT
        elif args[:4] == [*rollback.PODMAN, "commit"]:
            output = IMAGE_ID + "\n"
        elif args[2] == "sha256sum":
            output = f"{DIGEST}  {args[-1]}\n"
        elif args[2] == "stat":
            output = "42\n"
        elif args[2:4] in (["tar", "-tf"], ["tar", "-tjf"]):
            output = "sample-file\n"
        elif args[2:4] == ["tar", "--xattrs"] and args[-1] == "fichiers" and self.fail_files_tar:
            code = 2
        elif args[2] == "nft":
            output = "table inet filter {}\n"
        elif args[2] == "install":
            self.installed[Path(args[-1]).name] = (args[4], Path(args[-2]).read_text(encoding="utf-8"))
        elif args[-1] == "--verifier" and self.fail_verifier:
            code = 1
        return subprocess.CompletedProcess(args, code, output, "")

    def test_registered_runbook_saves_verified_artifacts_in_order(self):
        self.assertIs(executer.RUNBOOKS["E12"], rollback.run_e12)
        with patch.object(executer, "OUT", self.root), redirect_stdout(io.StringIO()):
            step = {"id": "E12", "agent": "retour-arriere", "titre": "Instantané final avant arrêt"}
            self.assertEqual(executer.execute(step, {}, refaire=False, rapport=False), 0)
        result = json.loads((self.root / "E12" / "resultat.json").read_text())
        self.assertTrue(all(check["ok"] for check in result["checks"]))
        self.assertEqual([check["nom"] for check in result["checks"][:5]], [
            "Espace libre sur /srv/labo", "DC01 en cours d’exécution", "Conteneur dc02 en service",
            "Conteneur fichiers en service", "Identifiants Samba",
        ])
        self.assertIn("Restauration testée à sec", [check["nom"] for check in result["checks"]])
        image_check = next(check for check in result["checks"] if check["nom"] == "Image fichiers consignée")
        self.assertIn(IMAGE_ID, image_check["detail"])

        snapshot = next(args for args in self.commands if "snapshot-create-as" in args)
        items = result["artefacts"]
        backup_dir = Path(items[0]["chemin"]).parent
        stamp = backup_dir.name.removeprefix("E12-")
        self.assertEqual(backup_dir, rollback.BACKUPS / f"E12-{stamp}")
        self.assertEqual(snapshot, [*rollback.VIRSH, "snapshot-create-as", rollback.VM, "avant-arret",
                                    f"unforest E12 before stopping DC01 {stamp}"])
        self.assertEqual([Path(item["chemin"]).name for item in items], [
            "dc02-online.tar.bz2", "dc02-data.tar", "fichiers-data.tar", "dc01.xml", "nft-ruleset.txt",
            "restaurer.sh", "go-nogo.md", "go-nogo.md",
        ])
        self.assertEqual(items[0]["sha256"], DIGEST)
        self.assertEqual(items[0]["octets"], 42)
        self.assertEqual(self.installed["dc01.xml"][0], "600")
        self.assertEqual(self.installed["nft-ruleset.txt"][0], "600")
        self.assertEqual(self.installed["restaurer.sh"][0], "700")
        report_path = self.root / "E12" / "go-nogo.md"
        report = report_path.read_bytes()
        self.assertEqual(report.decode(), self.installed["go-nogo.md"][1])
        self.assertIn(f"42 octets, SHA-256 `{DIGEST[:12]}`", report.decode())
        self.assertEqual(items[-1], {"chemin": str(report_path), "sha256": sha256(report).hexdigest(),
                                     "octets": len(report)})

        script = str(backup_dir / "restaurer.sh")
        ordered_commands = [
            snapshot,
            [*rollback.VIRSH, "snapshot-list", rollback.VM, "--name"],
            ["sudo", "-n", "mkdir", "-m", "700", "--", str(backup_dir)],
            next(args for args in self.commands if "online" in args),
            ["sudo", "-n", "tar", "-tjf", str(backup_dir / "dc02-online.tar.bz2")],
            [*rollback.PODMAN, "stop", "-t", "20", "dc02"],
            [*rollback.PODMAN, "start", "dc02"],
            ["sudo", "-n", "tar", "-tf", str(backup_dir / "dc02-data.tar")],
            [*rollback.PODMAN, "stop", "-t", "20", "fichiers"],
            ["sudo", "-n", "tar", *rollback.TAR_METADATA, "-cf", str(backup_dir / "fichiers-data.tar"),
             "-C", "/srv/labo", "fichiers"],
            [*rollback.PODMAN, "start", "fichiers"],
            ["sudo", "-n", "tar", "-tf", str(backup_dir / "fichiers-data.tar")],
            [*rollback.PODMAN, "exec", "fichiers", "wbinfo", "-t"],
            [*rollback.PODMAN, "commit", "fichiers", f"localhost/{noms.IMAGE_FICHIERS}:e12-{stamp}"],
            [*rollback.VIRSH, "dumpxml", rollback.VM],
            ["sudo", "-n", "nft", "list", "ruleset"],
            ["sudo", "-n", "bash", "-n", script],
            ["sudo", "-n", "bash", script, "--verifier"],
        ]
        offset = 0
        for args in ordered_commands:
            offset = self.commands.index(args, offset) + 1

    def test_existing_snapshot_stops_before_any_change(self):
        self.snapshot = True
        rollback.run_e12(self.runner, refaire=False)
        self.assertEqual(len(self.commands), 7)
        self.assertEqual(self.commands[-1], [*rollback.VIRSH, "snapshot-list", rollback.VM, "--name"])
        self.assertEqual(self.runner.checks[-1]["nom"], "Disponibilité du nom d’instantané")
        self.assertFalse(self.runner.checks[-1]["ok"])
        self.assertEqual(self.runner.artefacts, [])

    def test_refaire_deletes_then_recreates_snapshot(self):
        self.snapshot = True
        rollback.run_e12(self.runner, refaire=True)
        actions = [args[3] for args in self.commands if args[:3] == rollback.VIRSH]
        self.assertEqual(actions, ["domstate", "snapshot-list", "snapshot-delete", "snapshot-create-as",
                                   "snapshot-list", "dumpxml"])
        self.assertTrue(all(check["ok"] for check in self.runner.checks))

    def test_dc01_shut_off_stops_before_container_checks(self):
        self.dc01_state = "shut off"
        rollback.run_e12(self.runner, refaire=False)
        self.assertEqual(len(self.commands), 2)
        self.assertEqual(self.commands[-1], [*rollback.VIRSH, "domstate", rollback.VM])
        self.assertFalse(self.runner.checks[-1]["ok"])

    def test_stopped_dc02_stops_before_checking_fichiers(self):
        self.stopped_container = "dc02"
        rollback.run_e12(self.runner, refaire=False)
        self.assertEqual(len(self.commands), 4)
        self.assertEqual(self.commands[-1], [*rollback.PODMAN, "container", "inspect", "dc02"])
        self.assertFalse(self.runner.checks[-1]["ok"])

    def test_missing_password_stops_before_snapshot_lookup(self):
        self.runner.password = None
        rollback.run_e12(self.runner, refaire=False)
        self.assertEqual(len(self.commands), 6)
        self.assertEqual(self.runner.checks[-1]["nom"], "Identifiants Samba")
        self.assertFalse(self.runner.checks[-1]["ok"])

    def test_fichiers_restarts_even_when_tar_fails(self):
        self.fail_files_tar = True
        with self.assertRaisesRegex(RuntimeError, "Code 2"):
            rollback.run_e12(self.runner, refaire=False)
        stop, tar, start = self.commands[-3:]
        self.assertEqual(stop, [*rollback.PODMAN, "stop", "-t", "20", "fichiers"])
        self.assertEqual(tar[3:7], rollback.TAR_METADATA)
        self.assertEqual(start, [*rollback.PODMAN, "start", "fichiers"])
        self.assertTrue(self.runner.checks[-1]["ok"])
        self.assertNotIn("go-nogo.md", self.installed)

    def test_failed_verifier_blocks_the_report(self):
        report = self.root / "E12" / "go-nogo.md"
        report.write_text("Previous run\n", encoding="utf-8")
        self.snapshot = True
        self.fail_verifier = True
        rollback.run_e12(self.runner, refaire=True)
        self.assertEqual(self.runner.checks[-1]["nom"], "Restauration testée à sec")
        self.assertFalse(self.runner.checks[-1]["ok"])
        self.assertNotIn("go-nogo.md", self.installed)
        self.assertFalse(report.exists())


class RestoreScriptTest(unittest.TestCase):
    def test_restore_syntax_and_dry_run_against_local_fixtures(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        archives = []
        for name in ("dc02-online.tar.bz2", "dc02-data.tar", "fichiers-data.tar"):
            path = root / name
            mode = "w:bz2" if name.endswith(".bz2") else "w"
            with tarfile.open(path, mode) as archive:
                entry = tarfile.TarInfo("fixture.txt")
                entry.size = 4
                archive.addfile(entry, io.BytesIO(b"test"))
            archives.append({"chemin": str(path), "sha256": sha256(path.read_bytes()).hexdigest()})

        description = "unforest E12 before stopping DC01 test-stamp"
        script = root / "restaurer.sh"
        contents = rollback.restore_e12_script("test-stamp", description, archives)
        self.assertIn('if [[ "${1:-}" == --verifier ]]; then', contents)
        self.assertIn(f"snapshot-revert {noms.VM} avant-arret --running", contents)
        self.assertIn("restore_data dc02 /srv/labo/dc02", contents)
        self.assertIn("restore_data fichiers /srv/labo/fichiers", contents)
        script.write_text(contents, encoding="utf-8")
        syntax = subprocess.run(["bash", "-n"], input=contents, capture_output=True, text=True, timeout=5)
        self.assertEqual(syntax.returncode, 0, syntax.stderr)

        virsh = root / "virsh"
        virsh.write_text(f'#!/bin/bash\n[[ "$*" == "-c qemu:///system snapshot-dumpxml {noms.VM} avant-arret" ]] || exit 99\n'
                         'printf \'<domainsnapshot><description>%s</description></domainsnapshot>\\n\' "$TEST_DESCRIPTION"\n')
        podman = root / "podman"
        podman.write_text("#!/bin/bash\nexit 99\n")
        virsh.chmod(0o700)
        podman.chmod(0o700)
        env = {**os.environ, "PATH": f"{root}:{os.environ['PATH']}", "TEST_DESCRIPTION": description}
        command = ["bash", str(script), "--verifier"]
        valid = subprocess.run(command, env=env, capture_output=True, text=True, timeout=5)
        self.assertEqual(valid.returncode, 0, valid.stderr)
        self.assertEqual(valid.stdout.splitlines(), [f"{Path(item['chemin']).name}: OK" for item in archives])
        wrong_snapshot = subprocess.run(command, env={**env, "TEST_DESCRIPTION": "another run"},
                                        capture_output=True, text=True, timeout=5)
        self.assertEqual(wrong_snapshot.returncode, 1)
        self.assertIn("snapshot does not match", wrong_snapshot.stderr)
        (root / "fichiers-data.tar").write_bytes(b"corrupt")
        corrupt = subprocess.run(command, env=env, capture_output=True, text=True, timeout=5)
        self.assertEqual(corrupt.returncode, 1)
        self.assertIn("fichiers-data.tar: FAILED", corrupt.stdout)


if __name__ == "__main__":
    unittest.main()
