"""Operating-system commands, Homebrew inventory, and app locations."""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from . import config

def command(args: list[str], check: bool = True, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    """Run one command, capture its output, and raise a readable error on failure."""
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
        raise RuntimeError("Homebrew is not available; run uv run cielo bootstrap")
    return value


def refresh_path() -> None:
    brew_prefix = command([brew(), "--prefix"], check=False).stdout.strip()
    prefix = ""
    if formula_present("node@24"):
        result = command([brew(), "--prefix", "node@24"], check=False)
        prefix = result.stdout.strip()
    additions = [str(Path.home() / ".local" / "bin")]
    if brew_prefix:
        additions[0:0] = [str(Path(brew_prefix) / "bin"), str(Path(brew_prefix) / "sbin")]
    if Path("/opt/podman/bin/podman").is_file():
        additions.insert(0, "/opt/podman/bin")
    if prefix:
        additions.insert(0, str(Path(prefix) / "bin"))
    current = os.environ.get("PATH", "").split(os.pathsep)
    os.environ["PATH"] = os.pathsep.join(dict.fromkeys(additions + current))


def formula_present(name: str) -> bool:
    return name in homebrew_items("formula")


def cask_present(name: str) -> bool:
    return name in homebrew_items("cask")


def homebrew_items(kind: str) -> set[str]:
    with tempfile.TemporaryDirectory(prefix="cielo-brew-") as temp_root:
        cache = Path(temp_root) / "cache"
        logs = Path(temp_root) / "logs"
        cache.mkdir()
        logs.mkdir()
        env = dict(
            os.environ,
            HOMEBREW_NO_AUTO_UPDATE="1",
            HOMEBREW_NO_INSTALL_FROM_API="1",
            HOMEBREW_CACHE=str(cache),
            HOMEBREW_LOGS=str(logs),
        )
        result = subprocess.run(
            [brew(), "list", f"--{kind}", "--full-name"],
            text=True,
            capture_output=True,
            env=env,
        )
    if result.returncode:
        detail = result.stderr.strip().splitlines()[-1] if result.stderr.strip() else "unknown Homebrew error"
        raise RuntimeError(f"Could not inspect Homebrew {kind} inventory: {detail}")
    return {line.strip() for line in result.stdout.splitlines() if line.strip()}


def known_app_paths(name: str) -> list[Path]:
    paths = {
        "conductor": [Path("/Applications/Conductor.app"), Path.home() / "Applications" / "Conductor.app"],
        "iterm2": [Path("/Applications/iTerm.app"), Path("/Applications/iTerm2.app"), Path.home() / "Applications" / "iTerm.app"],
        "pycharm": [Path("/Applications/PyCharm.app"), Path.home() / "Applications" / "PyCharm.app"],
        "podman-desktop": [Path("/Applications/Podman Desktop.app"), Path.home() / "Applications" / "Podman Desktop.app"],
        "spotify": [Path("/Applications/Spotify.app"), Path.home() / "Applications" / "Spotify.app"],
        "visual-studio-code": [Path("/Applications/Visual Studio Code.app"), Path.home() / "Applications" / "Visual Studio Code.app"],
    }
    return paths.get(name, [])


def verify_brew_item(kind: str, name: str) -> None:
    if kind == "cask":
        _verify_cask(name)
        return
    if name == "antigen":
        _verify_antigen()
        return
    if name == "node@24":
        _verify_node()
        return
    executable = _formula_executable(name)
    if not executable or not shutil.which(executable):
        raise RuntimeError(f"Homebrew formula {name} did not provide its expected executable")
    result = command([shutil.which(executable), *_version_args(executable)], check=False)
    output = result.stdout + result.stderr
    if result.returncode:
        raise RuntimeError(f"Could not verify {executable}")
    if executable == "aws" and "aws-cli/2." not in output:
        raise RuntimeError("AWS CLI v2 is required")


def _verify_cask(name: str) -> None:
    if name == "font-roboto-mono-for-powerline":
        font = Path.home() / "Library" / "Fonts" / "Roboto Mono Light for Powerline.ttf"
        if not font.is_file():
            raise RuntimeError("Roboto Mono Powerline font cask is installed but its Light font file was not found")
        return
    if not any(path.exists() for path in known_app_paths(name)):
        raise RuntimeError(f"Homebrew cask {name} is installed but its app bundle was not found")


def _verify_antigen() -> None:
    prefix = subprocess.run([brew(), "--prefix"], text=True, capture_output=True, check=True).stdout.strip()
    if not (Path(prefix) / "share" / "antigen" / "antigen.zsh").is_file():
        raise RuntimeError("Antigen formula is installed but antigen.zsh is missing")


def _verify_node() -> None:
    refresh_path()
    node = shutil.which("node")
    result = command([node, "--version"], check=False) if node else None
    version = result.stdout.strip().lstrip("v") if result else ""
    if not version.startswith("24."):
        raise RuntimeError(f"Expected Node.js 24 LTS; found {version or 'no node executable'}")


def _formula_executable(name: str) -> str | None:
    return {
        "awscli": "aws", "gh": "gh", "kind": "kind", "kubectl": "kubectl",
        "kubernetes-cli": "kubectl", "podman": "podman", "tmux": "tmux",
    }.get(name)


def _version_args(executable: str) -> list[str]:
    if executable == "tmux":
        return ["-V"]
    if executable in {"aws", "gh", "podman"}:
        return ["--version"]
    if executable == "kubectl":
        return ["version", "--client"]
    return ["version"]


def npm_package_present(package: str) -> bool:
    npm = shutil.which("npm")
    if not npm:
        return False
    result = command([npm, "list", "--global", "--prefix", str(Path.home() / ".local"), "--depth=0", package], check=False)
    return result.returncode == 0


def app_present() -> bool:
    return any(path.exists() for path in known_app_paths("podman-desktop"))
