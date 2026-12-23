"""`create` command: create a project worktree, copy configs, run post_create."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Any

from lagann import LagannError
from lagann.git_ops import current_branch, run_git
from lagann.registry import load_registry, validate_name
from lagann.workspace import regenerate_workspace


def _copy_whitelisted_files(
    base_dir: Path, wt_path: Path, patterns: list[str]
) -> tuple[list[str], list[str]]:
    copied: list[str] = []
    warnings: list[str] = []
    for pattern in patterns:
        matches: list[Path] = []
        for candidate in sorted(base_dir.glob(pattern)):
            rel = candidate.relative_to(base_dir)
            if "node_modules" in rel.parts or ".git" in rel.parts:
                continue
            if candidate.is_file():
                matches.append(candidate)
        if not matches:
            warnings.append(f"No files matched copy pattern: {pattern}")
            continue
        for src in matches:
            rel = src.relative_to(base_dir)
            dst = wt_path / rel
            if dst.exists():  # tracked by git, or already copied by another pattern
                continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            copied.append(str(rel))
    return copied, warnings


def run(
    root: Path,
    project: str,
    slug: str,
    branch_type: str = "feature",
    branch: str | None = None,
    skip_pull: bool = False,
) -> dict[str, Any]:
    validate_name(slug, "slug")
    registry = load_registry(root)
    proj = registry["projects"].get(project)
    if proj is None:
        raise LagannError(f"Unknown project: {project}")

    base_dir = (root / proj["path"]).resolve()
    if not base_dir.is_dir():
        raise LagannError(f"Project directory not found: {proj['path']}")

    wt_name = f"{project}-{slug}"
    wt_rel = f"worktrees/{wt_name}"
    wt_path = root / wt_rel
    if wt_path.exists():
        raise LagannError(f"Worktree already exists: {wt_rel}")

    default_branch = proj["default_branch"]
    remote = proj.get("remote", "origin")
    target_branch = branch or f"{branch_type}/{slug}"
    warnings: list[str] = []

    if not skip_pull:
        try:
            if current_branch(base_dir) != default_branch:
                run_git(["checkout", default_branch], cwd=base_dir)
            run_git(["pull", remote, default_branch], cwd=base_dir)
        except LagannError as exc:
            warnings.append(f"Pull skipped/failed: {exc}")

    (root / "worktrees").mkdir(parents=True, exist_ok=True)
    run_git(
        ["worktree", "add", "-b", target_branch, str(wt_path), default_branch],
        cwd=base_dir,
    )

    copied, copy_warnings = _copy_whitelisted_files(
        base_dir, wt_path, proj.get("copy", [])
    )
    warnings.extend(copy_warnings)

    for cmd in proj.get("post_create", []):
        res = subprocess.run(
            cmd, shell=True, cwd=wt_path, capture_output=True, text=True
        )
        if res.returncode != 0:
            detail = (res.stderr or res.stdout).strip().splitlines()
            msg = detail[-1] if detail else f"Command failed: {cmd}"
            raise LagannError(f"post_create failed ({cmd}): {msg}")

    regenerate_workspace(root)
    return {
        "project": project,
        "worktree": wt_name,
        "path": wt_rel,
        "branch": target_branch,
        "copied": copied,
        "warnings": warnings,
    }
