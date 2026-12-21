"""Sync runtime/ skills and agents into Cursor, Claude Code, and Antigravity."""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any

from lagann import LagannError


def _remove_path(path: Path) -> None:
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.is_dir():
        shutil.rmtree(path)


def _link_or_copy(src: Path, dst: Path) -> str:
    try:
        dst.parent.mkdir(parents=True, exist_ok=True)
        _remove_path(dst)
    except OSError as exc:
        raise LagannError(f"Failed preparing host target {dst}: {exc}") from exc

    rel_target = os.path.relpath(src, dst.parent)
    try:
        os.symlink(rel_target, dst, target_is_directory=src.is_dir())
        return "symlink"
    except OSError:
        try:
            if src.is_dir():
                shutil.copytree(src, dst)
            else:
                shutil.copy2(src, dst)
            return "copy"
        except OSError as exc:
            raise LagannError(f"Failed syncing {src} to {dst}: {exc}") from exc


def _render_antigravity_agent(src: Path, dst: Path) -> None:
    content = src.read_text(encoding="utf-8")
    meta: dict[str, str] = {}
    body = content

    if content.startswith("---\n") or content.startswith("---\r\n"):
        lines = content.splitlines(keepends=True)
        end_idx = None
        for idx in range(1, len(lines)):
            if lines[idx].strip() == "---":
                end_idx = idx
                break
        if end_idx is not None:
            for raw in lines[1:end_idx]:
                if ":" in raw:
                    key, val = raw.split(":", 1)
                    key = key.strip()
                    val = val.strip()
                    if key:
                        meta[key] = val
            body = "".join(lines[end_idx + 1 :]).lstrip("\r\n")

    name = meta.pop("name", src.stem)
    description = meta.pop("description", f"{name} agent")
    meta.pop("subagent", None)
    meta.pop("mainAgent", None)

    header_lines = [
        "---",
        f"name: {name}",
        f"description: {description}",
        "subagent: true",
        "mainAgent: false",
    ]
    for key, val in meta.items():
        header_lines.append(f"{key}: {val}")
    header_lines.append("---")

    rendered = "\n".join(header_lines) + "\n\n" + body
    try:
        dst.parent.mkdir(parents=True, exist_ok=True)
        _remove_path(dst)
        dst.write_text(rendered, encoding="utf-8")
    except OSError as exc:
        raise LagannError(f"Failed rendering Antigravity agent {dst}: {exc}") from exc


def sync_hosts(root: Path) -> dict[str, Any]:
    skills_src = root / "runtime" / "skills"
    agents_src = root / "runtime" / "agents"

    skill_targets = [
        root / ".cursor" / "skills",
        root / ".claude" / "skills",
        root / ".agents" / "skills",
    ]
    agent_link_targets = [
        root / ".cursor" / "agents",
        root / ".claude" / "agents",
    ]
    antigravity_agents_dir = root / ".agents" / "agents"

    synced_skills: list[str] = []
    synced_agents: list[str] = []
    modes: set[str] = set()

    if skills_src.is_dir():
        for entry in sorted(skills_src.iterdir(), key=lambda p: p.name):
            if not entry.is_dir():
                continue
            for target_dir in skill_targets:
                modes.add(_link_or_copy(entry, target_dir / entry.name))
            synced_skills.append(entry.name)

    if agents_src.is_dir():
        for entry in sorted(agents_src.iterdir(), key=lambda p: p.name):
            if not entry.is_file() or entry.suffix != ".md":
                continue
            for target_dir in agent_link_targets:
                modes.add(_link_or_copy(entry, target_dir / entry.name))
            _render_antigravity_agent(entry, antigravity_agents_dir / entry.name)
            synced_agents.append(entry.stem)

    return {
        "skills": synced_skills,
        "agents": synced_agents,
        "modes": sorted(modes),
    }
