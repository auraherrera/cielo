#!/usr/bin/env python3
"""Local Mac setup runner with a durable journal and conservative rollback."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import stat
import time
import uuid
import urllib.request
from pathlib import Path
from typing import Any


PROJECT = Path(__file__).resolve().parent
_BREWFILE = (PROJECT / "config" / "Brewfile").read_text()
FORMULAE = re.findall(r'^brew\s+"([^"]+)"', _BREWFILE, re.MULTILINE)
CASKS = re.findall(r'^cask\s+"([^"]+)"', _BREWFILE, re.MULTILINE)
RUN_ID = ""
DRY_RUN = False
STATE_ROOT = Path(os.environ.get(
    "MACBOOK_SETUP_STATE_DIR",
    Path.home() / "Library" / "Application Support" / "cielo" / "runs",
))


def now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def command(args: list[str], check: bool = True, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    if DRY_RUN:
        print("DRY RUN:", " ".join(args))
        return subprocess.CompletedProcess(args, 0, "", "")
    result = subprocess.run(args, text=True, capture_output=True, env=env)
    if result.stdout:
        print(result.stdout, end="" if result.stdout.endswith("\n") else "\n")
    if result.stderr:
        print(result.stderr, file=sys.stderr, end="" if result.stderr.endswith("\n") else "\n")
    if check and result.returncode:
        raise RuntimeError(f"command failed ({result.returncode}): {' '.join(args)}")
    return result


def brew() -> str:
    value = shutil.which("brew")
    if not value:
        raise RuntimeError("Homebrew is not available; run uv run python cielo.py bootstrap")
    return value


def refresh_path() -> None:
    result = command([brew(), "--prefix", "node@24"], check=False)
    prefix = result.stdout.strip()
    additions = [str(Path.home() / ".local" / "bin")]
    if result.returncode == 0 and prefix:
        additions.insert(0, str(Path(prefix) / "bin"))
    os.environ["PATH"] = os.pathsep.join(additions + [os.environ.get("PATH", "")])


def run_dir(run_id: str) -> Path:
    return STATE_ROOT / run_id


def journal_path(run_id: str) -> Path:
    return run_dir(run_id) / "journal.json"


def save(journal: dict[str, Any]) -> None:
    path = journal_path(journal["run_id"])
    STATE_ROOT.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(STATE_ROOT, 0o700)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(path.parent, 0o700)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(journal, indent=2, sort_keys=True) + "\n")
    os.chmod(temp, 0o600)
    temp.replace(path)


def log_event(journal: dict[str, Any], task: str, status: str) -> None:
    directory = run_dir(journal["run_id"])
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = directory / "run.log"
    with path.open("a") as stream:
        stream.write(f"{now()} task={task} status={status}\n")
    os.chmod(path, 0o600)


def load(run_id: str) -> dict[str, Any]:
    return json.loads(journal_path(run_id).read_text())


def latest_run() -> str:
    candidates = sorted(STATE_ROOT.glob("*/journal.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    for path in candidates:
        state = json.loads(path.read_text())
        if state.get("status") not in {"complete", "rolled_back"}:
            return state["run_id"]
    raise RuntimeError("No incomplete setup run was found")


def new_journal() -> dict[str, Any]:
    run_id = time.strftime("%Y%m%d-%H%M%S", time.localtime()) + "-" + uuid.uuid4().hex[:8]
    return {
        "run_id": run_id,
        "created_at": now(),
        "updated_at": now(),
        "profile": "personal-work",
        "status": "running",
        "steps": {},
        "notes": [],
    }


def step_record(journal: dict[str, Any], name: str) -> dict[str, Any]:
    return journal["steps"].setdefault(name, {"status": "pending"})


def set_status(journal: dict[str, Any], name: str, status: str, **fields: Any) -> None:
    rec = step_record(journal, name)
    rec.update(fields)
    rec["status"] = status
    rec["updated_at"] = now()
    journal["updated_at"] = now()
    save(journal)
    log_event(journal, name, status)


def formula_present(name: str) -> bool:
    return name in homebrew_items("formula")


def cask_present(name: str) -> bool:
    return name in homebrew_items("cask")


def homebrew_items(kind: str) -> set[str]:
    env = dict(os.environ, HOMEBREW_NO_AUTO_UPDATE="1", HOMEBREW_NO_INSTALL_FROM_API="1",
               HOMEBREW_CACHE="/tmp/cielo-brew-cache",
               HOMEBREW_LOGS="/tmp/cielo-brew-logs")
    result = subprocess.run([brew(), "list", f"--{kind}", "--full-name"], text=True, capture_output=True, env=env)
    if result.returncode:
        detail = result.stderr.strip().splitlines()[-1] if result.stderr.strip() else "unknown Homebrew error"
        raise RuntimeError(f"Could not inspect Homebrew {kind} inventory: {detail}")
    return {line.strip() for line in result.stdout.splitlines() if line.strip()}


def known_app_paths(name: str) -> list[Path]:
    paths = {
        "iterm2": [Path("/Applications/iTerm.app"), Path("/Applications/iTerm2.app"), Path.home() / "Applications" / "iTerm.app"],
        "podman-desktop": [Path("/Applications/Podman Desktop.app"), Path.home() / "Applications" / "Podman Desktop.app"],
    }
    return paths.get(name, [])


def ensure_brew_item(journal: dict[str, Any], kind: str, name: str) -> bool:
    key = f"{kind}:{name}"
    present = formula_present(name) if kind == "formula" else cask_present(name)
    rec = step_record(journal, key)
    if kind == "cask" and not present and any(path.exists() for path in known_app_paths(name)):
        set_status(journal, key, "succeeded", installed_by_run=False, external_app_present=True)
        print(f"Preserving existing {name} app; it is present outside Homebrew management")
        return True
    if rec.get("status") == "running" and rec.get("present_before") is False and present:
        rec["installed_by_run"] = True
    if present:
        verify_brew_item(kind, name)
        set_status(journal, key, "succeeded", installed_by_run=bool(rec.get("installed_by_run", False)))
        return True
    set_status(journal, key, "running", present_before=False, installed_by_run=False)
    if DRY_RUN:
        print(f"Would install Homebrew {kind}: {name}")
        set_status(journal, key, "succeeded", installed_by_run=True, planned=True)
        return True
    command([brew(), "install", "--formula" if kind == "formula" else "--cask", name])
    if name == "node@24":
        refresh_path()
    present_after = formula_present(name) if kind == "formula" else cask_present(name)
    if not present_after:
        raise RuntimeError(f"Homebrew reported success but {name} is not installed")
    verify_brew_item(kind, name)
    set_status(journal, key, "succeeded", installed_by_run=True)
    return True


def verify_brew_item(kind: str, name: str) -> None:
    if kind == "cask":
        if not any(path.exists() for path in known_app_paths(name)):
            raise RuntimeError(f"Homebrew cask {name} is installed but its app bundle was not found")
        return
    if name == "antigen":
        prefix = subprocess.run([brew(), "--prefix"], text=True, capture_output=True, check=True).stdout.strip()
        if not (Path(prefix) / "share" / "antigen" / "antigen.zsh").is_file():
            raise RuntimeError("Antigen formula is installed but antigen.zsh is missing")
        return
    if name == "node@24":
        refresh_path()
        node = shutil.which("node")
        result = command([node, "--version"], check=False) if node else None
        version = result.stdout.strip().lstrip("v") if result else ""
        if not version.startswith("24."):
            raise RuntimeError(f"Expected Node.js 24 LTS; found {version or 'no node executable'}")
        return
    executable = {"awscli": "aws", "gh": "gh", "kind": "kind", "kubectl": "kubectl"}.get(name)
    if not executable or not shutil.which(executable):
        raise RuntimeError(f"Homebrew formula {name} did not provide its expected executable")
    args = ["--version"] if executable in {"aws", "gh"} else (["version", "--client"] if executable == "kubectl" else ["version"])
    result = command([shutil.which(executable), *args], check=False)
    output = result.stdout + result.stderr
    if result.returncode:
        raise RuntimeError(f"Could not verify {executable}")
    if executable == "aws" and "aws-cli/2." not in output:
        raise RuntimeError("AWS CLI v2 is required")


def npm_package_present(package: str) -> bool:
    npm = shutil.which("npm")
    if not npm:
        return False
    result = command([npm, "list", "--global", "--prefix", str(Path.home() / ".local"), "--depth=0", package], check=False)
    return result.returncode == 0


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
    if DRY_RUN:
        print("Would install AWS CDK v2 with npm into ~/.local")
        set_status(journal, key, "succeeded", installed_by_run=True, planned=True)
        return
    os.environ["npm_config_cache"] = "/tmp/cielo-npm-cache"
    command([npm, "install", "--global", "--prefix", str(Path.home() / ".local"), "aws-cdk"])
    cdk = Path.home() / ".local" / "bin" / "cdk"
    if not cdk.exists() or command([str(cdk), "--version"], check=False).returncode:
        raise RuntimeError("npm completed but AWS CDK CLI verification failed")
    set_status(journal, key, "succeeded", installed_by_run=True)


def write_managed_file(journal: dict[str, Any], key: str, target: Path, content: str) -> None:
    wanted = content.encode()
    rec = step_record(journal, key)
    existing = target.read_bytes() if target.exists() else None
    if existing == wanted:
        set_status(journal, key, "succeeded", changed_by_run=bool(rec.get("changed_by_run", False)))
        return
    if rec.get("status") == "running" and rec.get("after_hash") and existing and digest(existing) == rec["after_hash"]:
        set_status(journal, key, "succeeded", changed_by_run=True)
        return
    if rec.get("status") == "running" and rec.get("before_hash") is not None and existing and digest(existing) == rec["before_hash"]:
        pass
    elif rec.get("status") == "running" and rec.get("before_hash") is None and existing is None:
        pass
    elif existing is not None and rec.get("status") not in {"running", "succeeded"}:
        raise RuntimeError(f"Refusing to overwrite existing file: {target}")
    elif existing is not None and rec.get("status") == "succeeded":
        raise RuntimeError(f"Managed file changed since setup; review before updating: {target}")

    backup_path = None
    if existing is not None and not rec.get("backup"):
        backup_path = run_dir(journal["run_id"]) / "backups" / (key.replace("/", "_").replace(":", "_") + ".bak")
        backup_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        backup_path.write_bytes(existing)
        os.chmod(backup_path, 0o600)
    elif rec.get("backup"):
        backup_path = Path(rec["backup"])

    before_mode = stat.S_IMODE(target.stat().st_mode) if target.exists() else None
    set_status(journal, key, "running", before_hash=digest(existing) if existing is not None else None,
               before_exists=existing is not None, before_mode=before_mode, backup=str(backup_path) if backup_path else None,
               desired_hash=digest(wanted), changed_by_run=True)
    if DRY_RUN:
        print(f"Would write managed file: {target}")
        set_status(journal, key, "succeeded", after_hash=digest(wanted), planned=True)
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_name(target.name + ".cielo.tmp")
    temp.write_bytes(wanted)
    os.chmod(temp, before_mode if before_mode is not None else 0o600)
    temp.replace(target)
    if target.read_bytes() != wanted:
        raise RuntimeError(f"File verification failed: {target}")
    set_status(journal, key, "succeeded", after_hash=digest(wanted))


def append_managed_block(journal: dict[str, Any], key: str, target: Path, marker: str, block: str) -> None:
    rec = step_record(journal, key)
    existing = target.read_bytes() if target.exists() else b""
    text = existing.decode(errors="replace")
    if marker in text:
        changed = bool(rec.get("changed_by_run")) or rec.get("status") == "running"
        set_status(journal, key, "succeeded", changed_by_run=changed, after_hash=digest(existing))
        return
    updated = (text.rstrip() + block).encode()
    before_mode = stat.S_IMODE(target.stat().st_mode) if target.exists() else None
    backup_path = None
    if existing and not rec.get("backup"):
        backup_path = run_dir(journal["run_id"]) / "backups" / (key.replace("/", "_").replace(":", "_") + ".bak")
        backup_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        backup_path.write_bytes(existing)
        os.chmod(backup_path, 0o600)
    elif rec.get("backup"):
        backup_path = Path(rec["backup"])
    set_status(journal, key, "running", before_hash=digest(existing) if target.exists() else None,
               before_exists=target.exists(), before_mode=before_mode, backup=str(backup_path) if backup_path else None,
               desired_hash=digest(updated), changed_by_run=True)
    if DRY_RUN:
        print(f"Would append managed block to: {target}")
        set_status(journal, key, "succeeded", after_hash=digest(updated), planned=True)
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_name(target.name + ".cielo.tmp")
    temp.write_bytes(updated)
    os.chmod(temp, before_mode if before_mode is not None else 0o600)
    temp.replace(target)
    if target.read_bytes() != updated:
        raise RuntimeError(f"Managed block verification failed: {target}")
    set_status(journal, key, "succeeded", after_hash=digest(updated))


def ensure_oh_my_zsh(journal: dict[str, Any]) -> None:
    target = Path.home() / ".oh-my-zsh"
    key = "oh-my-zsh"
    rec = step_record(journal, key)
    if (target / "oh-my-zsh.sh").is_file():
        if rec.get("status") == "running" and rec.get("present_before") is False:
            rec["installed_by_run"] = True
        set_status(journal, key, "succeeded", installed_by_run=bool(rec.get("installed_by_run", False)))
        return
    if target.exists():
        raise RuntimeError(f"Found an incomplete or unexpected directory at {target}; inspect it before continuing")
    set_status(journal, key, "running", present_before=False, installed_by_run=False)
    if DRY_RUN:
        print(f"Would clone Oh My Zsh into {target}")
        set_status(journal, key, "succeeded", installed_by_run=True, planned=True)
        return
    command(["git", "clone", "--depth", "1", "https://github.com/ohmyzsh/ohmyzsh.git", str(target)])
    if not (target / "oh-my-zsh.sh").is_file():
        raise RuntimeError("Oh My Zsh clone is missing oh-my-zsh.sh")
    set_status(journal, key, "succeeded", installed_by_run=True)


def ensure_shell_config(journal: dict[str, Any]) -> None:
    prefix = command([brew(), "--prefix"]).stdout.strip() or "/opt/homebrew"
    node_prefix = command([brew(), "--prefix", "node@24"], check=False).stdout.strip()
    node_path = f'{node_prefix}/bin:' if node_prefix else ""
    config = f'''# Managed by cielo. Edit the project source, not this generated file.
export ZSH="$HOME/.oh-my-zsh"
export PATH="{node_path}$HOME/.local/bin:$PATH"
source "$ZSH/oh-my-zsh.sh"
source "{prefix}/share/antigen/antigen.zsh"
antigen bundle git
antigen bundle aws
antigen bundle kubectl
antigen apply
'''
    rc = Path.home() / ".zshrc"
    managed = Path.home() / ".config" / "cielo" / "zshrc"
    loader = '''\n# >>> cielo managed loader >>>\n[ -f "$HOME/.config/cielo/zshrc" ] && source "$HOME/.config/cielo/zshrc"\n# <<< cielo managed loader <<<\n'''
    write_managed_file(journal, "managed-zshrc", managed, config)
    append_managed_block(journal, "zshrc-loader", rc, "# >>> cielo managed loader >>>", loader)


def app_present() -> bool:
    return any(path.exists() for path in known_app_paths("podman-desktop"))


def ensure_podman(journal: dict[str, Any]) -> bool:
    key = "podman-desktop-onboarding"
    if not app_present() or not shutil.which("podman"):
        set_status(journal, key, "needs_manual_action", url="https://podman-desktop.io/downloads/macos")
        print("Install Podman Desktop from its official macOS installer, complete engine/machine onboarding, then run uv run python cielo.py resume")
        return False
    machines = command(["podman", "machine", "list", "--format", "json"], check=False)
    if machines.returncode != 0:
        set_status(journal, key, "needs_manual_action", detail="Create a Podman machine in Podman Desktop, then resume")
        print("Create a Podman machine in Podman Desktop, then run uv run python cielo.py resume")
        return False
    try:
        parsed = json.loads(machines.stdout or "[]")
    except json.JSONDecodeError:
        parsed = []
    if not parsed:
        set_status(journal, key, "needs_manual_action", detail="Create a Podman machine in Podman Desktop, then resume")
        print("Create a Podman machine in Podman Desktop, then run uv run python cielo.py resume")
        return False
    if not any(item.get("Running") or item.get("running") for item in parsed):
        set_status(journal, "podman-machine-start", "running", started_by_run=True)
        command(["podman", "machine", "start"])
        if command(["podman", "info"], check=False).returncode:
            raise RuntimeError("Podman machine start did not pass `podman info` verification")
        set_status(journal, "podman-machine-start", "succeeded", started_by_run=True)
    if command(["podman", "info"], check=False).returncode:
        raise RuntimeError("Podman machine is present but `podman info` verification failed")
    set_status(journal, key, "succeeded", verified_at=now())
    return True


def ensure_kind_cluster(journal: dict[str, Any]) -> bool:
    key = "kind-cluster:cielo"
    rec = step_record(journal, key)
    existing = command(["kind", "get", "clusters"], check=False)
    if existing.returncode:
        raise RuntimeError("could not inspect existing kind clusters; refusing to create or remove a cluster")
    if existing.returncode == 0 and "cielo" in existing.stdout.split():
        owned = bool(rec.get("created_by_run") or (rec.get("status") == "running" and rec.get("not_present_before")))
        verify = command(["kubectl", "cluster-info", "--context", "kind-cielo"], check=False)
        if verify.returncode:
            raise RuntimeError("kind cluster exists but kubectl could not verify it")
        set_status(journal, key, "succeeded", created_by_run=owned)
        return True
    rec = step_record(journal, key)
    if rec.get("status") == "running" and rec.get("not_present_before"):
        rec["created_by_run"] = True
    set_status(journal, key, "running", not_present_before=True, created_by_run=bool(rec.get("created_by_run", False)))
    if DRY_RUN:
        print("Would create local kind cluster 'cielo' with the Podman provider")
        set_status(journal, key, "succeeded", created_by_run=True, planned=True)
        return True
    env = dict(os.environ, KIND_EXPERIMENTAL_PROVIDER="podman")
    result = subprocess.run(["kind", "create", "cluster", "--name", "cielo"], env=env, text=True, capture_output=True)
    print(result.stdout, end="" if result.stdout.endswith("\n") or not result.stdout else "\n")
    if result.stderr:
        print(result.stderr, file=sys.stderr)
    if result.returncode:
        raise RuntimeError("kind cluster creation failed; inspect Podman machine, then resume")
    verify = command(["kubectl", "cluster-info", "--context", "kind-cielo"], check=False)
    if verify.returncode:
        raise RuntimeError("kind cluster exists but kubectl could not verify it")
    set_status(journal, key, "succeeded", created_by_run=True)
    return True


def compensate_running_steps(journal: dict[str, Any]) -> None:
    """Undo only the currently interrupted/failed task when its state is owned."""
    for key, rec in reversed(list(journal.get("steps", {}).items())):
        if rec.get("status") != "running":
            continue
        try:
            if key.startswith("formula:") and rec.get("present_before") is False:
                name = key.split(":", 1)[1]
                if formula_present(name):
                    command([brew(), "uninstall", "--formula", name])
                    if formula_present(name):
                        raise RuntimeError(f"{name} remains installed")
                set_status(journal, key, "rolled_back", installed_by_run=False, failure_compensated=True)
            elif key.startswith("cask:") and rec.get("present_before") is False:
                name = key.split(":", 1)[1]
                if cask_present(name):
                    command([brew(), "uninstall", "--cask", name])
                    if cask_present(name):
                        raise RuntimeError(f"{name} remains installed")
                set_status(journal, key, "rolled_back", installed_by_run=False, failure_compensated=True)
            elif key == "npm:aws-cdk" and rec.get("present_before") is False:
                if npm_package_present("aws-cdk"):
                    npm = shutil.which("npm") or "npm"
                    command([npm, "uninstall", "--global", "--prefix", str(Path.home() / ".local"), "aws-cdk"])
                    if npm_package_present("aws-cdk"):
                        raise RuntimeError("aws-cdk remains installed")
                set_status(journal, key, "rolled_back", installed_by_run=False, failure_compensated=True)
            elif key == "oh-my-zsh" and rec.get("present_before") is False:
                target = Path.home() / ".oh-my-zsh"
                if target.exists():
                    shutil.rmtree(target)
                set_status(journal, key, "rolled_back", installed_by_run=False, failure_compensated=True)
            elif key in {"managed-zshrc", "zshrc-loader"} and rec.get("changed_by_run"):
                target = Path.home() / (".zshrc" if key == "zshrc-loader" else ".config/cielo/zshrc")
                current = target.read_bytes() if target.exists() else None
                current_hash = digest(current) if current is not None else None
                if current_hash in {rec.get("desired_hash"), rec.get("after_hash"), rec.get("before_hash")}:
                    if rec.get("before_exists"):
                        backup = Path(rec["backup"])
                        target.write_bytes(backup.read_bytes())
                        if rec.get("before_mode") is not None:
                            os.chmod(target, rec["before_mode"])
                        if digest(target.read_bytes()) != rec.get("before_hash"):
                            raise RuntimeError(f"failed to restore {target}")
                    elif target.exists():
                        target.unlink()
                    set_status(journal, key, "rolled_back", changed_by_run=False, failure_compensated=True)
                else:
                    set_status(journal, key, "needs_manual_action", failure="file changed during failed setup; left untouched")
            elif key == "kind-cluster:cielo" and rec.get("not_present_before"):
                clusters = command(["kind", "get", "clusters"], check=False)
                if clusters.returncode == 0 and "cielo" in clusters.stdout.split():
                    command(["kind", "delete", "cluster", "--name", "cielo"])
                set_status(journal, key, "rolled_back", created_by_run=False, failure_compensated=True)
            elif key == "podman-machine-start" and rec.get("started_by_run"):
                machines = command(["podman", "machine", "list", "--format", "json"], check=False)
                parsed = json.loads(machines.stdout or "[]") if machines.returncode == 0 else []
                if any(item.get("Running") or item.get("running") for item in parsed):
                    command(["podman", "machine", "stop"])
                set_status(journal, key, "rolled_back", started_by_run=False, failure_compensated=True)
            else:
                set_status(journal, key, "failed", failure_compensated=False)
        except Exception as compensation_error:
            set_status(journal, key, "needs_manual_action", compensation_error=str(compensation_error))


def execute(journal: dict[str, Any]) -> int:
    journal["status"] = "running"
    save(journal)
    tasks = []
    tasks += [("formula", name) for name in FORMULAE]
    tasks += [("cask", name) for name in CASKS]
    try:
        for kind, name in tasks:
            key = f"{kind}:{name}"
            if not ensure_brew_item(journal, kind, name):
                return 2
        refresh_path()
        ensure_oh_my_zsh(journal)
        ensure_cdk(journal)
        ensure_shell_config(journal)
        if not ensure_podman(journal):
            journal["status"] = "waiting_manual_action"
            save(journal)
            return 2
        ensure_kind_cluster(journal)
        journal["status"] = "complete"
        save(journal)
        print(f"Setup run {journal['run_id']} completed")
        return 0
    except Exception as exc:
        compensate_running_steps(journal)
        journal["status"] = "failed"
        journal["failure"] = str(exc)
        save(journal)
        print(f"Setup run {journal['run_id']} failed: {exc}", file=sys.stderr)
        print("Fix the cause, then rerun: uv run python cielo.py resume", file=sys.stderr)
        return 1


def plan() -> int:
    print("Setup plan (no changes):")
    for name in FORMULAE:
        print(f"  Homebrew formula: {name}")
    for name in CASKS:
        print(f"  Homebrew cask: {name}")
    print("  Install AWS CLI v2 via Homebrew and verify version 2")
    print("  Install AWS CDK v2 with npm (requires Node.js LTS 22+)")
    print("  Install Oh My Zsh and configure Antigen")
    print("  Install Podman Desktop and complete its interactive onboarding")
    print("  Create and verify local kind cluster with the Podman provider")
    return 0


def preflight() -> int:
    print("Read-only preflight; no setup changes will be made.")
    version_result = subprocess.run(["sw_vers", "-productVersion"], text=True, capture_output=True)
    version = version_result.stdout.strip() if version_result.returncode == 0 else "unknown macOS"
    print(f"Target: {os.uname().machine}, macOS {version}; Homebrew: {shutil.which('brew') or 'not on PATH'}")
    if not shutil.which("brew"):
        print("Homebrew bootstrap is required before package installation.")
    has_brew = bool(shutil.which("brew"))
    for name in FORMULAE:
        print(f"  {'PRESENT' if has_brew and formula_present(name) else 'INSTALL'} Homebrew formula {name}")
    for name in CASKS:
        if has_brew and cask_present(name):
            print(f"  PRESENT Homebrew cask {name}")
        elif any(path.exists() for path in known_app_paths(name)):
            print(f"  PRESERVE existing {name} app; not Homebrew-managed")
        else:
            print(f"  INSTALL Homebrew cask {name}")
    omz = Path.home() / ".oh-my-zsh"
    managed = Path.home() / ".config" / "cielo" / "zshrc"
    rc = Path.home() / ".zshrc"
    print(f"  {'PRESENT' if (omz / 'oh-my-zsh.sh').is_file() else 'INSTALL'} Oh My Zsh")
    print(f"  {'PRESENT' if managed.exists() else 'CREATE'} managed Antigen config at {managed}")
    print(f"  {'EXISTS; append backed-up loader' if rc.exists() else 'CREATE'} ~/.zshrc")
    print(f"  {'PRESENT' if app_present() else 'MANUAL INSTALL'} Podman Desktop (official macOS installer)")
    print(f"  {'PRESENT' if shutil.which('aws') else 'INSTALL'} AWS CLI (verify v2)")
    print(f"  {'PRESENT' if shutil.which('cdk') else 'INSTALL'} AWS CDK v2 in ~/.local (requires Node LTS)")
    print("  AFTER onboarding: create local kind cluster 'cielo' with the Podman provider")
    print("No AWS or GitHub credentials will be created or copied.")
    return 0


def verify() -> int:
    failures = []
    refresh_path()
    for name in FORMULAE:
        if not formula_present(name):
            failures.append(f"missing Homebrew formula: {name}")
    for name in CASKS:
        if not cask_present(name) and not any(path.exists() for path in known_app_paths(name)):
            failures.append(f"missing Homebrew cask: {name}")
    for exe, args in [("aws", ["--version"]), ("node", ["--version"]), ("cdk", ["--version"]), ("kubectl", ["version", "--client"]), ("kind", ["version"])]:
        path = shutil.which(exe)
        if not path:
            failures.append(f"missing executable: {exe}")
        else:
            result = command([path, *args], check=False)
            if result.returncode:
                failures.append(f"verification failed: {exe}")
            if exe == "aws" and "aws-cli/2." not in (result.stdout + result.stderr):
                failures.append("AWS CLI v2 is required")
            if exe == "node":
                version = (result.stdout or result.stderr).strip().lstrip("v")
                try:
                    if int(version.split(".", 1)[0]) < 22:
                        failures.append("AWS CDK requires Node.js 22.x or later")
                except ValueError:
                    failures.append("could not parse Node.js version")
            if exe == "cdk":
                version = (result.stdout or result.stderr).strip()
                if not version.startswith("2."):
                    failures.append("AWS CDK v2 is required")
    omz = Path.home() / ".oh-my-zsh" / "oh-my-zsh.sh"
    managed_zsh = Path.home() / ".config" / "cielo" / "zshrc"
    user_zsh = Path.home() / ".zshrc"
    if not omz.is_file():
        failures.append("Oh My Zsh is missing")
    if not managed_zsh.is_file() or "antigen apply" not in managed_zsh.read_text(errors="replace"):
        failures.append("managed Antigen configuration is missing")
    if not user_zsh.is_file() or "cielo managed loader" not in user_zsh.read_text(errors="replace"):
        failures.append(".zshrc setup loader is missing")
    if shutil.which("zsh") and managed_zsh.is_file() and command(["zsh", "-n", str(managed_zsh)], check=False).returncode:
        failures.append("managed Zsh configuration has a syntax error")
    if not app_present():
        failures.append("Podman Desktop is missing from /Applications")
    if not shutil.which("podman") or command(["podman", "info"], check=False).returncode:
        failures.append("Podman engine/machine is not ready")
    if shutil.which("kind"):
        clusters = command(["kind", "get", "clusters"], check=False)
        if clusters.returncode or "cielo" not in clusters.stdout.split():
            failures.append("local kind cluster 'cielo' is missing")
        elif command(["kubectl", "cluster-info", "--context", "kind-cielo"], check=False).returncode:
            failures.append("local kind cluster failed kubectl verification")
    if failures:
        for failure in failures:
            print(f"FAIL: {failure}")
        return 1
    print("All configured CLI and package checks passed")
    return 0


def rollback(journal: dict[str, Any]) -> int:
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
        elif key in {"managed-zshrc", "zshrc-loader"} and rec.get("changed_by_run"):
            actions.append((key, ["RESTORE", str(Path.home() / (".zshrc" if key == "zshrc-loader" else ".config/cielo/zshrc"))]))

    print(f"Rollback preview for run {journal['run_id']}:")
    for label, args in actions:
        print(f"  {label}: {' '.join(args)}")
    print("  Keep Homebrew dependencies; keep Podman VM and its data; AWS/CDK auth files are untouched.")
    if DRY_RUN:
        return 0
    if input("Proceed with these rollback actions? Cluster deletion removes workloads in the setup-created cluster. [y/N] ").strip().lower() != "y":
        print("Rollback cancelled")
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
                print(f"Manual restore required; file changed after setup: {target}", file=sys.stderr)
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
    print(f"Rollback finished for run {journal['run_id']}")
    return 0



def bootstrap() -> int:
    """Install or prompt for the native prerequisites Cielo needs."""
    try:
        selected = subprocess.run(["xcode-select", "-p"], text=True, capture_output=True)
    except FileNotFoundError:
        selected = subprocess.CompletedProcess(["xcode-select", "-p"], 127, "", "xcode-select not found")
    if selected.returncode:
        print("Apple Command Line Tools are required. Starting Apple's interactive installer.")
        subprocess.run(["xcode-select", "--install"], check=False)
        print("Finish the installer, then rerun: uv run python cielo.py bootstrap")
        return 2

    if shutil.which("brew"):
        print("Homebrew is already available")
        return 0

    print("Installing Homebrew from its official bootstrap script")
    try:
        with urllib.request.urlopen("https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh", timeout=60) as response:
            installer = response.read().decode("utf-8")
    except Exception as exc:
        print(f"Could not download the Homebrew installer: {exc}", file=sys.stderr)
        return 1
    env = dict(os.environ, NONINTERACTIVE="1")
    result = subprocess.run(["/bin/bash"], input=installer, text=True, env=env)
    if result.returncode:
        print("Homebrew installation failed; fix the reported issue, then rerun bootstrap", file=sys.stderr)
        return result.returncode
    candidate = "/opt/homebrew/bin" if Path("/opt/homebrew/bin/brew").is_file() else "/usr/local/bin"
    os.environ["PATH"] = candidate + os.pathsep + os.environ.get("PATH", "")
    if not shutil.which("brew"):
        print("Homebrew installer completed but brew was not found on the expected paths", file=sys.stderr)
        return 1
    print("Homebrew is ready. Next run: uv run python cielo.py preflight")
    return 0


def main() -> int:
    global RUN_ID, DRY_RUN
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["plan", "preflight", "bootstrap", "apply", "resume", "verify", "rollback"])
    parser.add_argument("run_id", nargs="?")
    parser.add_argument("--dry-run", action="store_true", help="show actions without applying them")
    args = parser.parse_args()
    DRY_RUN = args.dry_run or args.command == "plan"
    if args.command == "plan":
        return plan()
    if args.command == "preflight":
        return preflight()
    if args.command == "bootstrap":
        return bootstrap()
    if args.dry_run and args.command in {"apply", "resume"}:
        return plan()
    if args.command == "verify":
        return verify()
    if args.command == "apply":
        journal = new_journal()
        RUN_ID = journal["run_id"]
        save(journal)
        print(f"Starting setup run {RUN_ID}")
        return execute(journal)
    if args.command == "resume":
        RUN_ID = args.run_id or latest_run()
        journal = load(RUN_ID)
        print(f"Resuming setup run {RUN_ID}")
        return execute(journal)
    RUN_ID = args.run_id or latest_run()
    return rollback(load(RUN_ID))


if __name__ == "__main__":
    raise SystemExit(main())
