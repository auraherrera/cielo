"""Apply/resume orchestration and compensation for interrupted tasks."""

import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any

from . import config
from .containers import ensure_kind_cluster, ensure_podman
from .console import colorize, label
from .journal import digest, managed_backup_path, save, set_status
from .iterm import ensure_iterm_profiles
from .packages import ensure_brew_item, ensure_cdk
from .shell import ensure_oh_my_zsh, ensure_shell_config
from .system import brew, cask_present, command, formula_present, npm_package_present, refresh_path

def compensate_running_steps(journal: dict[str, Any]) -> None:
    """Undo only the currently interrupted/failed task when its state is owned."""
    for key, rec in reversed(list(journal.get("steps", {}).items())):
        if rec.get("status") != "running":
            continue
        try:
            _compensate_running_step(journal, key, rec)
        except Exception as compensation_error:
            set_status(journal, key, "needs_manual_action", compensation_error=str(compensation_error))


def _compensate_running_step(journal: dict[str, Any], key: str, rec: dict[str, Any]) -> None:
    if key.startswith("formula:"):
        _compensate_brew_item(journal, key, rec, "formula")
        return
    if key.startswith("cask:"):
        _compensate_brew_item(journal, key, rec, "cask")
        return
    handlers = {
        "npm:aws-cdk": _compensate_cdk,
        "oh-my-zsh": _compensate_oh_my_zsh,
        "managed-zshrc": _compensate_managed_file,
        "zshrc-loader": _compensate_managed_file,
        "iterm2-dynamic-profiles": _compensate_managed_file,
        "catppuccin-zsh-highlighting": _compensate_managed_file,
        "kind-cluster:cielo": _compensate_kind_cluster,
        "podman-machine-start": _compensate_podman_machine,
    }
    handler = handlers.get(key)
    if handler:
        handler(journal, key, rec)
    else:
        set_status(journal, key, "failed", failure_compensated=False)


def _compensate_brew_item(journal: dict[str, Any], key: str, rec: dict[str, Any], kind: str) -> None:
    if rec.get("present_before") is not False:
        set_status(journal, key, "failed", failure_compensated=False)
        return
    name = key.split(":", 1)[1]
    present = formula_present(name) if kind == "formula" else cask_present(name)
    if present:
        command([brew(), "uninstall", f"--{kind}", name])
        still_present = formula_present(name) if kind == "formula" else cask_present(name)
        if still_present:
            raise RuntimeError(f"{name} remains installed")
    set_status(journal, key, "rolled_back", installed_by_run=False, failure_compensated=True)


def _compensate_cdk(journal: dict[str, Any], key: str, rec: dict[str, Any]) -> None:
    if rec.get("present_before") is not False:
        set_status(journal, key, "failed", failure_compensated=False)
        return
    if npm_package_present("aws-cdk"):
        npm = shutil.which("npm") or "npm"
        command([npm, "uninstall", "--global", "--prefix", str(Path.home() / ".local"), "aws-cdk"])
        if npm_package_present("aws-cdk"):
            raise RuntimeError("aws-cdk remains installed")
    set_status(journal, key, "rolled_back", installed_by_run=False, failure_compensated=True)


def _compensate_oh_my_zsh(journal: dict[str, Any], key: str, rec: dict[str, Any]) -> None:
    if rec.get("present_before") is not False:
        set_status(journal, key, "failed", failure_compensated=False)
        return
    target = Path.home() / ".oh-my-zsh"
    if target.exists():
        shutil.rmtree(target)
    set_status(journal, key, "rolled_back", installed_by_run=False, failure_compensated=True)


def _managed_file_target(key: str) -> Path:
    targets = {
        "managed-zshrc": Path.home() / ".config/cielo/zshrc",
        "zshrc-loader": Path.home() / ".zshrc",
        "iterm2-dynamic-profiles": Path.home() / "Library" / "Application Support" / "iTerm2" / "DynamicProfiles" / "cielo.json",
        "catppuccin-zsh-highlighting": Path.home() / ".config" / "cielo" / "catppuccin_macchiato-zsh-syntax-highlighting.zsh",
    }
    return targets[key]


