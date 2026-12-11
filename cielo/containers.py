"""Podman readiness and the Cielo-owned local kind cluster."""

import json
import os
import shutil
import subprocess
import sys
from typing import Any

from .config import CLUSTER_NAME
from .console import label
from .journal import now, set_status, step_record
from .system import app_present, command

def ensure_podman(journal: dict[str, Any]) -> bool:
    key = "podman-desktop-onboarding"
    if not app_present():
        set_status(journal, key, "needs_manual_action", url="https://podman-desktop.io")
        print(f"{label('ACTION')} Podman Desktop was not detected; install it from https://podman-desktop.io, then run uv run cielo resume")
        return False
    if not shutil.which("podman"):
        set_status(journal, key, "needs_manual_action", url="https://podman-desktop.io/docs/installation/macos-install")
        print(f"{label('ACTION')} Podman CLI was not detected. Complete Podman installation in Podman Desktop or check its CLI path, then run uv run cielo resume")
        return False
    machines = command(["podman", "machine", "list", "--format", "json"], check=False)
    if machines.returncode != 0:
        set_status(journal, key, "needs_manual_action", detail="Create a Podman machine in Podman Desktop, then resume")
        print(f"{label('ACTION')} Create a Podman machine in Podman Desktop, then run uv run cielo resume")
        return False
    try:
        parsed = json.loads(machines.stdout or "[]")
    except json.JSONDecodeError:
        parsed = []
    if not parsed:
        set_status(journal, key, "needs_manual_action", detail="Create a Podman machine in Podman Desktop, then resume")
        print(f"{label('ACTION')} Create a Podman machine in Podman Desktop, then run uv run cielo resume")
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
    if existing.returncode == 0 and CLUSTER_NAME in existing.stdout.split():
        owned = bool(rec.get("created_by_run") or (rec.get("status") == "running" and rec.get("not_present_before")))
        verify = command(["kubectl", "cluster-info", "--context", f"kind-{CLUSTER_NAME}"], check=False)
        if verify.returncode:
            raise RuntimeError("kind cluster exists but kubectl could not verify it")
        set_status(journal, key, "succeeded", created_by_run=owned)
        return True
    rec = step_record(journal, key)
    if rec.get("status") == "running" and rec.get("not_present_before"):
        rec["created_by_run"] = True
    set_status(journal, key, "running", not_present_before=True, created_by_run=bool(rec.get("created_by_run", False)))
    env = dict(os.environ, KIND_EXPERIMENTAL_PROVIDER="podman")
    result = subprocess.run(["kind", "create", "cluster", "--name", CLUSTER_NAME], env=env, text=True, capture_output=True)
    print(result.stdout, end="" if result.stdout.endswith("\n") or not result.stdout else "\n")
    if result.stderr:
        print(result.stderr, file=sys.stderr)
    if result.returncode:
        raise RuntimeError("kind cluster creation failed; inspect Podman machine, then resume")
    verify = command(["kubectl", "cluster-info", "--context", f"kind-{CLUSTER_NAME}"], check=False)
    if verify.returncode:
        raise RuntimeError("kind cluster exists but kubectl could not verify it")
    set_status(journal, key, "succeeded", created_by_run=True)
    return True
