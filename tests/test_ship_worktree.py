"""Tests for `ship` command (happy path, dirty pause, conflict pause & resume)."""

from __future__ import annotations

import json
from pathlib import Path

from tests.conftest import configure_git_user, git, make_bare_repo, push_to_bare


def _setup_worktree(
    tmp_path: Path, lagann_root: Path, run_cli, project: str = "my-app", slug: str = "feat"
):
    bare = make_bare_repo(tmp_path, name=f"{project}.git")
    code, _ = run_cli(lagann_root, ["install-project", "--url", str(bare)])
    assert code == 0
    configure_git_user(lagann_root / "projects" / project)
    code, _ = run_cli(
        lagann_root, ["create", "--project", project, "--slug", slug, "--skip-pull"]
    )
    assert code == 0
    wt = lagann_root / "worktrees" / f"{project}-{slug}"
    configure_git_user(wt)
    return bare, wt


def test_ship_happy_path_and_dirty_message(
    tmp_path: Path, lagann_root: Path, run_cli
) -> None:
    bare, wt = _setup_worktree(tmp_path, lagann_root, run_cli)
    (wt / "feature.txt").write_text("hello\n", encoding="utf-8")

    # Dirty without --message -> pause exit 2
    code, data = run_cli(lagann_root, ["ship", "--worktree", "my-app-feat"])
    assert code == 2
    assert data["status"] == "uncommitted"
    assert "feature.txt" in data["files"]

    # With --message -> commits, merges, pushes, tears down
    code2, data2 = run_cli(
        lagann_root, ["ship", "--worktree", "my-app-feat", "--message", "add feature"]
    )
    assert code2 == 0
    assert data2["status"] == "ok"
    assert data2["project"] == "my-app"
    assert not wt.exists()

    # Base checkout has the merged file, remote feature branch kept, local deleted
    base = lagann_root / "projects" / "my-app"
    assert (base / "feature.txt").read_text(encoding="utf-8") == "hello\n"
    assert "feature/feat" not in git(["branch", "--list"], cwd=base)
    assert "refs/heads/feature/feat" in git(["ls-remote", "--heads", "origin"], cwd=base)

    ws = json.loads((lagann_root / "lagann.code-workspace").read_text(encoding="utf-8"))
    assert ws["folders"] == [{"name": "Lagann", "path": "."}]


def test_ship_conflict_in_worktree_pause_and_resume_staged(
    tmp_path: Path, lagann_root: Path, run_cli
) -> None:
    bare, wt = _setup_worktree(tmp_path, lagann_root, run_cli, slug="conflict-wt")
    (wt / "app.txt").write_text("worktree version\n", encoding="utf-8")
    git(["add", "app.txt"], cwd=wt)
    git(["commit", "-m", "wt change"], cwd=wt)

    push_to_bare(tmp_path, bare, "main", {"app.txt": "upstream version\n"}, "upstream")

    # Hits conflict in worktree
    code, data = run_cli(lagann_root, ["ship", "--worktree", "my-app-conflict-wt"])
    assert code == 2
    assert data["status"] == "conflict"
    assert "app.txt" in data["files"]

    # Re-running while still unmerged pauses again
    code_again, data_again = run_cli(
        lagann_root, ["ship", "--worktree", "my-app-conflict-wt"]
    )
    assert code_again == 2
    assert data_again["status"] == "conflict"

    # Resolve & stage (leaving MERGE_HEAD intact) -> resume succeeds
    (wt / "app.txt").write_text("resolved both\n", encoding="utf-8")
    git(["add", "app.txt"], cwd=wt)

    code_done, data_done = run_cli(
        lagann_root, ["ship", "--worktree", "my-app-conflict-wt"]
    )
    assert code_done == 0
    assert data_done["status"] == "ok"
    assert not wt.exists()
    assert (lagann_root / "projects" / "my-app" / "app.txt").read_text() == "resolved both\n"


