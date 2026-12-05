"""The agent roles: who they are, what they may use, where they work."""

import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from sqlalchemy.orm import Session

from vmp import models as m
from vmp.agents import tools
from vmp.agents.runner import AgentRequest, ToolSpec


@dataclass(frozen=True)
class Scope:
    project_id: UUID
    profile_id: UUID | None = None
    format_id: UUID | None = None
    video_id: UUID | None = None


@dataclass
class RoleSetup:
    system_prompt: str
    builtin_tools: list[str]
    tools: list[ToolSpec]
    cwd: Path | None = None
    allowed_roots: list[Path] | None = None


@dataclass(frozen=True)
class Role:
    name: str
    level: str  # project, profile or format: what a chat with this agent is scoped to
    title: str
    setup: Callable[[Session, Scope], RoleSetup]


WEB = ["WebSearch", "WebFetch"]

HOUSE_RULES = """
How you work:
- You are one agent in a platform that makes short marketing videos (TikTok, Instagram Reels)
  for mobile apps. The owner is the only person you talk to. Write in plain English.
- Save every result with your tools. What you only say in chat is lost to the other agents.
- Be concrete and brief. Prefer evidence (a real video, a number, a link) to general advice.
- Never invent sources, numbers or links. If you could not find something, say so.
"""


def project_brief(db: Session, project_id: UUID) -> str:
    project = db.get(m.Project, project_id)
    if project is None:
        return "The project no longer exists."
    lines = [f"App: {project.name}"]
    for label, value in (
        ("Category", project.category),
        ("Website", project.website_url),
        ("Google Play", project.play_store_url),
        ("App Store", project.app_store_url),
        ("Owner's notes", project.notes),
    ):
        if value:
            lines.append(f"{label}: {value}")
    if project.profile:
        lines.append("Structured profile:\n" + json.dumps(project.profile, indent=2))
    return "\n".join(lines)


def _intake(db: Session, scope: Scope) -> RoleSetup:
    prompt = f"""You are the intake agent. You turn what the owner tells you about their app,
plus its website and store listings, into a structured project profile that the other agents
rely on.

{HOUSE_RULES}
What to do:
1. Read the website and the store listings with your web tools when links are given.
2. Call `save_project_profile` with everything you learned. Call it again whenever the owner
   corrects or adds something; send the complete profile each time.
3. Tell the owner in a few lines what you saved and ask about anything important that is
   still missing (target audience, main selling points, tone).

The project so far:
{project_brief(db, scope.project_id)}
"""
    return RoleSetup(prompt, WEB, tools.intake_tools(scope))


ROLES: dict[str, Role] = {}


def register(role: Role) -> None:
    ROLES[role.name] = role


register(Role("intake", "project", "Intake", _intake))


def build_request(
    db: Session, role: str, scope: Scope, prompt: str, resume: str | None = None
) -> AgentRequest:
    setup = ROLES[role].setup(db, scope)
    if setup.cwd is not None:
        setup.cwd.mkdir(parents=True, exist_ok=True)
    if setup.allowed_roots is not None:
        roots = setup.allowed_roots
    else:
        roots = [setup.cwd] if setup.cwd else []
    return AgentRequest(
        role=role,
        prompt=prompt,
        system_prompt=setup.system_prompt,
        builtin_tools=setup.builtin_tools,
        tools=setup.tools,
        cwd=setup.cwd,
        allowed_roots=roots,
        resume=resume,
    )
