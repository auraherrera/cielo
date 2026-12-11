"""Command-line interface for Cielo."""

import argparse
import os
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

from . import config
from .console import colorize, label
from .journal import latest_run, load, new_journal, save
from .rollback import rollback
from .runner import execute
from .system import app_present, cask_present, formula_present, known_app_paths
from .verification import verify

def plan() -> int:
    print(colorize("Setup plan (no changes):", "bold"))
    for name in config.FORMULAE:
        print(f"  {label('INSTALL')} Homebrew formula: {name}")
    for name in config.CASKS:
        print(f"  {label('INSTALL')} Homebrew cask: {name}")
    print("  Install AWS CLI v2 via Homebrew and verify version 2")
    print("  Install AWS CDK v2 with npm (requires Node.js LTS 22+)")
    print("  Install Oh My Zsh and configure Antigen")
    print("  Install the Roboto Mono Powerline font and configure Cielo iTerm2 profiles")
    print("  Install Podman Desktop and Podman CLI through Homebrew")
    print("  Install Spotify through Homebrew")
    print("  Import the Cielo Catppuccin VS Code profile interactively from config/vscode/cielo.code-profile")
    print("  Complete Podman Desktop machine onboarding before creating the kind cluster")
    print("  Create and verify local kind cluster with the Podman provider")
    return 0

def _report_homebrew_inventory(has_brew: bool) -> None:
    if not has_brew:
        print(f"{label('ACTION')} Homebrew bootstrap is required before package installation.")
    for name in config.FORMULAE:
        state = "PRESENT" if has_brew and formula_present(name) else "INSTALL"
        print(f"  {label(state)} Homebrew formula {name}")
    for name in config.CASKS:
        _report_cask(name, has_brew)


def _report_cask(name: str, has_brew: bool) -> None:
    if has_brew and cask_present(name):
        print(f"  {label('PRESENT')} Homebrew cask {name}")
    elif any(path.exists() for path in known_app_paths(name)):
        print(f"  {label('PRESERVE')} existing {name} app; not Homebrew-managed")
    else:
        print(f"  {label('INSTALL')} Homebrew cask {name}")


def _report_user_configuration() -> None:
    omz = Path.home() / ".oh-my-zsh"
    managed = Path.home() / ".config" / "cielo" / "zshrc"
    rc = Path.home() / ".zshrc"
    print(f"  {label('PRESENT' if (omz / 'oh-my-zsh.sh').is_file() else 'INSTALL')} Oh My Zsh")
    print(f"  {label('PRESENT' if managed.exists() else 'CREATE')} managed Antigen config at {managed}")
    print(f"  {label('PRESENT' if rc.exists() else 'CREATE')} ~/.zshrc loader")
    print(f"  {label('READY' if app_present() and shutil.which('podman') else 'CHECK')} Podman Desktop and CLI onboarding")
    print(f"  {label('PRESENT' if shutil.which('aws') else 'INSTALL')} AWS CLI (verify v2)")
    print(f"  {label('PRESENT' if shutil.which('cdk') else 'INSTALL')} AWS CDK v2 in ~/.local (requires Node LTS)")
    dynamic_profiles = Path.home() / "Library" / "Application Support" / "iTerm2" / "DynamicProfiles" / "cielo.json"
    print(f"  {label('PRESENT' if dynamic_profiles.is_file() else 'CREATE')} Cielo iTerm2 Dynamic Profiles at {dynamic_profiles}")
    print("  AFTER onboarding: create local kind cluster 'cielo' with the Podman provider")


def preflight() -> int:
    print("Read-only preflight; no setup changes will be made.")
    version_result = subprocess.run(["sw_vers", "-productVersion"], text=True, capture_output=True)
    version = version_result.stdout.strip() if version_result.returncode == 0 else "unknown macOS"
    brew_path = shutil.which("brew")
    print(f"Target: {os.uname().machine}, macOS {version}; Homebrew: {brew_path or 'not on PATH'}")
    _report_homebrew_inventory(bool(brew_path))
    _report_user_configuration()
    print("No AWS or GitHub credentials will be created or copied.")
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
        print("Finish the installer, then rerun: uv run cielo bootstrap")
        return 2

    if shutil.which("brew"):
        print("Homebrew is already available")
        return 0

    print("Installing Homebrew from its official bootstrap script")
    try:
        with urllib.request.urlopen("https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh", timeout=60) as response:
            installer = response.read().decode("utf-8")
    except Exception as exc:
        print(colorize(f"ERROR: Could not download the Homebrew installer: {exc}", "red", sys.stderr), file=sys.stderr)
        return 1
    env = dict(os.environ, NONINTERACTIVE="1")
    result = subprocess.run(["/bin/bash"], input=installer, text=True, env=env)
    if result.returncode:
        print(colorize("ERROR: Homebrew installation failed; fix the reported issue, then rerun bootstrap", "red", sys.stderr), file=sys.stderr)
        return result.returncode
    candidate = "/opt/homebrew/bin" if Path("/opt/homebrew/bin/brew").is_file() else "/usr/local/bin"
    os.environ["PATH"] = candidate + os.pathsep + os.environ.get("PATH", "")
    if not shutil.which("brew"):
        print(colorize("ERROR: Homebrew installer completed but brew was not found on the expected paths", "red", sys.stderr), file=sys.stderr)
        return 1
    print("Homebrew is ready. Next run: uv run cielo preflight")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["plan", "preflight", "bootstrap", "apply", "resume", "verify", "rollback"])
    parser.add_argument("run_id", nargs="?")
    parser.add_argument("--dry-run", action="store_true", help="show actions without applying them")
    args = parser.parse_args()

    if args.command == "plan":
        return plan()
    if args.command == "preflight":
        return preflight()
    if args.command == "bootstrap":
        return bootstrap()
    if args.command == "verify":
        return verify()
    if args.command in {"apply", "resume"} and args.dry_run:
        return plan()
    if args.command == "apply":
        journal = new_journal()
        save(journal)
        print(f"{label('ACTION')} Starting setup run {journal['run_id']}")
        return execute(journal)
    if args.command == "resume":
        run_id = args.run_id or latest_run()
        journal = load(run_id)
        print(f"{label('ACTION')} Resuming setup run {run_id}")
        return execute(journal)
    run_id = args.run_id or latest_run()
    return rollback(load(run_id), dry_run=args.dry_run)


if __name__ == "__main__":
    raise SystemExit(main())
