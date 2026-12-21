"""Shared fixtures and helpers for offline Lagann tests."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from lagann.cli import main


def git(args: list[str], cwd: Path) -> str:
    res = subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=True,
    )
    return res.stdout.strip()


def configure_git_user(repo: Path) -> None:
    git(["config", "user.name", "Lagann Test"], cwd=repo)
    git(["config", "user.email", "test@lagann.local"], cwd=repo)


def make_bare_repo(
    base_dir: Path,
    name: str = "demo-app.git",
    default_branch: str = "main",
    files: dict[str, str] | None = None,
) -> Path:
    bare = base_dir / name
    bare.mkdir(parents=True, exist_ok=True)
    git(["init", "--bare", "-b", default_branch], cwd=bare)

    seed = base_dir / f"_seed_{name}"
    git(["clone", str(bare), str(seed)], cwd=base_dir)
    configure_git_user(seed)
    git(["checkout", "-b", default_branch], cwd=seed)

    initial_files = files or {"README.md": f"# {name}\n", "app.txt": "line 1\n"}
    for rel, content in initial_files.items():
        target = seed / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")

    git(["add", "-A"], cwd=seed)
    git(["commit", "-m", "initial commit"], cwd=seed)
    git(["push", "-u", "origin", default_branch], cwd=seed)
    git(["symbolic-ref", "HEAD", f"refs/heads/{default_branch}"], cwd=bare)
    return bare


def push_to_bare(
    tmp_path: Path,
    bare: Path,
    branch: str,
    files: dict[str, str],
    message: str = "upstream change",
) -> None:
    clone_dir = tmp_path / f"_push_{abs(hash((str(bare), branch, message)))}"
    if clone_dir.exists():
        import shutil
        shutil.rmtree(clone_dir)
    git(["clone", "-b", branch, str(bare), str(clone_dir)], cwd=tmp_path)
    configure_git_user(clone_dir)
    for rel, content in files.items():
        target = clone_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    git(["add", "-A"], cwd=clone_dir)
    git(["commit", "-m", message], cwd=clone_dir)
    git(["push", "origin", branch], cwd=clone_dir)


@pytest.fixture
def lagann_root(tmp_path: Path) -> Path:
    root = tmp_path / "lagann-hub"
    root.mkdir()
    return root


@pytest.fixture
def run_cli(capsys: pytest.CaptureFixture[str]):
    def _run(root: Path, argv: list[str]) -> tuple[int, dict[str, Any]]:
        code = main(argv, root=root)
        captured = capsys.readouterr()
        data = json.loads(captured.out)
        return code, data

    return _run
