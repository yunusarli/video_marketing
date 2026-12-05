"""Tools the agents call to save structured results. Each handler opens its own transaction."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from vmp import models as m
from vmp.agents.runner import ToolError, ToolSpec
from vmp.db import session_scope

if TYPE_CHECKING:
    from vmp.agents.roles import Scope


def obj(properties: dict[str, Any], required: list[str] | None = None) -> dict[str, Any]:
    return {"type": "object", "properties": properties, "required": required or []}


STR = {"type": "string"}
INT = {"type": "integer"}
BOOL = {"type": "boolean"}
STR_LIST = {"type": "array", "items": {"type": "string"}}


def intake_tools(scope: Scope) -> list[ToolSpec]:
    async def save_project_profile(args: dict[str, Any]) -> str:
        profile = args["profile"]
        if not isinstance(profile, dict) or not profile:
            raise ToolError("profile must be a non-empty object")
        with session_scope() as db:
            project = db.get(m.Project, scope.project_id)
            if project is None:
                raise ToolError("The project no longer exists")
            project.profile = {**project.profile, **profile}
            if not project.category and isinstance(profile.get("category"), str):
                project.category = profile["category"][:200]
        return "Project profile saved."

    return [
        ToolSpec(
            "save_project_profile",
            "Save the structured profile of the app. Send the complete profile each time.",
            obj(
                {
                    "profile": obj(
                        {
                            "summary": STR,
                            "category": STR,
                            "audience": STR,
                            "problem_solved": STR,
                            "features": STR_LIST,
                            "selling_points": STR_LIST,
                            "tone": STR,
                            "brand": obj({"colors": STR_LIST, "logo_url": STR, "fonts": STR_LIST}),
                            "pricing": STR,
                            "competitors": STR_LIST,
                            "things_to_avoid": STR_LIST,
                        },
                        ["summary"],
                    )
                },
                ["profile"],
            ),
            save_project_profile,
        )
    ]
