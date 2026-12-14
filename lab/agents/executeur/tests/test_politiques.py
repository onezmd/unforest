from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(HERE), str(HERE.parent)]
import politiques  # noqa: E402


class PolicyTests(unittest.TestCase):
    def test_same_files_reports_missing_extra_and_changed(self):
        ok, _ = politiques.same_files({"a": "1", "b": "2"}, {"a": "1", "b": "2"})
        self.assertTrue(ok)
        ok, detail = politiques.same_files({"a": "1", "b": "2"}, {"a": "9", "c": "3"})
        self.assertFalse(ok)
        for word in ("manquants : b", "en trop : c", "différents : a"):
            self.assertIn(word, detail)
        self.assertFalse(politiques.same_files({}, {})[0])  # an empty copy never passes

    def test_timespans_from_the_inventory(self):
        self.assertEqual(politiques.days("42.00:00:00"), 42)
        self.assertEqual(politiques.days("00:00:00"), 0)
        self.assertEqual(politiques.minutes("00:15:00"), 15)
        self.assertEqual(politiques.minutes("1.02:30:00"), 150)

    def test_compare_and_set_flags_cover_every_setting(self):
        expected = {"Minimum password length": "12", "Password history length": "0"}
        diff, _ = politiques.compare(expected, {"Minimum password length": "7", "Password history length": "0"})
        self.assertEqual(diff, {"Minimum password length": ("7", "12")})
        self.assertTrue(set(politiques.SET_FLAGS) >= {
            "Password complexity", "Password history length", "Minimum password length",
            "Minimum password age (days)", "Maximum password age (days)", "Account lockout duration (mins)",
            "Account lockout threshold (attempts)", "Reset account lockout after (mins)"})


if __name__ == "__main__":
    unittest.main()
