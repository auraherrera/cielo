"""Post-install checks for the declared Cielo profile."""

import json
import shutil
from pathlib import Path

from . import config
from .console import colorize, label
from .system import app_present, known_app_paths
from .system import cask_present, command, formula_present, refresh_path

def verify() -> int:
    failures = []
    refresh_path()
    for name in config.FORMULAE:
        if not formula_present(name) and not (name == "podman" and shutil.which("podman")):
            failures.append(f"missing Homebrew formula: {name}")
    for name in config.CASKS:
        if not cask_present(name) and not any(path.exists() for path in known_app_paths(name)):
            failures.append(f"missing Homebrew cask: {name}")
    for exe, args in [("aws", ["--version"]), ("node", ["--version"]), ("cdk", ["--version"]), ("kubectl", ["version", "--client"]), ("kind", ["version"]), ("podman", ["--version"]), ("tmux", ["--version"])]:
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
    catppuccin_theme = Path.home() / ".config" / "cielo" / "catppuccin_mocha-zsh-syntax-highlighting.zsh"
    if not catppuccin_theme.is_file() or "ZSH_HIGHLIGHT_STYLES" not in catppuccin_theme.read_text(errors="replace"):
        failures.append("Catppuccin syntax-highlighting theme is missing")
    shell_config = managed_zsh.read_text(errors="replace") if managed_zsh.is_file() else ""
    theme_source_position = shell_config.find("catppuccin_mocha-zsh-syntax-highlighting.zsh")
    antigen_apply_position = shell_config.find("antigen apply")
    if theme_source_position < 0 or antigen_apply_position < 0 or theme_source_position > antigen_apply_position:
        failures.append("Catppuccin syntax-highlighting theme must load before the Antigen plugin")
    if not user_zsh.is_file() or "cielo managed loader" not in user_zsh.read_text(errors="replace"):
        failures.append(".zshrc setup loader is missing")
    dynamic_profiles = Path.home() / "Library" / "Application Support" / "iTerm2" / "DynamicProfiles" / "cielo.json"
    try:
        profiles = json.loads(dynamic_profiles.read_text(encoding="utf-8"))
        names = {profile.get("Name") for profile in profiles.get("Profiles", [])}
        if profiles.get("_CieloManaged") is not True or not {"Cielo Default", "Cielo Floating"}.issubset(names):
            failures.append("Cielo iTerm2 Dynamic Profiles are incomplete")
    except (OSError, ValueError):
        failures.append("Cielo iTerm2 Dynamic Profiles are missing or invalid")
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
            print(colorize(f"FAIL: {failure}", "red"))
        return 1
    print(f"{label('SUCCESS')} All configured CLI and package checks passed")
    return 0
