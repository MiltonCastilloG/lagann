"""`sync` command: bootstrap dirs, sync hosts, regenerate workspace."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from lagann.host_sync import sync_hosts
from lagann.registry import ensure_registry
from lagann.workspace import regenerate_workspace


def run(root: Path) -> dict[str, Any]:
    for rel in ("projects", "worktrees", "runtime/skills", "runtime/agents"):
        (root / rel).mkdir(parents=True, exist_ok=True)

    ensure_registry(root)
    host_result = sync_hosts(root)
    ws_path = regenerate_workspace(root)

    return {
        "workspace": ws_path.name,
        "skills": host_result["skills"],
        "agents": host_result["agents"],
        "modes": host_result["modes"],
    }
