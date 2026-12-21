"""Tests for `destroy` command."""

from __future__ import annotations

import json
from pathlib import Path

from tests.conftest import configure_git_user, git, make_bare_repo


def _setup_worktree(tmp_path: Path, lagann_root: Path, run_cli, slug: str = "temp"):
    bare = make_bare_repo(tmp_path, name="demo.git")
    run_cli(lagann_root, ["install-project", "--url", str(bare)])
    configure_git_user(lagann_root / "projects" / "demo")
    code, _ = run_cli(
        lagann_root, ["create", "--project", "demo", "--slug", slug, "--skip-pull"]
    )
    assert code == 0
    wt = lagann_root / "worktrees" / f"demo-{slug}"
    configure_git_user(wt)
    return wt


def test_destroy_full_teardown_including_remote(
    tmp_path: Path, lagann_root: Path, run_cli
) -> None:
    wt = _setup_worktree(tmp_path, lagann_root, run_cli, slug="drop-me")
    git(["push", "-u", "origin", "feature/drop-me"], cwd=wt)

    code, data = run_cli(lagann_root, ["destroy", "--worktree", "demo-drop-me"])
    assert code == 0
    assert data["status"] == "ok"
    assert data["deleted_remote"] is True
    assert not wt.exists()

    base = lagann_root / "projects" / "demo"
    assert "feature/drop-me" not in git(["branch", "--list"], cwd=base)
    assert "feature/drop-me" not in git(["ls-remote", "--heads", "origin"], cwd=base)

    ws = json.loads((lagann_root / "lagann.code-workspace").read_text(encoding="utf-8"))
    assert ws["folders"] == [{"name": "Lagann", "path": "."}]


def test_destroy_keep_remote_and_absent_remote(
    tmp_path: Path, lagann_root: Path, run_cli
) -> None:
    wt = _setup_worktree(tmp_path, lagann_root, run_cli, slug="keep-rem")
    git(["push", "-u", "origin", "feature/keep-rem"], cwd=wt)

    code, data = run_cli(
        lagann_root, ["destroy", "--worktree", "demo-keep-rem", "--keep-remote"]
    )
    assert code == 0
    assert data["deleted_remote"] is False
    base = lagann_root / "projects" / "demo"
    assert "feature/keep-rem" in git(["ls-remote", "--heads", "origin"], cwd=base)

    # Second worktree never pushed -> still succeeds cleanly
    run_cli(lagann_root, ["create", "--project", "demo", "--slug", "local-only", "--skip-pull"])
    code2, data2 = run_cli(lagann_root, ["destroy", "--worktree", "demo-local-only"])
    assert code2 == 0
    assert data2["deleted_remote"] is False


def test_destroy_not_found_and_safety_refusals(
    tmp_path: Path, lagann_root: Path, run_cli
) -> None:
    wt = _setup_worktree(tmp_path, lagann_root, run_cli, slug="guard")

    # Not found
    code, data = run_cli(lagann_root, ["destroy", "--worktree", "demo-missing"])
    assert code == 1
    assert data["status"] == "error"

    # Outside worktrees/
    code2, data2 = run_cli(lagann_root, ["destroy", "--worktree", "projects/demo"])
    assert code2 == 1
    assert data2["status"] == "error"

    code3, data3 = run_cli(lagann_root, ["destroy", "--worktree", "."])
    assert code3 == 1
    assert data3["status"] == "error"

    # Default/protected branch
    git(["checkout", "-b", "master"], cwd=wt)
    code4, data4 = run_cli(lagann_root, ["destroy", "--worktree", "demo-guard"])
    assert code4 == 1
    assert data4["status"] == "error"
