from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import MagicMock, patch

HERE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(HERE)]
import failles  # noqa: E402


class DrawTests(unittest.TestCase):
    def test_same_seed_same_draw(self):
        self.assertEqual(failles.draw(7, 6), failles.draw(7, 6))
        self.assertNotEqual(failles.draw(7, 6), failles.draw(8, 6))

    def test_account_failles_get_distinct_decoys(self):
        plan = failles.draw(3, len(failles.CATALOG))
        logins = [login for _, login in plan if login]
        self.assertEqual(len(logins), len(set(logins)))
        self.assertTrue(all(login in failles.DECOYS for login in logins))
        self.assertTrue(all((login is not None) == failles.CATALOG[f][1] for f, login in plan))

    def test_count_bounds(self):
        with self.assertRaises(ValueError):
            failles.draw(1, 0)
        with self.assertRaises(ValueError):
            failles.draw(1, len(failles.CATALOG) + 1)

    def test_expected_objects_match_auditor_names(self):
        self.assertEqual(failles.expected_object("F12", None), "Guest")
        self.assertEqual(failles.expected_object("F1", "c.lambert"), "c.lambert")
        self.assertTrue(failles.expected_object("F7", None).endswith("Groups/Groups.xml"))

    def test_decoy_password_policy(self):
        password = failles.decoy_password()
        self.assertEqual(len(password), 24)
        self.assertTrue(any(c.isupper() for c in password) and any(c.isdigit() for c in password))

    def test_gpp_value_is_random_not_a_password(self):
        self.assertNotEqual(failles.gpp_xml("a"), failles.gpp_xml("a"))
        self.assertIn('cpassword="', failles.gpp_xml("a"))


class SowTests(unittest.TestCase):
    def lab(self):
        lab = MagicMock()
        lab.say = MagicMock()
        return lab

    def test_refuses_when_already_sown(self):
        with self.assertRaises(ValueError):
            failles.semer(self.lab(), 1, 2, make_rollback=lambda: "/srv/labo/sauvegardes/x",
                          key_reader=lambda: {"failles": []}, key_writer=MagicMock())

    def test_failure_midway_undoes_in_reverse_and_writes_no_key(self):
        calls = []

        def apply(lab, faille, login, undo):
            if len(undo) == 2:
                raise RuntimeError("panne")
            undo.append({"action": faille})
            return True

        writer = MagicMock()
        with patch.object(failles, "apply_faille", side_effect=apply), \
                patch.object(failles, "undo_action", side_effect=lambda lab, a: calls.append(a["action"])):
            with self.assertRaises(RuntimeError):
                failles.semer(self.lab(), 5, 4, make_rollback=lambda: "/srv/labo/sauvegardes/x",
                              key_reader=lambda: None, key_writer=writer)
        first, second = [f for f, _ in failles.draw(5, 4)][:2]
        self.assertEqual(calls, [second, first])
        writer.assert_not_called()

    def test_success_writes_key_with_expected_controls(self):
        writer = MagicMock()
        with patch.object(failles, "apply_faille", return_value=True):
            entries = failles.semer(self.lab(), 9, 3, make_rollback=lambda: "/srv/labo/sauvegardes/failles-1",
                                    key_reader=lambda: None, key_writer=writer)
        key = writer.call_args[0][0]
        self.assertEqual(key["point_de_retour"], "/srv/labo/sauvegardes/failles-1")
        self.assertEqual([e["id_controle_attendu"] for e in entries],
                         [failles.CATALOG[f][0] for f, _ in failles.draw(9, 3)])

    def test_key_write_failure_undoes_everything(self):
        writer = MagicMock(side_effect=subprocess.CalledProcessError(1, ["sudo"]))
        with patch.object(failles, "apply_faille", side_effect=lambda lab, f, l, undo: undo.append({"action": f}) or True), \
                patch.object(failles, "undo_all", return_value=[]) as undo:
            with self.assertRaises(RuntimeError):
                failles.semer(self.lab(), 4, 3, make_rollback=lambda: "/srv/labo/sauvegardes/x",
                              key_reader=lambda: None, key_writer=writer)
        self.assertEqual(len(undo.call_args[0][1]), 3)

    def test_unverified_faille_is_an_error(self):
        with patch.object(failles, "apply_faille", return_value=False), \
                patch.object(failles, "undo_all", return_value=[]) as undo:
            with self.assertRaises(RuntimeError):
                failles.semer(self.lab(), 2, 1, make_rollback=lambda: "/srv/labo/sauvegardes/x",
                              key_reader=lambda: None, key_writer=MagicMock())
        undo.assert_called_once()

    def test_undo_all_keeps_going(self):
        seen = []

        def undo(lab, action):
            seen.append(action["action"])
            if action["action"] == "b":
                raise RuntimeError("non")

        with patch.object(failles, "undo_action", side_effect=undo):
            errors = failles.undo_all(MagicMock(), [{"action": "a"}, {"action": "b"}, {"action": "c"}])
        self.assertEqual(seen, ["c", "b", "a"])
        self.assertEqual(errors, ["b: non"])


