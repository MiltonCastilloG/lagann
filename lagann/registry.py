"""Local registry (lagann-workspace.json) and path/owner resolution."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from lagann import LagannError
from lagann.git_ops import is_git_repo, run_git

REGISTRY_FILENAME = "lagann-workspace.json"
DEFAULT_COPY = ["**/.env", "**/.env.*"]


def validate_name(value: str, label: str = "name") -> str:
    if (
        not value
        or value in {".", ".."}
        or "/" in value
        or "\\" in value
        or any(ch.isspace() for ch in value)
    ):
        raise LagannError(f"Invalid {label}: {value!r}")
    return value


def registry_path(root: Path) -> Path:
    return root / REGISTRY_FILENAME


def empty_registry() -> dict[str, Any]:
    return {"version": 1, "projects": {}}


def load_registry(root: Path) -> dict[str, Any]:
    path = registry_path(root)
    if not path.exists():
        return empty_registry()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise LagannError(f"Invalid JSON in {REGISTRY_FILENAME}: {exc.msg}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("projects"), dict):
        raise LagannError(f"Invalid schema in {REGISTRY_FILENAME}")
    return data


def save_registry(root: Path, data: dict[str, Any]) -> None:
    path = registry_path(root)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def ensure_registry(root: Path) -> dict[str, Any]:
    path = registry_path(root)
    if not path.exists():
        data = empty_registry()
        save_registry(root, data)
        return data
    return load_registry(root)


def resolve_worktree_path(root: Path, worktree_arg: str) -> Path:
    raw = Path(worktree_arg)
    if not raw.is_absolute() and len(raw.parts) == 1 and raw.name not in {".", ".."}:
        return (root / "worktrees" / raw.name).resolve()
    if not raw.is_absolute():
        return (root / raw).resolve()
    return raw.resolve()


def ensure_inside_worktrees(root: Path, path: Path) -> Path:
    worktrees_dir = (root / "worktrees").resolve()
    resolved = path.resolve()
    if resolved == worktrees_dir or not resolved.is_relative_to(worktrees_dir):
        raise LagannError(f"Refusing path outside worktrees/: {path}")
    return resolved


def find_owning_project(
    root: Path, worktree_path: Path, registry: dict[str, Any]
) -> tuple[str, dict[str, Any]]:
    if not is_git_repo(worktree_path):
        raise LagannError(f"Not a git worktree: {worktree_path}")
    raw_common = run_git(
        ["rev-parse", "--git-common-dir"], cwd=worktree_path
    ).stdout.strip()
    common_dir = (worktree_path / raw_common).resolve()

    for name, proj in registry.get("projects", {}).items():
        proj_dir = (root / proj["path"]).resolve()
        if not proj_dir.exists() or not is_git_repo(proj_dir):
            continue
        proj_common_raw = run_git(
            ["rev-parse", "--git-common-dir"], cwd=proj_dir
        ).stdout.strip()
        if (proj_dir / proj_common_raw).resolve() == common_dir:
            return name, proj

    raise LagannError(
        f"Worktree does not belong to any registered project: {worktree_path.name}"
    )
