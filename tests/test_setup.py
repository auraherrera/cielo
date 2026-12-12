import io
import json
import os
import stat
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from cielo import config, journal as journal_store, packages, rollback, runner, shell, system


class SetupRunnerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.home = self.root / "home"
        self.home.mkdir()
        journal_store.STATE_ROOT = self.root / "runs"

    def tearDown(self):
        self.temp.cleanup()

    def test_journal_round_trips_without_secrets(self):
        run = journal_store.new_journal()
        journal_store.save(run)
        loaded = journal_store.load(run["run_id"])
        self.assertEqual(loaded["run_id"], run["run_id"])
        self.assertEqual(loaded["profile"], "personal-work")
        self.assertNotIn("token", json.dumps(loaded).lower())

    def test_brewfile_is_the_package_inventory(self):
        self.assertIn("awscli", config.FORMULAE)
        self.assertIn("node@24", config.FORMULAE)
        self.assertIn("gh", config.FORMULAE)
        self.assertIn("iterm2", config.CASKS)
        self.assertIn("conductor", config.CASKS)

    def test_conductor_app_paths_include_system_and_user_applications(self):
        with patch.object(Path, "home", return_value=self.home):
            self.assertEqual(system.known_app_paths("conductor"), [
                Path("/Applications/Conductor.app"),
                self.home / "Applications" / "Conductor.app",
            ])

    def test_existing_conductor_app_is_preserved(self):
        run = journal_store.new_journal()
        app = self.home / "Applications" / "Conductor.app"
        app.mkdir(parents=True)
        with patch("cielo.packages.cask_present", return_value=False), \
             patch("cielo.packages.known_app_paths", return_value=[app]), \
             patch("cielo.packages.command") as run_command:
            self.assertTrue(packages.ensure_brew_item(run, "cask", "conductor"))
        run_command.assert_not_called()
        record = run["steps"]["cask:conductor"]
        self.assertTrue(record["external_app_present"])
        self.assertFalse(record["installed_by_run"])
        self.assertIsNone(rollback._rollback_action("cask:conductor", record))

    def test_conductor_install_is_verified_and_owned_by_run(self):
        run = journal_store.new_journal()
        with patch("cielo.packages.cask_present", side_effect=[False, True]), \
             patch("cielo.packages.known_app_paths", return_value=[]), \
             patch("cielo.packages.brew", return_value="/fake/brew"), \
             patch("cielo.packages.command") as run_command, \
             patch("cielo.packages.verify_brew_item") as verify:
            self.assertTrue(packages.ensure_brew_item(run, "cask", "conductor"))
        run_command.assert_called_once_with(["/fake/brew", "install", "--cask", "conductor"])
        verify.assert_called_once_with("cask", "conductor")
        record = run["steps"]["cask:conductor"]
        self.assertTrue(record["installed_by_run"])
        with patch("cielo.rollback.brew", return_value="/fake/brew"):
            self.assertEqual(rollback._rollback_action("cask:conductor", record),
                             ("cask:conductor", ["/fake/brew", "uninstall", "--cask", "conductor"]))

    def test_conductor_cask_verification_checks_for_app(self):
        app = self.home / "Applications" / "Conductor.app"
        with patch("cielo.system.known_app_paths", return_value=[app]):
            with self.assertRaises(RuntimeError):
                system.verify_brew_item("cask", "conductor")
            app.mkdir(parents=True)
            system.verify_brew_item("cask", "conductor")

    def test_dedicated_config_refuses_untracked_file(self):
        run = journal_store.new_journal()
        target = self.home / "managed-zshrc"
        target.write_text("# pre-existing user config\n")
        os.chmod(target, 0o644)
        with patch.object(Path, "home", return_value=self.home):
            with self.assertRaises(RuntimeError):
                shell.write_managed_file(run, "managed-zshrc", target, "# managed config\n")
        self.assertEqual(target.read_text(), "# pre-existing user config\n")

    def test_loader_block_preserves_and_backs_up_existing_zshrc(self):
        run = journal_store.new_journal()
        target = self.home / ".zshrc"
        target.write_text("# pre-existing user config\n")
        block = '\n# >>> cielo managed loader >>>\nsource "$HOME/.config/cielo/zshrc"\n'
        with patch.object(Path, "home", return_value=self.home):
            shell.append_managed_block(run, "zshrc-loader", target, "# >>> cielo managed loader >>>", block)
        record = run["steps"]["zshrc-loader"]
        self.assertTrue(target.read_text().startswith("# pre-existing user config\n"))
        self.assertIn("cielo managed loader", target.read_text())
        self.assertEqual(Path(record["backup"]).read_text(), "# pre-existing user config\n")
        self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o644)

    def test_managed_config_refuses_to_clobber_untracked_file(self):
        run = journal_store.new_journal()
        target = self.home / "existing.conf"
        target.write_text("user data\n")
        with patch.object(Path, "home", return_value=self.home):
            with self.assertRaises(RuntimeError):
                shell.write_managed_file(run, "config", target, "managed\n")
        self.assertEqual(target.read_text(), "user data\n")

    def test_interrupted_run_is_selected_for_resume(self):
        run = journal_store.new_journal()
        run["status"] = "waiting_manual_action"
        journal_store.save(run)
        self.assertEqual(journal_store.latest_run(), run["run_id"])

    def test_failed_install_compensates_only_a_new_formula(self):
        run = journal_store.new_journal()
        run["steps"]["formula:gh"] = {"status": "running", "present_before": False}
        with patch("cielo.runner.formula_present", side_effect=[True, False]), \
             patch("cielo.runner.brew", return_value="/fake/brew"), \
             patch("cielo.runner.command") as run_command:
            runner.compensate_running_steps(run)
        run_command.assert_called_once_with(["/fake/brew", "uninstall", "--formula", "gh"])
        self.assertEqual(run["steps"]["formula:gh"]["status"], "rolled_back")

    def test_failed_install_does_not_remove_preexisting_formula(self):
        run = journal_store.new_journal()
        run["steps"]["formula:gh"] = {"status": "running", "present_before": True}
        with patch("cielo.runner.command") as run_command:
            runner.compensate_running_steps(run)
        run_command.assert_not_called()
        self.assertEqual(run["steps"]["formula:gh"]["status"], "failed")

    def test_managed_file_targets_are_shared_and_resolve_home_at_call_time(self):
        with patch.object(Path, "home", return_value=self.home):
            targets = config.managed_file_targets()
            for key, target in targets.items():
                with self.subTest(key=key):
                    self.assertTrue(target.is_relative_to(self.home))
                    self.assertEqual(runner._managed_file_target(key), target)
                    self.assertEqual(
                        rollback._rollback_action(key, {"changed_by_run": True}),
                        (key, ["RESTORE", str(target)]),
                    )
                    self.assertIsNone(rollback._rollback_action(key, {"changed_by_run": False}))

        other_home = self.root / "other-home"
        with patch.object(Path, "home", return_value=other_home):
            self.assertEqual(config.managed_file_targets()["zshrc-loader"], other_home / ".zshrc")

    def test_rollback_preview_lists_owned_actions_in_reverse_order(self):
        run = journal_store.new_journal()
        run["steps"] = {
            "oh-my-zsh": {"installed_by_run": True},
            "unowned": {},
            "kind-cluster:cielo": {"created_by_run": True},
        }
        output = io.StringIO()
        with patch.object(Path, "home", return_value=self.home), redirect_stdout(output):
            self.assertEqual(rollback.rollback(run, dry_run=True), 0)
        preview = output.getvalue()
        self.assertLess(preview.index("kind-cluster:cielo:"), preview.index("oh-my-zsh:"))
        self.assertNotIn("unowned:", preview)

    def test_managed_file_validation_preserves_recovery_decisions(self):
        target = self.home / "managed"
        cases = [
            ({"status": "running", "after_hash": "current", "desired_hash": "current"}, True),
            ({"status": "running", "after_hash": "current", "desired_hash": "other"}, False),
            ({"status": "running", "after_hash": "other", "before_hash": "current"}, False),
            ({"status": "succeeded", "after_hash": "current"}, False),
        ]
        for record, expected in cases:
            with self.subTest(record=record):
                self.assertEqual(
                    shell._validate_managed_file_state(record, b"managed", "current", target, b"managed"),
                    expected,
                )
        for status in ("running", "succeeded"):
            with self.subTest(status=status), self.assertRaises(RuntimeError):
                shell._validate_managed_file_state(
                    {"status": status, "after_hash": "other", "before_hash": "other"},
                    b"managed", "current", target, b"managed",
                )