def _compensate_managed_file(journal: dict[str, Any], key: str, rec: dict[str, Any]) -> None:
    if not rec.get("changed_by_run"):
        set_status(journal, key, "failed", failure_compensated=False)
        return
    target = _managed_file_target(key)
    current = target.read_bytes() if target.exists() else None
    current_hash = digest(current) if current is not None else None
    owned_hashes = {rec.get("desired_hash"), rec.get("after_hash"), rec.get("before_hash")}
    if current_hash not in owned_hashes:
        set_status(journal, key, "needs_manual_action", failure="file changed during failed setup; left untouched")
        return
    _restore_file_backup(journal, key, target, rec)
    set_status(journal, key, "rolled_back", changed_by_run=False, failure_compensated=True)


def _restore_file_backup(journal: dict[str, Any], key: str, target: Path, rec: dict[str, Any]) -> None:
    if rec.get("before_exists"):
        backup = managed_backup_path(journal["run_id"], key)
        if rec.get("backup") != str(backup) or not backup.is_file():
            raise RuntimeError(f"Recorded Cielo backup is missing or invalid: {backup}")
        target.write_bytes(backup.read_bytes())
        if rec.get("before_mode") is not None:
            os.chmod(target, rec["before_mode"])
        if digest(target.read_bytes()) != rec.get("before_hash"):
            raise RuntimeError(f"failed to restore {target}")
    elif target.exists():
        target.unlink()


def _compensate_kind_cluster(journal: dict[str, Any], key: str, rec: dict[str, Any]) -> None:
    if not rec.get("not_present_before"):
        set_status(journal, key, "failed", failure_compensated=False)
        return
    clusters = command(["kind", "get", "clusters"], check=False)
    if clusters.returncode == 0 and "cielo" in clusters.stdout.split():
        command(["kind", "delete", "cluster", "--name", "cielo"])
    set_status(journal, key, "rolled_back", created_by_run=False, failure_compensated=True)


def _compensate_podman_machine(journal: dict[str, Any], key: str, rec: dict[str, Any]) -> None:
    if not rec.get("started_by_run"):
        set_status(journal, key, "failed", failure_compensated=False)
        return
    machines = command(["podman", "machine", "list", "--format", "json"], check=False)
    parsed = json.loads(machines.stdout or "[]") if machines.returncode == 0 else []
    running = any(item.get("Running") or item.get("running") for item in parsed)
    if running:
        command(["podman", "machine", "stop"])
    set_status(journal, key, "rolled_back", started_by_run=False, failure_compensated=True)

def execute(journal: dict[str, Any]) -> int:
    journal["status"] = "running"
    save(journal)
    tasks = []
    tasks += [("formula", name) for name in config.FORMULAE]
    tasks += [("cask", name) for name in config.CASKS]
    try:
        refresh_path()
        for kind, name in tasks:
            key = f"{kind}:{name}"
            if not ensure_brew_item(journal, kind, name):
                journal["status"] = "waiting_manual_action"
                save(journal)
                return 2
        refresh_path()
        ensure_oh_my_zsh(journal)
        ensure_cdk(journal)
        ensure_shell_config(journal)
        ensure_iterm_profiles(journal)
        if not ensure_podman(journal):
            journal["status"] = "waiting_manual_action"
            save(journal)
            return 2
        ensure_kind_cluster(journal)
        journal["status"] = "complete"
        save(journal)
        print(f"{label('SUCCESS')} Setup run {journal['run_id']} completed")
        return 0
    except Exception as exc:
        compensate_running_steps(journal)
        journal["status"] = "failed"
        journal["failure"] = str(exc)
        save(journal)
        print(colorize(f"ERROR: Setup run {journal['run_id']} failed: {exc}", "red", sys.stderr), file=sys.stderr)
        print(colorize("Fix the cause, then rerun: uv run cielo resume", "yellow", sys.stderr), file=sys.stderr)
        return 1
