"""Agent skills: craft knowledge given to the agents as part of their instructions (ADR-0018).

A skill is a folder under `vmp/skills/` with a `SKILL.md`. Skills are written in this
repository and change only through a commit; nothing is fetched while an agent runs. An
agent gets the skills of its role in its system prompt.
"""

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

SKILLS_DIR = Path(__file__).resolve().parent.parent / "skills"

# Which skills each agent gets. The last three are the one-off agents of video production.
ROLE_SKILLS: dict[str, list[str]] = {
    "competitor": ["format-research"],
    "format_research": ["format-research"],
    "hook_research": ["hook-craft"],
    "analytics": ["hook-craft"],
    "video": ["motion-design", "remotion-craft", "sound-design", "quality-bar"],
    "video_variation": ["motion-design", "remotion-craft"],
    "scriptwriter": ["short-video-script"],
    "reviewer": ["quality-bar"],
}


@dataclass(frozen=True)
class Skill:
    name: str
    description: str
    body: str


@lru_cache
def names() -> list[str]:
    return sorted(p.parent.name for p in SKILLS_DIR.glob("*/SKILL.md"))


@lru_cache
def load(name: str) -> Skill:
    path = SKILLS_DIR / name / "SKILL.md"
    if name not in names():
        raise KeyError(f"There is no skill named {name}")
    raw = path.read_text(encoding="utf-8")
    meta: dict[str, str] = {}
    body = raw
    if raw.startswith("---"):
        head, _, body = raw[3:].partition("\n---")
        for line in head.splitlines():
            key, _, value = line.partition(":")
            if value:
                meta[key.strip()] = value.strip()
    return Skill(
        name=meta.get("name", name), description=meta.get("description", ""), body=body.strip()
    )


def text(skill_names: list[str]) -> str:
    """The skills as a section of a system prompt, or nothing when there are none."""
    if not skill_names:
        return ""
    parts = [
        "",
        "Your skills. This is craft knowledge for your job: apply it in everything you make, "
        "and check your work against it before you call it done.",
    ]
    for name in skill_names:
        skill = load(name)
        parts.append(f"===== Skill: {skill.name} =====\n{skill.description}\n\n{skill.body}")
    return "\n\n".join(parts) + "\n"


def for_role(role: str) -> str:
    return text(ROLE_SKILLS.get(role, []))
