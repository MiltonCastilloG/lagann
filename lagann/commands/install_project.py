"""`install-project` command: clone, detect defaults, install deps, register."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Any

from lagann import LagannError
from lagann.git_ops import detect_default_branch, run_git
from lagann.registry import (
    DEFAULT_COPY,
    load_registry,
    registry_path,
    save_registry,
    validate_name,
)

LOCKFILE_COMMANDS = (
    ("pnpm-lock.yaml", ["pnpm install --prefer-offline"]),
    ("package-lock.json", ["npm install"]),
    ("yarn.lock", ["yarn install"]),
)


def _derive_name(url: str) -> str:
    cleaned = url.rstrip("/\\")
    segment = cleaned.rsplit("/", 1)[-1].rsplit(":", 1)[-1]
    if segment.endswith(".git"):
        segment = segment[:-4]
    return segment


def _detect_post_create(proj_dir: Path) -> list[str]:
    for lockfile, commands in LOCKFILE_COMMANDS:
        if (proj_dir / lockfile).is_file():
            return list(commands)
    return []


def run(root: Path, url: str, name: str | None = None) -> dict[str, Any]:
    proj_name = validate_name(name if name is not None else _derive_name(url), "project name")
    reg_file = registry_path(root)
    original_reg_bytes = reg_file.read_bytes() if reg_file.exists() else None
    registry = load_registry(root)

    if proj_name in registry["projects"]:
        raise LagannError(f"Project already registered: {proj_name}")

    proj_rel = f"projects/{proj_name}"
    proj_dir = root / proj_rel
    if proj_dir.exists():
        raise LagannError(f"Project directory already exists: {proj_rel}")

    (root / "projects").mkdir(parents=True, exist_ok=True)
    try:
        run_git(["clone", url, str(proj_dir)], cwd=root)
        default_branch = detect_default_branch(proj_dir)
        post_create = _detect_post_create(proj_dir)

        for cmd in post_create:
            res = subprocess.run(
                cmd, shell=True, cwd=proj_dir, capture_output=True, text=True
            )
            if res.returncode != 0:
                detail = (res.stderr or res.stdout).strip().splitlines()
                msg = detail[-1] if detail else f"Command failed: {cmd}"
                raise LagannError(f"Initial install failed ({cmd}): {msg}")

        entry = {
            "path": proj_rel,
            "url": url,
            "default_branch": default_branch,
            "remote": "origin",
            "copy": list(DEFAULT_COPY),
            "post_create": post_create,
        }
        registry["projects"][proj_name] = entry
        save_registry(root, registry)
        return {"project": proj_name, **entry}
    except Exception:
        if proj_dir.exists():
            shutil.rmtree(proj_dir, ignore_errors=True)
        if original_reg_bytes is None:
            if reg_file.exists():
                reg_file.unlink()
        else:
            reg_file.write_bytes(original_reg_bytes)
        raise
