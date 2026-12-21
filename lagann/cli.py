"""CLI argument parsing, dispatch, JSON output, and exit codes."""

from __future__ import annotations

import argparse
import json
import sys
import traceback
from pathlib import Path
from typing import Any

from lagann import LagannError, LagannPause
from lagann.commands import (
    create_worktree,
    destroy_worktree,
    install_project,
    install_skill,
    list_items,
    ship_worktree,
    sync,
)


class _LagannArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # type: ignore[override]
        raise LagannError(message)


def build_parser() -> argparse.ArgumentParser:
    parser = _LagannArgumentParser(
        prog="lagann",
        description="Minimalistic multi-project worktree and skills hub",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("sync", help="Bootstrap local dirs, sync hosts, regenerate workspace")

    p_proj = sub.add_parser("install-project", help="Clone and register a project")
    p_proj.add_argument("--url", required=True, help="Git repository URL")
    p_proj.add_argument("--name", help="Optional project name")

    p_skill = sub.add_parser("install-skill", help="Install a skill or agent into runtime/")
    p_skill.add_argument("--source", required=True, help="Git URL or local path")
    p_skill.add_argument("--name", help="Optional skill/agent name")
    p_skill.add_argument("--type", choices=["skill", "agent"], help="Force skill or agent type")

    p_create = sub.add_parser("create", help="Create a new project worktree")
    p_create.add_argument("--project", required=True, help="Registered project name")
    p_create.add_argument("--slug", required=True, help="Worktree slug")
    p_create.add_argument("--type", default="feature", help="Branch prefix (default: feature)")
    p_create.add_argument("--branch", help="Explicit branch name override")
    p_create.add_argument("--skip-pull", action="store_true", help="Skip pulling base checkout")

    p_ship = sub.add_parser("ship", help="Resumably merge, push, and tear down a worktree")
    p_ship.add_argument("--worktree", required=True, help="Worktree name or path")
    p_ship.add_argument("--message", help="Commit message if worktree has uncommitted changes")

    p_destroy = sub.add_parser("destroy", help="Remove a worktree and its branches")
    p_destroy.add_argument("--worktree", required=True, help="Worktree name or path")
    p_destroy.add_argument("--keep-remote", action="store_true", help="Keep remote branch")

    sub.add_parser("list", help="List registered projects and active worktrees")

    return parser


def _dispatch(args: argparse.Namespace, root: Path) -> dict[str, Any]:
    cmd = args.command
    if cmd == "sync":
        return sync.run(root)
    if cmd == "install-project":
        return install_project.run(root, url=args.url, name=args.name)
    if cmd == "install-skill":
        return install_skill.run(root, source=args.source, name=args.name, kind=args.type)
    if cmd == "create":
        return create_worktree.run(
            root,
            project=args.project,
            slug=args.slug,
            branch_type=args.type,
            branch=args.branch,
            skip_pull=args.skip_pull,
        )
    if cmd == "ship":
        return ship_worktree.run(root, worktree=args.worktree, message=args.message)
    if cmd == "destroy":
        return destroy_worktree.run(
            root, worktree=args.worktree, keep_remote=args.keep_remote
        )
    if cmd == "list":
        return list_items.run(root)
    raise LagannError(f"Unknown command: {cmd}")


def get_default_root() -> Path:
    return Path(__file__).resolve().parent.parent


def main(argv: list[str] | None = None, root: Path | None = None) -> int:
    resolved_root = (root or get_default_root()).resolve()
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
        result = _dispatch(args, resolved_root)
        payload = {"status": "ok", **result}
        print(json.dumps(payload))
        return 0
    except LagannPause as exc:
        payload = {"status": exc.status, **exc.payload}
        print(json.dumps(payload))
        return 2
    except LagannError as exc:
        print(json.dumps({"status": "error", "error": str(exc)}))
        return 1
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 1
    except Exception as exc:
        print(
            json.dumps(
                {
                    "status": "error",
                    "error": str(exc),
                    "traceback": traceback.format_exc(),
                }
            )
        )
        return 1
