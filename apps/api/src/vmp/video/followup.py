"""The video agent hears how a sample it ordered ended, and carries on from there."""

import logging
from dataclasses import replace
from uuid import UUID

from vmp import models as m
from vmp.agents import chat
from vmp.agents.roles import Scope
from vmp.agents.runner import AgentRequest
from vmp.agents.tools import video_tools
from vmp.db import session_scope
from vmp.services import Services

log = logging.getLogger("vmp.video")

# Samples the agent may order in a row on its own after one that failed.
MAX_OWN_SAMPLES = 2
ALONE = "Nobody is in this chat right now, so do not ask questions; decide yourself."


def message(video: m.Video, chain: int) -> str:
    if video.status == "reviewed":
        return f"""The sample video {video.id} you ordered passed the automated review.
Look at it with `get_video` and tell the owner in a few lines what it shows and anything they
should watch for. Do not order another sample. {ALONE}"""
    outcome = f"""The sample video {video.id} you ordered failed.

{video.error or "No reason was recorded."}

Look at it with `get_video`: the review, the frames."""
    if chain >= MAX_OWN_SAMPLES:
        return f"""{outcome}
You have now ordered {chain} samples in a row on your own after a failed one, so do not order
another. Tell the owner plainly what still fails, what you tried and what you would do next;
the owner decides from here. {ALONE}"""
    return f"""{outcome}
If the cause is in the template, fix it, check the fix with `render_preview` using this
`video_id`, save the version and order one new sample with `produce_sample`. If the cause is
outside the template, say so and order the sample again. {ALONE}"""


def _adapter(scope: Scope, chain: int, may_order: bool):
    def adapt(request: AgentRequest) -> AgentRequest:
        tools = [t for t in request.tools if t.name != "produce_sample"]
        if may_order:
            tools += [t for t in video_tools(scope, chain + 1) if t.name == "produce_sample"]
        return replace(request, role="video_followup", tools=tools)

    return adapt


async def tell_agent(video_id: UUID, chain: int, services: Services) -> None:
    """Run one turn in the format's video chat about a finished sample. Never raises."""
    try:
        with session_scope() as db:
            video = db.get(m.Video, video_id)
            if video is None or video.status not in ("reviewed", "failed"):
                return
            scope = Scope(video.project_id, video.profile_id, video.format_id)
            session_id = chat.get_or_create_session(
                db,
                "video",
                project_id=video.project_id,
                profile_id=video.profile_id,
                format_id=video.format_id,
            ).id
            text = message(video, chain)
            may_order = video.status == "failed" and chain < MAX_OWN_SAMPLES
        await chat.run_turn(
            session_id, text, services.runner, adapt=_adapter(scope, chain, may_order)
        )
    except Exception:
        log.exception("could not tell the video agent about sample %s", video_id)
