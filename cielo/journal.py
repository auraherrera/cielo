"""Durable, secret-free run journals and status transitions."""

import hashlib
import json
import os
import time
import uuid
from pathlib import Path
from typing import Any

from .config import PROFILE, STATE_ROOT

def now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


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
        "profile": PROFILE,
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
