"""Tests for `install-skill` command."""

from __future__ import annotations

from pathlib import Path

from tests.conftest import make_bare_repo


def test_install_local_skill_and_overwrite(
    tmp_path: Path, lagann_root: Path, run_cli
) -> None:
    src = tmp_path / "my-skill"
    src.mkdir()
    (src / "SKILL.md").write_text("# v1\n", encoding="utf-8")

    code, data = run_cli(lagann_root, ["install-skill", "--source", str(src)])
    assert code == 0
    assert data["installed_skills"] == ["my-skill"]
    assert (lagann_root / "runtime" / "skills" / "my-skill" / "SKILL.md").read_text() == "# v1\n"
    assert (lagann_root / ".cursor" / "skills" / "my-skill").exists()
    assert (lagann_root / ".claude" / "skills" / "my-skill").exists()
    assert (lagann_root / ".agents" / "skills" / "my-skill").exists()

    # Overwrite with v2
    (src / "SKILL.md").write_text("# v2\n", encoding="utf-8")
    code2, _ = run_cli(lagann_root, ["install-skill", "--source", str(src)])
    assert code2 == 0
    assert (lagann_root / "runtime" / "skills" / "my-skill" / "SKILL.md").read_text() == "# v2\n"


def test_install_local_agent_file_with_custom_name(
    tmp_path: Path, lagann_root: Path, run_cli
) -> None:
    agent_file = tmp_path / "reviewer.md"
    agent_file.write_text("Review code carefully.\n", encoding="utf-8")

    code, data = run_cli(
        lagann_root,
        ["install-skill", "--source", str(agent_file), "--name", "code-reviewer"],
    )
    assert code == 0
    assert data["installed_agents"] == ["code-reviewer"]
    assert (lagann_root / "runtime" / "agents" / "code-reviewer.md").is_file()
    assert (lagann_root / ".cursor" / "agents" / "code-reviewer.md").exists()
    ag_agent = (lagann_root / ".agents" / "agents" / "code-reviewer.md").read_text()
    assert "subagent: true" in ag_agent
    assert "Review code carefully." in ag_agent


def test_install_git_bundle_repo(tmp_path: Path, lagann_root: Path, run_cli) -> None:
    bare = make_bare_repo(
        tmp_path,
        name="skills-bundle.git",
        files={
            "skills/alpha/SKILL.md": "# Alpha\n",
            "skills/beta/SKILL.md": "# Beta\n",
            "agents/helper.md": "Help out.\n",
        },
    )

    code, data = run_cli(lagann_root, ["install-skill", "--source", str(bare)])
    assert code == 0
    assert data["installed_skills"] == ["alpha", "beta"]
    assert data["installed_agents"] == ["helper"]
    assert (lagann_root / "runtime" / "skills" / "alpha" / "SKILL.md").is_file()
    assert (lagann_root / "runtime" / "agents" / "helper.md").is_file()
    assert (lagann_root / ".agents" / "agents" / "helper.md").is_file()


def test_install_missing_source_fails_cleanly(
    tmp_path: Path, lagann_root: Path, run_cli
) -> None:
    code, data = run_cli(
        lagann_root, ["install-skill", "--source", str(tmp_path / "does-not-exist")]
    )
    assert code == 1
    assert data["status"] == "error"
    assert not (lagann_root / "runtime").exists()
