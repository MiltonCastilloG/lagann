"""Tests for `install-project` command."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from tests.conftest import make_bare_repo


def test_install_project_basic_and_default_branch(
    tmp_path: Path, lagann_root: Path, run_cli
) -> None:
    bare = make_bare_repo(tmp_path, name="my-service.git", default_branch="dev")
    code, data = run_cli(lagann_root, ["install-project", "--url", str(bare)])
    assert code == 0
    assert data["status"] == "ok"
    assert data["project"] == "my-service"
    assert data["default_branch"] == "dev"
    assert data["post_create"] == []
    assert data["copy"] == ["**/.env", "**/.env.*"]
    assert (lagann_root / "projects" / "my-service" / "README.md").is_file()

    reg = json.loads((lagann_root / "lagann-workspace.json").read_text(encoding="utf-8"))
    assert reg["projects"]["my-service"]["path"] == "projects/my-service"
    assert reg["projects"]["my-service"]["default_branch"] == "dev"


def test_install_project_explicit_name_and_lockfile_detection(
    tmp_path: Path, lagann_root: Path, run_cli, monkeypatch
) -> None:
    bare = make_bare_repo(
        tmp_path,
        name="web.git",
        files={"pnpm-lock.yaml": "lockfileVersion: '9.0'\n"},
    )
    ran_cmds: list[str] = []
    real_run = subprocess.run

    def fake_run(cmd, *args, **kwargs):
        if kwargs.get("shell") and isinstance(cmd, str):
            ran_cmds.append(cmd)
            return subprocess.CompletedProcess(cmd, 0, stdout="ok", stderr="")
        return real_run(cmd, *args, **kwargs)

    monkeypatch.setattr(subprocess, "run", fake_run)

    code, data = run_cli(
        lagann_root, ["install-project", "--url", str(bare), "--name", "frontend"]
    )
    assert code == 0
    assert data["project"] == "frontend"
    assert data["post_create"] == ["pnpm install --prefer-offline"]
    assert ran_cmds == ["pnpm install --prefer-offline"]


def test_install_project_collision_and_unsafe_name(
    tmp_path: Path, lagann_root: Path, run_cli
) -> None:
    bare = make_bare_repo(tmp_path, name="repo.git")
    code, _ = run_cli(lagann_root, ["install-project", "--url", str(bare)])
    assert code == 0

    # Collision in registry
    code2, data2 = run_cli(lagann_root, ["install-project", "--url", str(bare)])
    assert code2 == 1
    assert data2["status"] == "error"

    # Unsafe name
    code3, data3 = run_cli(
        lagann_root, ["install-project", "--url", str(bare), "--name", "../escape"]
    )
    assert code3 == 1
    assert data3["status"] == "error"


def test_install_project_rollback_on_install_failure(
    tmp_path: Path, lagann_root: Path, run_cli, monkeypatch
) -> None:
    bare = make_bare_repo(
        tmp_path,
        name="broken.git",
        files={"package-lock.json": "{}\n"},
    )
    real_run = subprocess.run

    def fail_npm(cmd, *args, **kwargs):
        if kwargs.get("shell") and isinstance(cmd, str) and "npm install" in cmd:
            return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="npm ERR!")
        return real_run(cmd, *args, **kwargs)

    monkeypatch.setattr(subprocess, "run", fail_npm)

    code, data = run_cli(lagann_root, ["install-project", "--url", str(bare)])
    assert code == 1
    assert data["status"] == "error"
    assert not (lagann_root / "projects" / "broken").exists()
    assert not (lagann_root / "lagann-workspace.json").exists()
