"""Chat sessions with agents: persistence, resuming, and running a turn."""

from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from vmp import models as m
from vmp.agents.roles import ROLES, Scope, build_request
from vmp.agents.runner import AgentRequest, AgentRunner
from vmp.db import session_scope
from vmp.notifications import notify_project, resolve


def scope_of(session: m.AgentSession) -> Scope:
    return Scope(session.project_id, session.profile_id, session.format_id)


def get_or_create_session(
    db: Session,
    role: str,
    *,
    project_id: UUID,
    profile_id: UUID | None = None,
    format_id: UUID | None = None,
) -> m.AgentSession:
    level = ROLES[role].level
    scope_id = {"project": project_id, "profile": profile_id, "format": format_id}[level]
    if scope_id is None:
        raise ValueError(f"the {role} agent needs a {level}")
    key = f"{role}:{scope_id}"
    session = db.scalar(select(m.AgentSession).where(m.AgentSession.scope_key == key))
    if session is None:
        session = m.AgentSession(
            project_id=project_id,
            profile_id=profile_id if level in ("profile", "format") else None,
            format_id=format_id if level == "format" else None,
            role=role,
            scope_key=key,
        )
        db.add(session)
        db.flush()
    return session


def _add_message(
    db: Session, session_id: UUID, role: str, content: str, events: list[Any] | None = None
) -> None:
    """Store a message, stamped later than every earlier message of its chat.

    Two messages saved in the same instant would otherwise have no order of their own.
    """
    latest = db.scalar(
        select(func.max(m.Message.created_at)).where(m.Message.session_id == session_id)
    )
    moment = m.now()
    if latest is not None and latest >= moment:
        moment = latest + timedelta(microseconds=1)
    db.add(
        m.Message(
            session_id=session_id,
            role=role,
            content=content,
            events=events or [],
            created_at=moment,
        )
    )
    db.flush()


def list_messages(db: Session, session_id: UUID) -> list[m.Message]:
    return list(
        db.scalars(
            select(m.Message)
            .where(m.Message.session_id == session_id)
            .order_by(m.Message.created_at, m.Message.id)
        )
    )


@dataclass
class TurnResult:
    text: str = ""
    is_error: bool = False
    error: str = ""
    tool_calls: list[dict[str, Any]] = field(default_factory=list)

    def called(self, tool: str) -> bool:
        return any(c["tool"] == tool and not c.get("is_error") for c in self.tool_calls)


Adapt = Callable[[AgentRequest], AgentRequest]


async def send(
    session_id: UUID,
    text: str,
    runner: AgentRunner,
    *,
    store_user_message: bool = True,
    adapt: Adapt | None = None,
) -> AsyncIterator[dict[str, Any]]:
    """Run one turn of a chat. Yields events as dicts and stores both sides of the turn.

    `adapt` changes the request of this one turn, for a turn that needs an extra tool.

    Never raises: failures are yielded as `error` events, stored, and raised as notifications.
    """
    with session_scope() as db:
        session = db.get(m.AgentSession, session_id)
        if session is None:
            yield {"type": "error", "text": "Chat session not found"}
            return
        role, scope, resume = session.role, scope_of(session), session.sdk_session_id or None
        session.status = "running"
        if store_user_message:
            _add_message(db, session_id, "user", text)

    attempts = [resume, None] if resume else [None]
    texts: list[str] = []
    tool_events: list[dict[str, Any]] = []
    error = ""
    new_session_id = ""

    for attempt, resume_id in enumerate(attempts):
        texts, tool_events, error, lost_session = [], [], "", False
        try:
            with session_scope() as db:
                request = build_request(db, role, scope, text, resume=resume_id)
            if adapt is not None:
                request = adapt(request)
            async for event in runner.run(request):
                if event.type == "error" and event.error_kind == "session_not_found":
                    lost_session = True
                    continue
                if lost_session:
                    continue
                if event.type == "session":
                    new_session_id = event.session_id
                elif event.type == "text":
                    texts.append(event.text)
                elif event.type == "tool_use":
                    tool_events.append({"tool": event.tool, "input": event.input})
                elif event.type == "tool_result":
                    # Calls made side by side answer in the order they were made.
                    for call in tool_events:
                        if call["tool"] == event.tool and "result" not in call:
                            call["result"] = event.text
                            call["is_error"] = event.is_error
                            break
                elif event.type == "error":
                    error = event.text
                elif event.type == "done" and event.session_id:
                    new_session_id = event.session_id
                yield event.as_dict()
        except Exception as exc:  # the runner itself broke
            error = f"{type(exc).__name__}: {exc}"
            yield {"type": "error", "text": error}
        if lost_session and attempt + 1 < len(attempts):
            new_session_id = ""
            yield {
                "type": "notice",
                "text": "The earlier conversation could not be resumed, so a new one was started.",
            }
            continue
        break

    with session_scope() as db:
        session = db.get(m.AgentSession, session_id)
        if session is None:
            return
        session.status = "idle"
        if new_session_id and not error:
            session.sdk_session_id = new_session_id
        reply = "\n\n".join(t for t in texts if t)
        if reply or tool_events:
            _add_message(db, session_id, "assistant", reply, tool_events)
        project = db.get(m.Project, scope.project_id)
        if not error and project is not None:
            # The agent works again: a later failure is a new problem and is reported again.
            resolve(db, project.workspace_id, f"agent_error:{session_id}")
        if error:
            _add_message(db, session_id, "system", f"Error: {error}")
            notify_project(
                db,
                scope.project_id,
                kind="agent_error",
                severity="error",
                title=f"The {ROLES[role].title.lower()} agent failed",
                body=error[:2000],
                profile_id=scope.profile_id,
                dedupe_key=f"agent_error:{session_id}",
            )


async def run_turn(
    session_id: UUID, text: str, runner: AgentRunner, *, adapt: Adapt | None = None
) -> TurnResult:
    """Run a turn to the end, for background work. Returns what the agent said and did."""
    result = TurnResult()
    texts: list[str] = []
    async for event in send(session_id, text, runner, adapt=adapt):
        if event["type"] == "text":
            texts.append(event["text"])
        elif event["type"] == "tool_use":
            result.tool_calls.append({"tool": event["tool"], "input": event.get("input", {})})
        elif event["type"] == "tool_result":
            for call in result.tool_calls:
                if call["tool"] == event.get("tool") and "is_error" not in call:
                    call["is_error"] = bool(event.get("is_error"))
                    call["result"] = event.get("text", "")
                    break
        elif event["type"] == "error":
            result.is_error = True
            result.error = event.get("text", "")
    result.text = "\n\n".join(texts)
    return result
