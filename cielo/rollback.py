"""Preview and perform rollback actions owned by one Cielo run."""

import shutil
import sys
from pathlib import Path
from typing import Any

from .journal import digest, load, now, save
from .console import colorize, label
from .system import brew, command

def rollback(journal: dict[str, Any], dry_run: bool = False) -> int:
    actions: list[tuple[str, list[str]]] = []
    steps = journal.get("steps", {})
    for key, rec in reversed(list(steps.items())):
        if key.startswith("formula:") and rec.get("installed_by_run"):
            actions.append((key, [brew(), "uninstall", "--formula", key.split(":", 1)[1]]))
        elif key.startswith("cask:") and rec.get("installed_by_run"):
            actions.append((key, [brew(), "uninstall", "--cask", key.split(":", 1)[1]]))
        elif key == "npm:aws-cdk" and rec.get("installed_by_run"):
            actions.append((key, [shutil.which("npm") or "npm", "uninstall", "--global", "--prefix", str(Path.home() / ".local"), "aws-cdk"]))
        elif key == "podman-machine-start" and rec.get("started_by_run"):
            actions.append((key, ["podman", "machine", "stop"]))
        elif key == "oh-my-zsh" and rec.get("installed_by_run"):
            actions.append((key, ["REMOVE", str(Path.home() / ".oh-my-zsh")]))
        elif key == "kind-cluster:cielo" and rec.get("created_by_run"):
            actions.append((key, ["kind", "delete", "cluster", "--name", "cielo"]))
        elif key in {"managed-zshrc", "zshrc-loader", "iterm2-dynamic-profiles", "catppuccin-zsh-highlighting"} and rec.get("changed_by_run"):
            targets = {
                "managed-zshrc": Path.home() / ".config/cielo/zshrc",
                "zshrc-loader": Path.home() / ".zshrc",
                "iterm2-dynamic-profiles": Path.home() / "Library" / "Application Support" / "iTerm2" / "DynamicProfiles" / "cielo.json",
                "catppuccin-zsh-highlighting": Path.home() / ".config" / "cielo" / "catppuccin_mocha-zsh-syntax-highlighting.zsh",
            }
            actions.append((key, ["RESTORE", str(targets[key])]))

    print(colorize(f"Rollback preview for run {journal['run_id']}:", "bold"))
    for label, args in actions:
        print(f"  {label}: {' '.join(args)}")
    print("  Keep Homebrew dependencies; keep Podman VM and its data; AWS/CDK auth files are untouched.")
    if dry_run:
        return 0
    if input("Proceed with these rollback actions? Cluster deletion removes workloads in the setup-created cluster. [y/N] ").strip().lower() != "y":
        print(f"{label('ACTION')} Rollback cancelled")
        return 1

    for label, args in actions:
        rec = steps[label]
        if args[0] == "REMOVE":
            target = Path(args[1])
            if target.exists():
                shutil.rmtree(target)
        elif args[0] == "RESTORE":
            target = Path(args[1])
            if not target.exists() or digest(target.read_bytes()) != rec.get("after_hash"):
                print(colorize(f"ERROR: Manual restore required; file changed after setup: {target}", "red", sys.stderr), file=sys.stderr)
                rec["status"] = "needs_manual_action"
                continue
            backup = rec.get("backup")
            if rec.get("before_exists") and backup and Path(backup).exists():
                target.write_bytes(Path(backup).read_bytes())
            else:
                target.unlink()
        else:
            command(args, check=False)
        rec["status"] = "rolled_back"
        journal["updated_at"] = now()
        save(journal)
    journal["status"] = "rolled_back"
    save(journal)
    print(f"{label('SUCCESS')} Rollback finished for run {journal['run_id']}")
    return 0
