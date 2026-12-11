"""Install and verify individual Homebrew and npm packages."""

import os
import shutil
import tempfile
from pathlib import Path
from typing import Any

from .journal import set_status, step_record
from .console import label
from .system import (
    brew, cask_present, command, formula_present, known_app_paths,
    npm_package_present, refresh_path, verify_brew_item,
)

def ensure_brew_item(journal: dict[str, Any], kind: str, name: str) -> bool:
    key = f"{kind}:{name}"
    present = formula_present(name) if kind == "formula" else cask_present(name)
    rec = step_record(journal, key)
    if kind == "cask" and not present and any(path.exists() for path in known_app_paths(name)):
        set_status(journal, key, "succeeded", installed_by_run=False, external_app_present=True)
        print(f"{label('PRESERVE')} existing {name} app; it is present outside Homebrew management")
        return True
    if kind == "formula" and name == "podman" and not present and shutil.which("podman"):
        verify_brew_item(kind, name)
        set_status(journal, key, "succeeded", installed_by_run=False, external_install_present=True)
        print(f"{label('PRESERVE')} existing Podman CLI installation")
        return True
    if kind == "formula" and name == "podman" and not present and any(path.exists() for path in known_app_paths("podman-desktop")):
        set_status(journal, key, "needs_manual_action", detail="Existing Podman Desktop is outside Homebrew; finish its matching CLI installation before resuming")
        print(f"{label('ACTION')} An existing Podman Desktop app was detected without its CLI. Finish the CLI installation through that app before resuming; Cielo will avoid mixing Homebrew and installer-managed Podman components.")
        return False
    if rec.get("status") == "running" and rec.get("present_before") is False and present:
        rec["installed_by_run"] = True
    if present:
        verify_brew_item(kind, name)
        set_status(journal, key, "succeeded", installed_by_run=bool(rec.get("installed_by_run", False)))
        return True
    set_status(journal, key, "running", present_before=False, installed_by_run=False)
    command([brew(), "install", "--formula" if kind == "formula" else "--cask", name])
    if name == "node@24":
        refresh_path()
    present_after = formula_present(name) if kind == "formula" else cask_present(name)
    if not present_after:
        raise RuntimeError(f"Homebrew reported success but {name} is not installed")
    verify_brew_item(kind, name)
    set_status(journal, key, "succeeded", installed_by_run=True)
    return True

def ensure_cdk(journal: dict[str, Any]) -> None:
    key = "npm:aws-cdk"
    refresh_path()
    rec = step_record(journal, key)
    present = npm_package_present("aws-cdk")
    if rec.get("status") == "running" and rec.get("present_before") is False and present:
        rec["installed_by_run"] = True
    node = shutil.which("node")
    npm = shutil.which("npm")
    if not node or not npm:
        raise RuntimeError("Node.js/npm is missing; install Homebrew node@24 before AWS CDK")
    version = command([node, "--version"]).stdout.strip().lstrip("v")
    try:
        major = int(version.split(".", 1)[0])
    except ValueError as exc:
        raise RuntimeError(f"Unable to parse Node.js version: {version}") from exc
    if major < 22:
        raise RuntimeError(f"AWS CDK v2 requires supported Node.js 22.x or later; found {version}")
    if present:
        set_status(journal, key, "succeeded", installed_by_run=bool(rec.get("installed_by_run", False)))
        return
    set_status(journal, key, "running", present_before=False, installed_by_run=False)
    with tempfile.TemporaryDirectory(prefix="cielo-npm-cache-") as npm_cache:
        env = dict(os.environ, npm_config_cache=npm_cache)
        command(
            [npm, "install", "--global", "--prefix", str(Path.home() / ".local"), "aws-cdk"],
            env=env,
        )
    cdk = Path.home() / ".local" / "bin" / "cdk"
    if not cdk.exists() or command([str(cdk), "--version"], check=False).returncode:
        raise RuntimeError("npm completed but AWS CDK CLI verification failed")
    set_status(journal, key, "succeeded", installed_by_run=True)
