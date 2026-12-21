"""Tests for `list` command."""

from __future__ import annotations

from pathlib import Path

from tests.conftest import make_bare_repo


def test_list_empty_workspace(lagann_root: Path, run_cli) -> None:
    code, data = run_cli(lagann_root, ["list"])
    assert code == 0
    assert data == {"status": "ok", "projects": [], "worktrees": []}


def test_list_projects_worktrees_and_hyphenated_names(
    tmp_path: Path, lagann_root: Path, run_cli
) -> None:
    bare = make_bare_repo(tmp_path, name="my-cool-app.git")
    run_cli(lagann_root, ["install-project", "--url", str(bare)])
    run_cli(
        lagann_root,
        ["create", "--project", "my-cool-app", "--slug", "fix-login", "--skip-pull"],
    )
    # Stray non-git dir under worktrees/ should be ignored
    (lagann_root / "worktrees" / "stray-folder").mkdir(parents=True)

    code, data = run_cli(lagann_root, ["list"])
    assert code == 0
    assert data["projects"] == [
        {
            "name": "my-cool-app",
            "path": "projects/my-cool-app",
            "default_branch": "main",
        }
    ]
    assert data["worktrees"] == [
        {
            "name": "my-cool-app-fix-login",
            "path": "worktrees/my-cool-app-fix-login",
            "project": "my-cool-app",
            "branch": "feature/fix-login",
        }
    ]
