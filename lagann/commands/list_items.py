"""`list` command: list registered projects and active worktrees."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from lagann.git_ops import is_git_repo, list_worktrees
from lagann.registry import load_registry


def run(root: Path) -> dict[str, Any]:
    registry = load_registry(root)
    projects: list[dict[str, str]] = []
    worktrees: list[dict[str, str]] = []
    worktrees_dir = (root / "worktrees").resolve()

    for name, proj in sorted(registry["projects"].items()):
        projects.append(
            {
                "name": name,
                "path": proj["path"],
                "default_branch": proj["default_branch"],
            }
        )
        base_dir = (root / proj["path"]).resolve()
        if not base_dir.is_dir() or not is_git_repo(base_dir):
            continue
        for wt in list_worktrees(base_dir):
            wt_path = Path(wt["path"]).resolve()
            if (
                wt_path != worktrees_dir
                and wt_path.is_relative_to(worktrees_dir)
                and wt_path.exists()
            ):
                worktrees.append(
                    {
                        "name": wt_path.name,
                        "path": f"worktrees/{wt_path.name}",
                        "project": name,
                        "branch": str(wt.get("branch", "HEAD")),
                    }
                )

    worktrees.sort(key=lambda item: item["name"])
    return {"projects": projects, "worktrees": worktrees}
