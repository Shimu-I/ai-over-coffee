import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from aoc import config


class EnvFileTests(unittest.TestCase):
    def test_parse_handles_comments_quotes_and_blank_lines(self):
        got = config.parse_env_text('# c\n\nA=1\nB = "two words"\nC=\'x\'\nBROKEN\n=nokey\nD=a=b\n')
        self.assertEqual(got, {"A": "1", "B": "two words", "C": "x", "D": "a=b"})

    def test_load_env_never_overrides_real_environment(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "env"
            f.write_text("AOC_TEST_A=from_file\nAOC_TEST_B=from_file\n")
            with mock.patch.dict(os.environ, {"AOC_ENV_FILE": str(f), "AOC_TEST_A": "from_shell"}):
                os.environ.pop("AOC_TEST_B", None)
                config.load_env(Path(d))
                self.assertEqual(os.environ["AOC_TEST_A"], "from_shell")
                self.assertEqual(os.environ["AOC_TEST_B"], "from_file")

    def test_env_file_lookup_order(self):
        with tempfile.TemporaryDirectory() as d:
            root, home = Path(d) / "proj", Path(d) / "home"
            root.mkdir()
            with mock.patch.dict(os.environ, {"HOME": str(home)}):
                os.environ.pop("AOC_ENV_FILE", None)
                (root / ".env").write_text("X=1\n")
                self.assertEqual(config.env_file(root), root / ".env")
                cfgdir = home / ".config" / "ai-over-coffee"
                cfgdir.mkdir(parents=True)
                (cfgdir / "env").write_text("X=2\n")
                self.assertEqual(config.env_file(root), cfgdir / "env")       # private home copy wins
                os.environ["AOC_ENV_FILE"] = str(Path(d) / "custom")
                self.assertEqual(config.env_file(root), Path(d) / "custom")   # explicit wins over all

    def test_new_env_file_goes_to_home_when_project_drive_cannot_keep_secrets(self):
        with tempfile.TemporaryDirectory() as d:
            root, home = Path(d) / "proj", Path(d) / "home"
            root.mkdir()
            with mock.patch.dict(os.environ, {"HOME": str(home)}), \
                 mock.patch.object(config, "perms_supported", return_value=False):
                os.environ.pop("AOC_ENV_FILE", None)
                self.assertEqual(config.env_file(root), home / ".config" / "ai-over-coffee" / "env")
            with mock.patch.dict(os.environ, {"HOME": str(home)}), \
                 mock.patch.object(config, "perms_supported", return_value=True):
                os.environ.pop("AOC_ENV_FILE", None)
                self.assertEqual(config.env_file(root), root / ".env")

    def test_privacy_check(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "env"
            with mock.patch.dict(os.environ, {"AOC_ENV_FILE": str(f)}):
                self.assertIsNone(config.env_file_is_private())
                f.write_text("A=1\n")
                f.chmod(0o644)
                self.assertFalse(config.env_file_is_private())
                f.chmod(0o600)
                self.assertTrue(config.env_file_is_private())

    def test_perms_supported_true_on_a_normal_folder(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertTrue(config.perms_supported(Path(d)))


class DefaultsTests(unittest.TestCase):
    def test_missing_keys_fall_back_to_defaults_and_overrides_win(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "config").mkdir()
            (root / "config" / "config.yaml").write_text("schedule:\n  timezone: Europe/London\n")
            cfg = config.load_config(root)
            self.assertEqual(cfg["schedule"]["timezone"], "Europe/London")
            self.assertEqual(cfg["schedule"]["edition_time"], "06:30")          # untouched default
            self.assertEqual(cfg["edition"]["headlines_max"], 5)                # whole section missing in file
            (root / "config" / "config.local.yaml").write_text("edition:\n  headlines_max: 3\n")
            self.assertEqual(config.load_config(root)["edition"]["headlines_max"], 3)
            self.assertEqual(config.load_config(root)["edition"]["research_max"], 3)


if __name__ == "__main__":
    unittest.main()
