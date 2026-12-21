"""Regenerate lagann.code-workspace."""

from __future__ import annotations

import json
from pathlib import Path

from lagann.git_ops import is_git_repo

WORKSPACE_FILENAME = "lagann.code-workspace"


def regenerate_workspace(root: Path) -> Path:
    folders: list[dict[str, str]] = [{"name": "Lagann", "path": "."}]
    worktrees_dir = root / "worktrees"
    if worktrees_dir.is_dir():
        for entry in sorted(worktrees_dir.iterdir(), key=lambda p: p.name):
            if entry.is_dir() and is_git_repo(entry):
                folders.append({"name": entry.name, "path": f"worktrees/{entry.name}"})

    payload = {
        "folders": folders,
        "settings": {
            "git.autoRepositoryDetection": True,
        },
    }
    out_path = root / WORKSPACE_FILENAME
    out_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return out_path
