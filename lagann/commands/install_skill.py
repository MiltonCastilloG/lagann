"""`install-skill` command: install skills/agents into runtime/ and sync hosts."""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path
from typing import Any

from lagann import LagannError
from lagann.git_ops import run_git
from lagann.host_sync import sync_hosts
from lagann.registry import validate_name


def _derive_source_name(source: str, src_path: Path, is_file: bool) -> str:
    if is_file:
        return src_path.stem
    cleaned = source.rstrip("/\\")
    segment = cleaned.rsplit("/", 1)[-1].rsplit(":", 1)[-1]
    if segment.endswith(".git"):
        segment = segment[:-4]
    return segment or src_path.name


def _is_bare_git_repo(path: Path) -> bool:
    return path.is_dir() and (path / "HEAD").is_file() and (path / "objects").is_dir()


def _copy_skill_dir(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists() or dst.is_symlink():
        shutil.rmtree(dst) if dst.is_dir() and not dst.is_symlink() else dst.unlink()
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns(".git"))


def _copy_agent_file(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists() or dst.is_symlink():
        shutil.rmtree(dst) if dst.is_dir() and not dst.is_symlink() else dst.unlink()
    shutil.copy2(src, dst)


def run(
    root: Path,
    source: str,
    name: str | None = None,
    kind: str | None = None,
) -> dict[str, Any]:
    skills_dir = root / "runtime" / "skills"
    agents_dir = root / "runtime" / "agents"

    local_path = Path(source)
    tmp_dir_ctx = None
    try:
        if local_path.exists() and not _is_bare_git_repo(local_path):
            src_path = local_path.resolve()
        else:
            tmp_dir_ctx = tempfile.TemporaryDirectory(prefix="lagann-skill-")
            clone_target = Path(tmp_dir_ctx.name) / "repo"
            try:
                run_git(["clone", "--depth", "1", source, str(clone_target)], cwd=root)
            except LagannError as exc:
                raise LagannError(f"Failed to resolve source {source!r}: {exc}") from exc
            src_path = clone_target

        installed_skills: list[str] = []
        installed_agents: list[str] = []

        if kind == "skill":
            if not src_path.is_dir():
                raise LagannError(f"Skill source must be a directory: {source}")
            target_name = validate_name(
                name or _derive_source_name(source, src_path, is_file=False),
                "skill name",
            )
            _copy_skill_dir(src_path, skills_dir / target_name)
            installed_skills.append(target_name)
        elif kind == "agent":
            if not src_path.is_file():
                raise LagannError(f"Agent source must be a file: {source}")
            raw_name = name or _derive_source_name(source, src_path, is_file=True)
            if raw_name.endswith(".md"):
                raw_name = raw_name[:-3]
            target_name = validate_name(raw_name, "agent name")
            _copy_agent_file(src_path, agents_dir / f"{target_name}.md")
            installed_agents.append(target_name)
        else:
            if src_path.is_file() and src_path.suffix == ".md":
                raw_name = name or _derive_source_name(source, src_path, is_file=True)
                if raw_name.endswith(".md"):
                    raw_name = raw_name[:-3]
                target_name = validate_name(raw_name, "agent name")
                _copy_agent_file(src_path, agents_dir / f"{target_name}.md")
                installed_agents.append(target_name)
            elif src_path.is_dir() and (src_path / "SKILL.md").is_file():
                target_name = validate_name(
                    name or _derive_source_name(source, src_path, is_file=False),
                    "skill name",
                )
                _copy_skill_dir(src_path, skills_dir / target_name)
                installed_skills.append(target_name)
            elif src_path.is_dir() and (
                (src_path / "skills").is_dir() or (src_path / "agents").is_dir()
            ):
                if (src_path / "skills").is_dir():
                    for entry in sorted((src_path / "skills").iterdir(), key=lambda p: p.name):
                        if entry.is_dir():
                            entry_name = validate_name(entry.name, "skill name")
                            _copy_skill_dir(entry, skills_dir / entry_name)
                            installed_skills.append(entry_name)
                if (src_path / "agents").is_dir():
                    for entry in sorted((src_path / "agents").iterdir(), key=lambda p: p.name):
                        if entry.is_file() and entry.suffix == ".md":
                            entry_name = validate_name(entry.stem, "agent name")
                            _copy_agent_file(entry, agents_dir / f"{entry_name}.md")
                            installed_agents.append(entry_name)
                if not installed_skills and not installed_agents:
                    raise LagannError(f"No skills or agents found in {source}")
            else:
                raise LagannError(
                    f"Could not detect skill or agent layout in {source}; pass --type skill|agent"
                )
    finally:
        if tmp_dir_ctx is not None:
            tmp_dir_ctx.cleanup()

    host_result = sync_hosts(root)
    return {
        "installed_skills": installed_skills,
        "installed_agents": installed_agents,
        "synced": host_result,
    }
