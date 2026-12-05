import asyncio
import json
from datetime import datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, field_validator

from vmp import models as m
from vmp.agents import chat
from vmp.agents.roles import ROLES
from vmp.agents.runner import AgentRunner, get_default_runner
from vmp.api.deps import CurrentUser, Db, get_format, get_profile, get_project, not_found

router = APIRouter(prefix="/api/chats", tags=["chats"])

_background: set[asyncio.Task[None]] = set()


def get_runner() -> AgentRunner:
    return get_default_runner()


class ChatOpen(BaseModel):
    role: str
    project_id: UUID | None = None
    profile_id: UUID | None = None
    format_id: UUID | None = None

    @field_validator("role")
    @classmethod
    def known_role(cls, value: str) -> str:
        if value not in ROLES:
            raise ValueError(f"unknown agent role: {value}")
        return value


class SessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    role: str
    project_id: UUID
    profile_id: UUID | None
    format_id: UUID | None
    status: str


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    role: str
    content: str
    events: list[Any]
    created_at: datetime


class ChatOut(SessionOut):
    messages: list[MessageOut]


class MessageIn(BaseModel):
    text: str


def _session(session_id: UUID, db: Db, user: CurrentUser) -> m.AgentSession:
    session = db.get(m.AgentSession, session_id)
    if session is None:
        raise not_found("Chat")
    get_project(session.project_id, db, user)
    return session


def _chat_out(db: Db, session: m.AgentSession) -> ChatOut:
    base = SessionOut.model_validate(session).model_dump()
    messages = [MessageOut.model_validate(x) for x in chat.list_messages(db, session.id)]
    return ChatOut(**base, messages=messages)


@router.post("", response_model=ChatOut)
def open_chat(body: ChatOpen, db: Db, user: CurrentUser):
    """Return the chat with an agent for a project, profile or format, creating it if needed."""
    level = ROLES[body.role].level
    project_id, profile_id, format_id = body.project_id, body.profile_id, body.format_id
    if level == "format":
        if format_id is None:
            raise HTTPException(422, f"The {body.role} agent needs a format_id")
        fmt = get_format(format_id, db, user)
        project_id, profile_id = fmt.project_id, fmt.profile_id
    elif level == "profile":
        if profile_id is None:
            raise HTTPException(422, f"The {body.role} agent needs a profile_id")
        project_id = get_profile(profile_id, db, user).project_id
    else:
        if project_id is None:
            raise HTTPException(422, f"The {body.role} agent needs a project_id")
        get_project(project_id, db, user)
    assert project_id is not None
    session = chat.get_or_create_session(
        db, body.role, project_id=project_id, profile_id=profile_id, format_id=format_id
    )
    db.commit()
    return _chat_out(db, session)


@router.get("/{session_id}", response_model=ChatOut)
def read_chat(session_id: UUID, db: Db, user: CurrentUser):
    return _chat_out(db, _session(session_id, db, user))


@router.post("/{session_id}/messages")
async def post_message(
    session_id: UUID,
    body: MessageIn,
    db: Db,
    user: CurrentUser,
    runner: AgentRunner = Depends(get_runner),
):
    """Send a message and stream the agent's reply as server-sent events."""
    session = _session(session_id, db, user)
    if not body.text.strip():
        raise HTTPException(422, "The message is empty")
    sid = session.id
    queue: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()

    async def produce() -> None:
        # Runs to the end even when the browser disconnects, so the reply is always stored.
        try:
            async for event in chat.send(sid, body.text, runner):
                await queue.put(event)
        finally:
            await queue.put(None)

    task = asyncio.create_task(produce())
    _background.add(task)
    task.add_done_callback(_background.discard)

    async def stream():
        while (event := await queue.get()) is not None:
            yield f"data: {json.dumps(event)}\n\n"

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
