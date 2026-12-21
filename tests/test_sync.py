"""Tests for `sync` command and global CLI invariants."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from tests.conftest import git


def test_sync_fresh_bootstrap_and_idempotency(lagann_root: Path, run_cli) -> None:
    code, data = run_cli(lagann_root, ["sync"])
    assert code == 0
    assert data["status"] == "ok"

    for rel in ("projects", "worktrees", "runtime/skills", "runtime/agents"):
        assert (lagann_root / rel).is_dir()

    reg_path = lagann_root / "lagann-workspace.json"
    assert json.loads(reg_path.read_text(encoding="utf-8")) == {
        "version": 1,
        "projects": {},
    }

    ws_path = lagann_root / "lagann.code-workspace"
    ws = json.loads(ws_path.read_text(encoding="utf-8"))
    assert ws["folders"] == [{"name": "Lagann", "path": "."}]
    assert ws["settings"] == {"git.autoRepositoryDetection": True}

    # No host rule files created
    assert not (lagann_root / "CLAUDE.md").exists()
    assert not (lagann_root / "GEMINI.md").exists()
    assert not (lagann_root / ".cursor" / "rules").exists()

    # Re-running preserves existing registry entries
    reg_path.write_text(
        json.dumps({"version": 1, "projects": {"keep-me": {"path": "projects/keep-me"}}}),
        encoding="utf-8",
    )
    code2, data2 = run_cli(lagann_root, ["sync"])
    assert code2 == 0
    assert data2["status"] == "ok"
    assert "keep-me" in json.loads(reg_path.read_text(encoding="utf-8"))["projects"]


def test_sync_symlinks_and_antigravity_frontmatter(lagann_root: Path, run_cli) -> None:
    skill_dir = lagann_root / "runtime" / "skills" / "demo-skill"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text("# Demo Skill\n", encoding="utf-8")

    agents_dir = lagann_root / "runtime" / "agents"
    agents_dir.mkdir(parents=True)
    (agents_dir / "plain.md").write_text("You are a plain agent.\n", encoding="utf-8")
    (agents_dir / "fronted.md").write_text(
        "---\nname: custom-name\ndescription: Custom desc\nsubagent: false\n---\n\nBody text.\n",
        encoding="utf-8",
    )

    code, data = run_cli(lagann_root, ["sync"])
    assert code == 0
    assert data["status"] == "ok"
    assert data["skills"] == ["demo-skill"]
    assert data["agents"] == ["fronted", "plain"]

    for host in (".cursor", ".claude", ".agents"):
        target = lagann_root / host / "skills" / "demo-skill"
        assert target.is_symlink()
        assert (target / "SKILL.md").read_text(encoding="utf-8") == "# Demo Skill\n"

    for host in (".cursor", ".claude"):
        assert (lagann_root / host / "agents" / "plain.md").is_symlink()
        assert (lagann_root / host / "agents" / "fronted.md").is_symlink()

    # Antigravity agent rendering
    ag_plain = (lagann_root / ".agents" / "agents" / "plain.md").read_text(encoding="utf-8")
    assert ag_plain.startswith("---\nname: plain\ndescription: plain agent\nsubagent: true\nmainAgent: false\n---\n")
    assert "You are a plain agent." in ag_plain

    ag_fronted = (lagann_root / ".agents" / "agents" / "fronted.md").read_text(encoding="utf-8")
    assert ag_fronted.count("---") == 2
    assert "name: custom-name" in ag_fronted
    assert "description: Custom desc" in ag_fronted
    assert "subagent: true" in ag_fronted
    assert "mainAgent: false" in ag_fronted
    assert "Body text." in ag_fronted


def test_sync_copy_fallback_when_symlink_fails(
    lagann_root: Path, run_cli, monkeypatch
) -> None:
    skill_dir = lagann_root / "runtime" / "skills" / "copied-skill"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text("# Copied\n", encoding="utf-8")

    agents_dir = lagann_root / "runtime" / "agents"
    agents_dir.mkdir(parents=True)
    (agents_dir / "helper.md").write_text("Helper body\n", encoding="utf-8")

    def fail_symlink(*args, **kwargs):
        raise OSError("symlinks disabled")

    monkeypatch.setattr(os, "symlink", fail_symlink)

    code, data = run_cli(lagann_root, ["sync"])
    assert code == 0
    assert data["status"] == "ok"
    assert "copy" in data["modes"]

    for host in (".cursor", ".claude", ".agents"):
        target = lagann_root / host / "skills" / "copied-skill"
        assert target.is_dir() and not target.is_symlink()
        assert (target / "SKILL.md").read_text(encoding="utf-8") == "# Copied\n"

    for host in (".cursor", ".claude"):
        target = lagann_root / host / "agents" / "helper.md"
        assert target.is_file() and not target.is_symlink()


def test_sync_workspace_ignores_non_git_dirs(lagann_root: Path, run_cli) -> None:
    (lagann_root / "worktrees" / "not-a-repo").mkdir(parents=True)
    wt_git = lagann_root / "worktrees" / "app-feat"
    wt_git.mkdir(parents=True)
    git(["init"], cwd=wt_git)

    code, _ = run_cli(lagann_root, ["sync"])
    assert code == 0
    ws = json.loads((lagann_root / "lagann.code-workspace").read_text(encoding="utf-8"))
    assert ws["folders"] == [
        {"name": "Lagann", "path": "."},
        {"name": "app-feat", "path": "worktrees/app-feat"},
    ]


def test_cli_misuse_returns_lean_error_exit_1(lagann_root: Path, run_cli) -> None:
    code, data = run_cli(lagann_root, ["unknown-command"])
    assert code == 1
    assert data["status"] == "error"
    assert "error" in data
    assert "traceback" not in data


def test_root_resolution_from_another_cwd(tmp_path: Path) -> None:
    other_cwd = tmp_path / "elsewhere"
    other_cwd.mkdir()
    lagann_py = Path(__file__).resolve().parent.parent / "lagann.py"
    res = subprocess.run(
        [sys.executable, str(lagann_py), "list"],
        cwd=other_cwd,
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0
    payload = json.loads(res.stdout)
    assert payload["status"] == "ok"