class ApplyTests(unittest.TestCase):
    def test_uac_flag_on_new_decoy(self):
        lab = MagicMock()
        lab.account.return_value = None
        lab.uac.side_effect = [512, 512 | 0x400000]
        undo = []
        with patch.object(failles, "create_user") as create:
            self.assertTrue(failles.apply_faille(lab, "F1", "j.perrin", undo))
        create.assert_called_once()
        self.assertEqual(create.call_args.args[1], "j.perrin")
        lab.set_uac.assert_called_once_with("j.perrin", 512 | 0x400000)
        self.assertEqual(undo, [{"action": "supprimer_compte", "login": "j.perrin"}])
        lab.runner.add_secret.assert_called_once()

    def test_existing_account_is_never_reused(self):
        lab = MagicMock()
        lab.account.return_value = {"dn": ["CN=x"]}
        with self.assertRaises(ValueError):
            failles.apply_faille(lab, "F3", "julien.morel", [])

    def test_policy_saves_previous_values(self):
        lab = MagicMock()
        lab.password_settings.side_effect = [
            {"minimum password length": "12", "account lockout threshold (attempts)": "5"},
            {"minimum password length": "7", "account lockout threshold (attempts)": "0"}]
        undo = []
        self.assertTrue(failles.apply_faille(lab, "F9", None, undo))
        self.assertEqual(undo, [{"action": "politique_mdp", "longueur": 12, "seuil": 5}])


class GradeTests(unittest.TestCase):
    def test_score(self):
        key = {"failles": [
            {"faille": "F1", "id_controle_attendu": "asrep", "objet": "c.lambert"},
            {"faille": "F12", "id_controle_attendu": "invite_actif", "objet": "Guest"}]}
        constats = {"constats": [{"id": "asrep", "objet": "C.Lambert"}, {"id": "spn", "objet": "old"},
                                 {"id": "politique_mdp", "objet": "politique de mots de passe"}]}
        reference = {"constats": [{"id": "spn", "objet": "old"}]}
        score = failles.noter(key, constats, reference)
        self.assertEqual((score["trouvees"], score["cachees"], score["rappel"]), (1, 2, 0.5))
        self.assertEqual(score["en_trop"], ["politique_mdp · politique de mots de passe"])


class RollbackPointTests(unittest.TestCase):
    def test_parses_last_line(self):
        done = subprocess.CompletedProcess([], 0, "Stopping...\n/srv/labo/sauvegardes/failles-20261216T1200Z\n", "")
        with patch.object(failles.subprocess, "run", return_value=done):
            self.assertEqual(failles.rollback_point(), "/srv/labo/sauvegardes/failles-20261216T1200Z")

    def test_failure_is_an_error(self):
        failed = subprocess.CompletedProcess([], 1, "", "DC01 must be off")
        with patch.object(failles.subprocess, "run", return_value=failed):
            with self.assertRaises(RuntimeError):
                failles.rollback_point()


if __name__ == "__main__":
    unittest.main()
