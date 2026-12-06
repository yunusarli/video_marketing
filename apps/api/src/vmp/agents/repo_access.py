"""What gives an agent the read-only copy of its project's repository (ADR-0017)."""

import shutil
from dataclasses import replace
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from vmp import models as m
from vmp.agents.runner import READ_TOOLS, AgentRequest, ToolError, ToolSpec
from vmp.video import workspace as ws


def copy_of(db: Session, project_id: UUID) -> tuple[Path, m.Project] | None:
    """The project's fetched copy, when there is one."""
    project = db.get(m.Project, project_id)
    if project is None or not project.repo_url or not project.repo_commit:
        return None
    folder = ws.project_repo_dir(project_id)
    return (folder, project) if folder.is_dir() else None


LISTED = 40


def listing(folder: Path) -> str:
    """The names in a folder, folders marked with a slash, cut short when there are many."""
    try:
        entries = sorted(folder.iterdir(), key=lambda p: p.name)
    except OSError:
        return ""
    names = [p.name + ("/" if p.is_dir() else "") for p in entries]
    more = len(names) - LISTED
    return ", ".join(names[:LISTED]) + (f", and {more} more" if more > 0 else "")


def _brief(folder: Path, project: m.Project, can_copy: bool) -> str:
    fetched = project.repo_fetched_at.strftime("%Y-%m-%d") if project.repo_fetched_at else "?"
    lines = [
        "",
        "The app's repository:",
        f"- A read-only copy of {project.repo_url} is at {folder}",
        f"  (commit {project.repo_commit[:7]}, fetched {fetched}). It holds the app's own code,",
        "  texts and images: the most reliable source for what the app does, how it words",
        "  things and how it looks.",
        f"- At its top: {listing(folder) or 'nothing'}",
        "- Look into it with Glob, Grep and Read when it helps your task, always with a path",
        f"  inside that folder: Glob with path {folder} lists it, Read takes a file's full",
        "  path. Other folders are closed to you. Read what you need, not everything.",
        "- You cannot change anything in it.",
    ]
    if can_copy:
        lines.append(
            "- To use one of its files, an image for example, copy it into your own folder with"
            "\n  `copy_repo_file` and work with that copy."
        )
    return "\n".join(lines) + "\n"


def _within(path: Path, folder: Path) -> bool:
    folder = folder.resolve()
    return path == folder or folder in path.parents


def copy_tool(repo: Path, own: Path) -> ToolSpec:
    async def copy_repo_file(args: dict[str, Any]) -> str:
        source_arg = str(args.get("source", "")).strip()
        target_arg = str(args.get("target", "")).strip()
        if not source_arg:
            raise ToolError("source is empty: give the file's path inside the repository")
        if not target_arg:
            raise ToolError("target is empty: give the path the copy gets in your own folder")
        source = (repo / source_arg).resolve()
        if not _within(source, repo):
            raise ToolError(f"{source_arg} is not inside the repository copy")
        if not source.is_file():
            near = source
            while not near.is_dir():
                near = near.parent
            where = near.relative_to(repo.resolve()).as_posix()
            where = "its top folder" if where == "." else f"{where}/"
            kind = "it is a folder" if source.is_dir() else "check the path"
            raise ToolError(
                f"There is no file at {source_arg} in the repository copy: {kind}. "
                f"In {where}: {listing(near) or 'nothing'}"
            )
        target = (own / target_arg).resolve()
        if not _within(target, own) or target == own.resolve() or _within(target, repo):
            raise ToolError(f"{target_arg} is not inside your own folder")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        return f"Copied to {target.relative_to(own.resolve()).as_posix()} in your folder."

    return ToolSpec(
        "copy_repo_file",
        "Copy one file from the app's repository copy into your own folder, to use it there.",
        {
            "type": "object",
            "properties": {
                "source": {
                    "type": "string",
                    "description": "Path of the file inside the repository, like web/logo.png",
                },
                "target": {
                    "type": "string",
                    "description": "Path for the copy, relative to your own folder",
                },
            },
            "required": ["source", "target"],
        },
        copy_repo_file,
    )


def attach(db: Session, project_id: UUID, request: AgentRequest) -> AgentRequest:
    """The request with the project's repository copy: told, readable, never writable."""
    found = copy_of(db, project_id)
    if found is None:
        return request
    folder, project = found
    tools = list(request.tools)
    own = request.cwd
    if own is not None:
        tools.append(copy_tool(folder, own))
    builtin = list(request.builtin_tools)
    builtin += [name for name in sorted(READ_TOOLS) if name not in builtin]
    return replace(
        request,
        system_prompt=request.system_prompt + _brief(folder, project, own is not None),
        builtin_tools=builtin,
        tools=tools,
        # An agent without a folder of its own works in the copy: a search without a path
        # must never run wherever this process happens to be.
        cwd=own or folder,
        read_only_roots=[*request.read_only_roots, folder],
    )
