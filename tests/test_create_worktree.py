"""Tests for `create` command."""

from __future__ import annotations

import json
from pathlib import Path

from tests.conftest import git, make_bare_repo


def _setup_project(tmp_path: Path, lagann_root: Path, run_cli, name: str = "demo"):
    bare = make_bare_repo(tmp_path, name=f"{name}.git")
    code, _ = run_cli(lagann_root, ["install-project", "--url", str(bare)])
    assert code == 0
    return bare


def test_create_worktree_copy_post_create_and_workspace(
    tmp_path: Path, lagann_root: Path, run_cli
) -> None:
    _setup_project(tmp_path, lagann_root, run_cli)
    base = lagann_root / "projects" / "demo"
    (base / ".env").write_text("SECRET=1\n", encoding="utf-8")
    (base / ".env.local").write_text("LOCAL=2\n", encoding="utf-8")
    (base / "node_modules" / "pkg").mkdir(parents=True)
    (base / "node_modules" / "pkg" / ".env").write_text("NOPE=1\n", encoding="utf-8")

    # Configure post_create and a missing copy pattern
    reg_path = lagann_root / "lagann-workspace.json"
    reg = json.loads(reg_path.read_text(encoding="utf-8"))
    reg["projects"]["demo"]["copy"] = [".env", ".env.*", "missing.env"]
    reg["projects"]["demo"]["post_create"] = ["echo ready > .post_create_ran"]
    reg_path.write_text(json.dumps(reg, indent=2), encoding="utf-8")

    code, data = run_cli(
        lagann_root, ["create", "--project", "demo", "--slug", "add-login"]
    )
    assert code == 0
    assert data["worktree"] == "demo-add-login"
    assert data["branch"] == "feature/add-login"
    assert any("missing.env" in w for w in data["warnings"])

    wt = lagann_root / "worktrees" / "demo-add-login"
    assert (wt / ".env").read_text(encoding="utf-8") == "SECRET=1\n"
    assert (wt / ".env.local").read_text(encoding="utf-8") == "LOCAL=2\n"
    assert not (wt / "node_modules").exists()
    assert (wt / ".post_create_ran").read_text(encoding="utf-8").strip() == "ready"
    assert git(["rev-parse", "--abbrev-ref", "HEAD"], cwd=wt) == "feature/add-login"

    ws = json.loads((lagann_root / "lagann.code-workspace").read_text(encoding="utf-8"))
    assert {"name": "demo-add-login", "path": "worktrees/demo-add-login"} in ws["folders"]


def test_create_copies_nested_envs_by_default(
    tmp_path: Path, lagann_root: Path, run_cli
) -> None:
    bare = make_bare_repo(
        tmp_path, name="demo.git", files={"backend/.env.example": "KEY=\n"}
    )
    code, _ = run_cli(lagann_root, ["install-project", "--url", str(bare)])
    assert code == 0
    base = lagann_root / "projects" / "demo"
    (base / ".env").write_text("ROOT=1\n", encoding="utf-8")
    (base / "backend" / ".env").write_text("BACKEND=1\n", encoding="utf-8")
    (base / "apps" / "api").mkdir(parents=True)
    (base / "apps" / "api" / ".env.local").write_text("API=1\n", encoding="utf-8")
    (base / "backend" / "node_modules" / "pkg").mkdir(parents=True)
    (base / "backend" / "node_modules" / "pkg" / ".env").write_text("NOPE=1\n", encoding="utf-8")
    # A local edit to a tracked file must not leak into the worktree
    (base / "backend" / ".env.example").write_text("KEY=edited\n", encoding="utf-8")

    code, data = run_cli(lagann_root, ["create", "--project", "demo", "--slug", "nested"])
    assert code == 0
    assert sorted(data["copied"]) == [".env", "apps/api/.env.local", "backend/.env"]

    wt = lagann_root / "worktrees" / "demo-nested"
    assert (wt / ".env").read_text(encoding="utf-8") == "ROOT=1\n"
    assert (wt / "backend" / ".env").read_text(encoding="utf-8") == "BACKEND=1\n"
    assert (wt / "apps" / "api" / ".env.local").read_text(encoding="utf-8") == "API=1\n"
    assert (wt / "backend" / ".env.example").read_text(encoding="utf-8") == "KEY=\n"
    assert not (wt / "backend" / "node_modules").exists()


def test_create_type_and_branch_override_and_refusals(
    tmp_path: Path, lagann_root: Path, run_cli
) -> None:
    _setup_project(tmp_path, lagann_root, run_cli)

    code, data = run_cli(
        lagann_root,
        ["create", "--project", "demo", "--slug", "hotfix", "--type", "fix", "--skip-pull"],
    )
    assert code == 0
    assert data["branch"] == "fix/hotfix"

    code2, data2 = run_cli(
        lagann_root,
        ["create", "--project", "demo", "--slug", "custom", "--branch", "exp/custom-name"],
    )
    assert code2 == 0
    assert data2["branch"] == "exp/custom-name"

    # Duplicate slug refused
    code3, data3 = run_cli(
        lagann_root, ["create", "--project", "demo", "--slug", "hotfix"]
    )
    assert code3 == 1
    assert data3["status"] == "error"

    # Unsafe slug refused
    code4, data4 = run_cli(
        lagann_root, ["create", "--project", "demo", "--slug", "bad/slug"]
    )
    assert code4 == 1
    assert data4["status"] == "error"

    # Unknown project refused
    code5, data5 = run_cli(
        lagann_root, ["create", "--project", "nope", "--slug", "ok"]
    )
    assert code5 == 1
    assert data5["status"] == "error"


def test_create_leaves_worktree_on_post_create_failure(
    tmp_path: Path, lagann_root: Path, run_cli
) -> None:
    _setup_project(tmp_path, lagann_root, run_cli)
    reg_path = lagann_root / "lagann-workspace.json"
    reg = json.loads(reg_path.read_text(encoding="utf-8"))
    reg["projects"]["demo"]["post_create"] = ["exit 1"]
    reg_path.write_text(json.dumps(reg, indent=2), encoding="utf-8")

    code, data = run_cli(
        lagann_root, ["create", "--project", "demo", "--slug", "failing-hook"]
    )
    assert code == 1
    assert data["status"] == "error"
    assert (lagann_root / "worktrees" / "demo-failing-hook").is_dir()