def test_ship_conflict_resume_already_committed(
    tmp_path: Path, lagann_root: Path, run_cli
) -> None:
    bare, wt = _setup_worktree(tmp_path, lagann_root, run_cli, slug="conflict-committed")
    (wt / "app.txt").write_text("wt change\n", encoding="utf-8")
    git(["add", "app.txt"], cwd=wt)
    git(["commit", "-m", "wt change"], cwd=wt)
    push_to_bare(tmp_path, bare, "main", {"app.txt": "main change\n"}, "main change")

    code, _ = run_cli(lagann_root, ["ship", "--worktree", "my-app-conflict-committed"])
    assert code == 2

    # User resolves AND commits manually
    (wt / "app.txt").write_text("manually committed\n", encoding="utf-8")
    git(["add", "app.txt"], cwd=wt)
    git(["commit", "-m", "resolve conflict"], cwd=wt)

    code2, data2 = run_cli(
        lagann_root, ["ship", "--worktree", "my-app-conflict-committed"]
    )
    assert code2 == 0
    assert data2["status"] == "ok"
    assert not wt.exists()


def test_ship_dirty_base_checkout_pauses(
    tmp_path: Path, lagann_root: Path, run_cli
) -> None:
    _, wt = _setup_worktree(tmp_path, lagann_root, run_cli, slug="dirty-base")
    (wt / "new.txt").write_text("ok\n", encoding="utf-8")
    git(["add", "new.txt"], cwd=wt)
    git(["commit", "-m", "add new"], cwd=wt)

    base = lagann_root / "projects" / "my-app"
    (base / "stray.txt").write_text("dirty\n", encoding="utf-8")

    code, data = run_cli(lagann_root, ["ship", "--worktree", "my-app-dirty-base"])
    assert code == 2
    assert data["status"] == "uncommitted"
    assert "stray.txt" in data["files"]
    assert wt.exists()


def test_ship_safety_refusals(tmp_path: Path, lagann_root: Path, run_cli) -> None:
    _, wt = _setup_worktree(tmp_path, lagann_root, run_cli, slug="safe")

    # Outside worktrees/
    code, data = run_cli(lagann_root, ["ship", "--worktree", "projects/my-app"])
    assert code == 1
    assert data["status"] == "error"

    # Protected branch inside worktree
    git(["checkout", "-b", "master"], cwd=wt)
    code2, data2 = run_cli(lagann_root, ["ship", "--worktree", "my-app-safe"])
    assert code2 == 1
    assert data2["status"] == "error"


def test_ship_conflict_in_base_checkout_resume_staged(
    tmp_path: Path, lagann_root: Path, run_cli
) -> None:
    bare, wt = _setup_worktree(tmp_path, lagann_root, run_cli, slug="base-conflict")
    (wt / "app.txt").write_text("feature version\n", encoding="utf-8")
    git(["add", "app.txt"], cwd=wt)
    git(["commit", "-m", "feature change"], cwd=wt)

    # Create a local-only conflicting commit in base checkout (ahead of origin/main)
    base = lagann_root / "projects" / "my-app"
    (base / "app.txt").write_text("base local version\n", encoding="utf-8")
    git(["add", "app.txt"], cwd=base)
    git(["commit", "-m", "local base commit"], cwd=base)

    # Worktree merges origin/main cleanly, pushes feature branch, then base checkout hits conflict
    code, data = run_cli(lagann_root, ["ship", "--worktree", "my-app-base-conflict"])
    assert code == 2
    assert data["status"] == "conflict"
    assert data["repo"] == "my-app"
    assert "app.txt" in data["files"]

    # Resolve & stage in base checkout (leaving MERGE_HEAD intact) -> resume succeeds
    (base / "app.txt").write_text("base resolved\n", encoding="utf-8")
    git(["add", "app.txt"], cwd=base)

    code2, data2 = run_cli(lagann_root, ["ship", "--worktree", "my-app-base-conflict"])
    assert code2 == 0
    assert data2["status"] == "ok"
    assert not wt.exists()
    assert (base / "app.txt").read_text(encoding="utf-8") == "base resolved\n"

