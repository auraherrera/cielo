"""Post-install checks for the declared Cielo profile."""

import json
import shutil
from pathlib import Path

from . import config
from .console import colorize, label
from .system import app_present, known_app_paths
from .system import cask_present, command, formula_present, refresh_path


def verify() -> int:
    failures: list[str] = []
    refresh_path()
    _check_package_inventory(failures)
    _check_executables(failures)
    _check_shell_configuration(failures)
    _check_iterm_profiles(failures)
    _check_container_setup(failures)
    if failures:
        _report_failures(failures)
        return 1
    print(f"{label('SUCCESS')} All configured CLI and package checks passed")
    return 0


def _check_package_inventory(failures: list[str]) -> None:
    for name in config.FORMULAE:
        present = formula_present(name) or (name == "podman" and shutil.which("podman"))
        if not present:
            failures.append(f"missing Homebrew formula: {name}")
    for name in config.CASKS:
        installed_app = any(path.exists() for path in known_app_paths(name))
        if not cask_present(name) and not installed_app:
            failures.append(f"missing Homebrew cask: {name}")


def _check_executables(failures: list[str]) -> None:
    commands = [
        ("aws", ["--version"]),
        ("node", ["--version"]),
        ("cdk", ["--version"]),
        ("kubectl", ["version", "--client"]),
        ("kind", ["version"]),
        ("podman", ["--version"]),
        ("tmux", ["-V"]),
    ]
    for executable, args in commands:
        path = shutil.which(executable)
        if not path:
            failures.append(f"missing executable: {executable}")
            continue
        _check_executable(executable, path, args, failures)


def _check_executable(executable: str, path: str, args: list[str], failures: list[str]) -> None:
    result = command([path, *args], check=False)
    if result.returncode:
        failures.append(f"verification failed: {executable}")
    output = result.stdout + result.stderr
    if executable == "aws" and "aws-cli/2." not in output:
        failures.append("AWS CLI v2 is required")
    if executable == "node":
        _check_node_version(result.stdout or result.stderr, failures)
    if executable == "cdk" and not (result.stdout or result.stderr).strip().startswith("2."):
        failures.append("AWS CDK v2 is required")


def _check_node_version(output: str, failures: list[str]) -> None:
    version = output.strip().lstrip("v")
    try:
        major = int(version.split(".", 1)[0])
    except ValueError:
        failures.append("could not parse Node.js version")
        return
    if major < 22:
        failures.append("AWS CDK requires Node.js 22.x or later")


def _check_shell_configuration(failures: list[str]) -> None:
    home = Path.home()
    omz = home / ".oh-my-zsh" / "oh-my-zsh.sh"
    managed_zsh = home / ".config" / "cielo" / "zshrc"
    user_zsh = home / ".zshrc"
    if not omz.is_file():
        failures.append("Oh My Zsh is missing")
    shell_config = managed_zsh.read_text(errors="replace") if managed_zsh.is_file() else ""
    if "antigen apply" not in shell_config:
        failures.append("managed Antigen configuration is missing")
    _check_catppuccin_zsh_theme(home, shell_config, failures)
    if not user_zsh.is_file() or "cielo managed loader" not in user_zsh.read_text(errors="replace"):
        failures.append(".zshrc setup loader is missing")
    if shutil.which("zsh") and managed_zsh.is_file() and command(["zsh", "-n", str(managed_zsh)], check=False).returncode:
        failures.append("managed Zsh configuration has a syntax error")


def _check_catppuccin_zsh_theme(home: Path, shell_config: str, failures: list[str]) -> None:
    theme = home / ".config" / "cielo" / "catppuccin_macchiato-zsh-syntax-highlighting.zsh"
    if not theme.is_file() or "ZSH_HIGHLIGHT_STYLES" not in theme.read_text(errors="replace"):
        failures.append("Catppuccin syntax-highlighting theme is missing")
    source_position = shell_config.find("catppuccin_macchiato-zsh-syntax-highlighting.zsh")
    apply_position = shell_config.find("antigen apply")
    if source_position < 0 or apply_position < 0 or source_position > apply_position:
        failures.append("Catppuccin syntax-highlighting theme must load before the Antigen plugin")


def _check_iterm_profiles(failures: list[str]) -> None:
    profiles_path = Path.home() / "Library" / "Application Support" / "iTerm2" / "DynamicProfiles" / "cielo.json"
    try:
        profiles = json.loads(profiles_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        failures.append("Cielo iTerm2 Dynamic Profiles are missing or invalid")
        return
    names = {profile.get("Name") for profile in profiles.get("Profiles", [])}
    expected_names = {"Cielo Default", "Cielo Floating"}
    if profiles.get("_CieloManaged") is not True or not expected_names.issubset(names):
        failures.append("Cielo iTerm2 Dynamic Profiles are incomplete")


def _check_container_setup(failures: list[str]) -> None:
    if not app_present():
        failures.append("Podman Desktop is missing from /Applications")
    podman = shutil.which("podman")
    if not podman or command([podman, "info"], check=False).returncode:
        failures.append("Podman engine/machine is not ready")
    _check_kind_cluster(failures)


def _check_kind_cluster(failures: list[str]) -> None:
    if not shutil.which("kind"):
        return
    clusters = command(["kind", "get", "clusters"], check=False)
    if clusters.returncode or "cielo" not in clusters.stdout.split():
        failures.append("local kind cluster 'cielo' is missing")
        return
    if command(["kubectl", "cluster-info", "--context", "kind-cielo"], check=False).returncode:
        failures.append("local kind cluster failed kubectl verification")


def _report_failures(failures: list[str]) -> None:
    for failure in failures:
        print(colorize(f"FAIL: {failure}", "red"))
