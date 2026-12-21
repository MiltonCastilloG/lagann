"""Git subprocess helpers and merge-state inspection."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from lagann import LagannError, LagannPause


def run_git(args: list[str], cwd: Path, check: bool = True) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    result = subprocess.run(
        ["git", *args],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
    )
    if check and result.returncode != 0:
        detail = (result.stderr or result.stdout).strip().splitlines()
        msg = detail[-1] if detail else f"git {' '.join(args)} failed"
        raise LagannError(msg)
    return result


def is_git_repo(path: Path) -> bool:
    return (path / ".git").exists()


def current_branch(cwd: Path) -> str:
    return run_git(["rev-parse", "--abbrev-ref", "HEAD"], cwd=cwd).stdout.strip()


def detect_default_branch(cwd: Path, remote: str = "origin") -> str:
    res = run_git(
        ["symbolic-ref", f"refs/remotes/{remote}/HEAD"],
        cwd=cwd,
        check=False,
    )
    prefix = f"refs/remotes/{remote}/"
    if res.returncode == 0:
        ref = res.stdout.strip()
        if ref.startswith(prefix):
            return ref[len(prefix):]
    return current_branch(cwd)


def dirty_files(cwd: Path) -> list[str]:
    res = run_git(["status", "--porcelain"], cwd=cwd)
    files: list[str] = []
    for line in res.stdout.splitlines():
        if line:
            files.append(line[3:].strip())
    return files


def unmerged_files(cwd: Path) -> list[str]:
    res = run_git(["diff", "--name-only", "--diff-filter=U"], cwd=cwd)
    return [line.strip() for line in res.stdout.splitlines() if line.strip()]


def has_merge_head(cwd: Path) -> bool:
    res = run_git(["rev-parse", "-q", "--verify", "MERGE_HEAD"], cwd=cwd, check=False)
    return res.returncode == 0


def check_or_resume_merge(cwd: Path, label: str) -> bool:
    """Inspect MERGE_HEAD; pause on unmerged files, or commit if resolved."""
    if not has_merge_head(cwd):
        return False
    conflicts = unmerged_files(cwd)
    if conflicts:
        raise LagannPause(
            "conflict",
            {
                "repo": label,
                "files": conflicts,
                "message": f"Unresolved merge conflicts in {label}",
            },
        )
    run_git(["commit", "--no-edit"], cwd=cwd)
    return True


def remote_branch_exists(cwd: Path, remote: str, branch: str) -> bool:
    res = run_git(["ls-remote", "--heads", remote, branch], cwd=cwd, check=False)
    return res.returncode == 0 and bool(res.stdout.strip())


def list_worktrees(cwd: Path) -> list[dict[str, str | Path]]:
    res = run_git(["worktree", "list", "--porcelain"], cwd=cwd)
    entries: list[dict[str, str | Path]] = []
    current: dict[str, str | Path] = {}
    for line in res.stdout.splitlines():
        if not line.strip():
            if "path" in current:
                entries.append(current)
                current = {}
            continue
        if line.startswith("worktree "):
            current["path"] = Path(line[len("worktree "):].strip())
        elif line.startswith("branch "):
            ref = line[len("branch "):].strip()
            current["branch"] = ref.removeprefix("refs/heads/")
        elif line == "detached":
            current["branch"] = "HEAD"
    if "path" in current:
        entries.append(current)
    return entries
