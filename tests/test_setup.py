import importlib.util
import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


SETUP_PATH = Path(__file__).resolve().parents[1] / "scripts" / "setup.py"
SPEC = importlib.util.spec_from_file_location("macbook_setup", SETUP_PATH)
setup = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(setup)


class SetupRunnerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.home = self.root / "home"
        self.home.mkdir()
        setup.STATE_ROOT = self.root / "runs"
        setup.DRY_RUN = False

    def tearDown(self):
        self.temp.cleanup()

    def test_journal_round_trips_without_secrets(self):
        journal = setup.new_journal()
        setup.save(journal)
        loaded = setup.load(journal["run_id"])
        self.assertEqual(loaded["run_id"], journal["run_id"])
        self.assertEqual(loaded["profile"], "personal-work")
        self.assertNotIn("token", json_text(loaded).lower())

    def test_brewfile_is_the_package_inventory(self):
        self.assertIn("awscli", setup.FORMULAE)
        self.assertIn("node@24", setup.FORMULAE)
        self.assertIn("gh", setup.FORMULAE)
        self.assertIn("iterm2", setup.CASKS)

    def test_dedicated_config_refuses_untracked_file(self):
        journal = setup.new_journal()
        target = self.home / "managed-zshrc"
        target.write_text("# pre-existing user config\n")
        os.chmod(target, 0o644)
        with patch.object(Path, "home", return_value=self.home):
            with self.assertRaises(RuntimeError):
                setup.write_managed_file(journal, "managed-zshrc", target, "# managed config\n")
        self.assertEqual(target.read_text(), "# pre-existing user config\n")

    def test_loader_block_preserves_and_backs_up_existing_zshrc(self):
        journal = setup.new_journal()
        target = self.home / ".zshrc"
        target.write_text("# pre-existing user config\n")
        block = '\n# >>> cielo managed loader >>>\nsource "$HOME/.config/cielo/zshrc"\n'
        with patch.object(Path, "home", return_value=self.home):
            setup.append_managed_block(journal, "zshrc-loader", target, "# >>> cielo managed loader >>>", block)
        record = journal["steps"]["zshrc-loader"]
        self.assertTrue(target.read_text().startswith("# pre-existing user config\n"))
        self.assertIn("cielo managed loader", target.read_text())
        self.assertEqual(Path(record["backup"]).read_text(), "# pre-existing user config\n")
        self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o644)

    def test_managed_config_refuses_to_clobber_untracked_file(self):
        journal = setup.new_journal()
        target = self.home / "existing.conf"
        target.write_text("user data\n")
        with patch.object(Path, "home", return_value=self.home):
            with self.assertRaises(RuntimeError):
                setup.write_managed_file(journal, "config", target, "managed\n")
        self.assertEqual(target.read_text(), "user data\n")

    def test_interrupted_run_is_selected_for_resume(self):
        journal = setup.new_journal()
        journal["status"] = "waiting_manual_action"
        setup.save(journal)
        self.assertEqual(setup.latest_run(), journal["run_id"])

    def test_failed_install_compensates_only_a_new_formula(self):
        journal = setup.new_journal()
        journal["steps"]["formula:gh"] = {"status": "running", "present_before": False}
        with patch.object(setup, "formula_present", side_effect=[True, False]), \
             patch.object(setup, "brew", return_value="/fake/brew"), \
             patch.object(setup, "command") as run_command:
            setup.compensate_running_steps(journal)
        run_command.assert_called_once_with(["/fake/brew", "uninstall", "--formula", "gh"])
        self.assertEqual(journal["steps"]["formula:gh"]["status"], "rolled_back")

    def test_failed_install_does_not_remove_preexisting_formula(self):
        journal = setup.new_journal()
        journal["steps"]["formula:gh"] = {"status": "running", "present_before": True}
        with patch.object(setup, "command") as run_command:
            setup.compensate_running_steps(journal)
        run_command.assert_not_called()
        self.assertEqual(journal["steps"]["formula:gh"]["status"], "failed")


def json_text(value):
    import json

    return json.dumps(value)


if __name__ == "__main__":
    unittest.main()
