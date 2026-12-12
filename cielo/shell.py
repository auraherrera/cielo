"""Oh My Zsh and user shell configuration with backups."""

import os
import shutil
import stat
from pathlib import Path
from typing import Any

from . import config
from .journal import digest, managed_backup_path, set_status, step_record
from .system import brew, command

def write_managed_file(
    journal: dict[str, Any], key: str, target: Path, content: str,
    ownership_marker: bytes = b"# Managed by cielo.",
) -> None:
    wanted = content.encode()
    rec = step_record(journal, key)
    existing = target.read_bytes() if target.exists() else None
    existing_hash = digest(existing) if existing is not None else None
    if existing == wanted:
        set_status(journal, key, "succeeded", changed_by_run=bool(rec.get("changed_by_run", False)))
        return
    already_written = _validate_managed_file_state(rec, existing, existing_hash, target, ownership_marker)
    if already_written:
        set_status(journal, key, "succeeded", changed_by_run=True)
        return
    backup_path = _backup_managed_file(journal, key, rec, existing)
    before_mode = stat.S_IMODE(target.stat().st_mode) if target.exists() else None
    set_status(journal, key, "running", before_hash=digest(existing) if existing is not None else None,
               before_exists=existing is not None, before_mode=before_mode, backup=str(backup_path) if backup_path else None,
               desired_hash=digest(wanted), changed_by_run=True)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_name(target.name + ".cielo.tmp")
    temp.write_bytes(wanted)
    os.chmod(temp, before_mode if before_mode is not None else 0o600)
    temp.replace(target)
    if target.read_bytes() != wanted:
        raise RuntimeError(f"File verification failed: {target}")
    set_status(journal, key, "succeeded", after_hash=digest(wanted))


def _validate_managed_file_state(
    record: dict[str, Any], existing: bytes | None, existing_hash: str | None,
    target: Path, ownership_marker: bytes,
) -> bool:
    state = record.get("status")
    if state == "running":
        matches_after_hash = existing_hash == record.get("after_hash")
        if matches_after_hash:
            matches_desired_hash = existing_hash == record.get("desired_hash")
            if matches_desired_hash:
                return True
        elif existing_hash != record.get("before_hash"):
            raise RuntimeError(f"Managed file changed during setup; review before updating: {target}")
    elif state == "succeeded" and existing_hash != record.get("after_hash"):
        raise RuntimeError(f"Managed file changed since setup; review before updating: {target}")
    elif state not in {"running", "succeeded"} and existing is not None and ownership_marker not in existing:
        raise RuntimeError(f"Refusing to overwrite existing file: {target}")
    return False


def _backup_managed_file(
    journal: dict[str, Any], key: str, rec: dict[str, Any], existing: bytes | None,
) -> Path | None:
    backup = managed_backup_path(journal["run_id"], key)
    if rec.get("backup"):
        if rec["backup"] != str(backup) or not backup.is_file():
            raise RuntimeError(f"Recorded Cielo backup is missing or invalid: {backup}")
        return backup
    if existing is None:
        return None
    backup.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    backup = managed_backup_path(journal["run_id"], key)
    try:
        with backup.open("xb") as stream:
            stream.write(existing)
    except FileExistsError as exc:
        raise RuntimeError(f"Unexpected existing Cielo backup: {backup}") from exc
    os.chmod(backup, 0o600)
    return backup


def append_managed_block(journal: dict[str, Any], key: str, target: Path, marker: str, block: str) -> None:
    rec = step_record(journal, key)
    target_existed = target.exists()
    existing = target.read_bytes() if target_existed else b""
    text = existing.decode(errors="replace")
    if marker in text:
        changed = bool(rec.get("changed_by_run")) or rec.get("status") == "running"
        set_status(journal, key, "succeeded", changed_by_run=changed, after_hash=digest(existing))
        return
    updated = (text.rstrip() + block).encode()
    before_mode = stat.S_IMODE(target.stat().st_mode) if target.exists() else None
    backup_path = _backup_managed_file(journal, key, rec, existing if target_existed else None)
    set_status(journal, key, "running", before_hash=digest(existing) if target.exists() else None,
               before_exists=target_existed, before_mode=before_mode, backup=str(backup_path) if backup_path else None,
               desired_hash=digest(updated), changed_by_run=True)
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
    command(["git", "clone", "--depth", "1", "https://github.com/ohmyzsh/ohmyzsh.git", str(target)])
    if not (target / "oh-my-zsh.sh").is_file():
        raise RuntimeError("Oh My Zsh clone is missing oh-my-zsh.sh")
    set_status(journal, key, "succeeded", installed_by_run=True)


def ensure_shell_config(journal: dict[str, Any]) -> None:
    prefix = command([brew(), "--prefix"]).stdout.strip() or "/opt/homebrew"
    node_prefix = command([brew(), "--prefix", "node@24"], check=False).stdout.strip()
    node_path = f'{node_prefix}/bin:' if node_prefix else ""
    theme_source = config.PROJECT_ROOT / "config" / "zsh" / "catppuccin_macchiato-zsh-syntax-highlighting.zsh"
    theme_content = "# Managed by cielo. Source: Catppuccin Macchiato for zsh-syntax-highlighting.\n" + theme_source.read_text(encoding="utf-8")
    theme_target = Path.home() / ".config" / "cielo" / "catppuccin_macchiato-zsh-syntax-highlighting.zsh"
    write_managed_file(journal, "catppuccin-zsh-highlighting", theme_target, theme_content)
    shell_config = f'''# Managed by cielo. Edit the project source, not this generated file.
export PATH="{node_path}/opt/podman/bin:$HOME/.local/bin:{prefix}/bin:{prefix}/sbin:$PATH"
source "{prefix}/share/antigen/antigen.zsh"
antigen use oh-my-zsh
antigen bundle git
antigen bundle pip
antigen bundle command-not-found
antigen bundle tmux
antigen bundle chrissicool/zsh-256color
antigen bundle agkozak/zsh-z
antigen bundle zsh-users/zsh-syntax-highlighting
source "$HOME/.config/cielo/catppuccin_macchiato-zsh-syntax-highlighting.zsh"
antigen theme af-magic
antigen apply
'''
    rc = Path.home() / ".zshrc"
    managed = Path.home() / ".config" / "cielo" / "zshrc"
    loader = '''\n# >>> cielo managed loader >>>\n[ -f "$HOME/.config/cielo/zshrc" ] && source "$HOME/.config/cielo/zshrc"\n# <<< cielo managed loader <<<\n'''
    write_managed_file(journal, "managed-zshrc", managed, shell_config)
    append_managed_block(journal, "zshrc-loader", rc, "# >>> cielo managed loader >>>", loader)
