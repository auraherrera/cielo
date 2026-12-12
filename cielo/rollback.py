"""Preview and perform rollback actions owned by one Cielo run."""

import shutil
import sys
from pathlib import Path
from typing import Any

from .journal import digest, load, managed_backup_path, now, save
from .console import colorize, label
from .system import brew, command

def rollback(journal: dict[str, Any], dry_run: bool = False) -> int:
    steps = journal.get("steps", {})
    actions = [action for key, rec in reversed(list(steps.items())) if (action := _rollback_action(key, rec))]

    print(colorize(f"Rollback preview for run {journal['run_id']}:", "bold"))
    for label, args in actions:
        print(f"  {label}: {' '.join(args)}")
    print("  Keep Homebrew dependencies; keep Podman VM and its data; AWS/CDK auth files are untouched.")
    if dry_run:
        return 0
    if input("Proceed with these rollback actions? Cluster deletion removes workloads in the setup-created cluster. [y/N] ").strip().lower() != "y":
        print(f"{label('ACTION')} Rollback cancelled")
        return 1

    for key, args in actions:
        _apply_rollback_action(journal, key, args, steps[key])
    journal["status"] = "rolled_back"
    save(journal)
    print(f"{label('SUCCESS')} Rollback finished for run {journal['run_id']}")
    return 0


def _rollback_action(key: str, rec: dict[str, Any]) -> tuple[str, list[str]] | None:
    if key.startswith("formula:") and rec.get("installed_by_run"):
        return key, [brew(), "uninstall", "--formula", key.split(":", 1)[1]]
    if key.startswith("cask:") and rec.get("installed_by_run"):
        return key, [brew(), "uninstall", "--cask", key.split(":", 1)[1]]
    if key == "npm:aws-cdk" and rec.get("installed_by_run"):
        npm = shutil.which("npm") or "npm"
        return key, [npm, "uninstall", "--global", "--prefix", str(Path.home() / ".local"), "aws-cdk"]
    if key == "podman-machine-start" and rec.get("started_by_run"):
        return key, ["podman", "machine", "stop"]
    if key == "oh-my-zsh" and rec.get("installed_by_run"):
        return key, ["REMOVE", str(Path.home() / ".oh-my-zsh")]
    if key == "kind-cluster:cielo" and rec.get("created_by_run"):
        return key, ["kind", "delete", "cluster", "--name", "cielo"]
    file_targets = {
        "managed-zshrc": Path.home() / ".config/cielo/zshrc",
        "zshrc-loader": Path.home() / ".zshrc",
        "iterm2-dynamic-profiles": Path.home() / "Library" / "Application Support" / "iTerm2" / "DynamicProfiles" / "cielo.json",
        "catppuccin-zsh-highlighting": Path.home() / ".config" / "cielo" / "catppuccin_macchiato-zsh-syntax-highlighting.zsh",
    }
    if key in file_targets and rec.get("changed_by_run"):
        return key, ["RESTORE", str(file_targets[key])]
    return None


def _apply_rollback_action(
    journal: dict[str, Any], key: str, args: list[str], rec: dict[str, Any],
) -> None:
    if args[0] == "REMOVE":
        target = Path(args[1])
        if target.exists():
            shutil.rmtree(target)
    elif args[0] == "RESTORE":
        if not _restore_file_if_unchanged(journal, key, args[1], rec):
            return
    else:
        command(args, check=False)
    rec["status"] = "rolled_back"
    journal["updated_at"] = now()
    save(journal)


def _restore_file_if_unchanged(
    journal: dict[str, Any], key: str, path: str, rec: dict[str, Any],
) -> bool:
    target = Path(path)
    if not target.is_file() or digest(target.read_bytes()) != rec.get("after_hash"):
        print(colorize(f"ERROR: Manual restore required; file changed after setup: {target}", "red", sys.stderr), file=sys.stderr)
        rec["status"] = "needs_manual_action"
        return False
    if rec.get("before_exists"):
        backup = managed_backup_path(journal["run_id"], key)
        if rec.get("backup") != str(backup) or not backup.is_file():
            print(colorize(f"ERROR: Manual restore required; Cielo backup is missing or invalid: {backup}", "red", sys.stderr), file=sys.stderr)
            rec["status"] = "needs_manual_action"
            return False
        target.write_bytes(backup.read_bytes())
    else:
        target.unlink()
    return True
